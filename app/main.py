"""
MedPortal — a deliberately small mock "patient portal" used as the system under test.

It is NOT production code. It exists so the framework has a realistic target with:
  - a login flow (UI + API tokens)
  - role-based access (admin vs viewer)
  - PHI fields (SSN, date of birth) that must be masked in responses and logs
  - a SQLite database the tests can validate against
"""
import logging
import os
import secrets
import sqlite3
from contextlib import closing

from fastapi import Depends, FastAPI, Form, Header, HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from pydantic import BaseModel, Field

from app.db import get_connection, init_db

DB_PATH = os.getenv("PORTAL_DB_PATH", "medportal.db")
LOG_PATH = os.getenv("PORTAL_LOG_PATH", "medportal.log")

logging.basicConfig(filename=LOG_PATH, level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger("medportal")

app = FastAPI(title="MedPortal (mock)")
init_db(DB_PATH)

# In-memory session store: token -> {"username", "role"}
SESSIONS: dict[str, dict] = {}


# ---------- helpers ----------

def mask_ssn(ssn: str) -> str:
    return f"***-**-{ssn[-4:]}"


def mask_dob(dob: str) -> str:
    # Only the birth year is exposed outside the database.
    return f"{dob[:4]}-**-**"


def public_patient(row: sqlite3.Row) -> dict:
    return {
        "id": row["id"],
        "first_name": row["first_name"],
        "last_name": row["last_name"],
        "ssn": mask_ssn(row["ssn"]),
        "dob": mask_dob(row["dob"]),
        "condition_code": row["condition_code"],
    }


def authenticate(username: str, password: str) -> dict | None:
    with closing(get_connection(DB_PATH)) as conn:
        row = conn.execute(
            "SELECT username, role FROM users WHERE username = ? AND password = ?",
            (username, password),
        ).fetchone()
    return dict(row) if row else None


def current_user(request: Request, authorization: str | None = Header(default=None)) -> dict:
    token = None
    if authorization and authorization.startswith("Bearer "):
        token = authorization.removeprefix("Bearer ")
    token = token or request.cookies.get("session")
    if not token or token not in SESSIONS:
        raise HTTPException(status_code=401, detail="Not authenticated")
    return SESSIONS[token]


def require_admin(user: dict = Depends(current_user)) -> dict:
    if user["role"] != "admin":
        log.warning("Forbidden write attempt by user=%s", user["username"])
        raise HTTPException(status_code=403, detail="Admin role required")
    return user


# ---------- JSON API ----------

class TokenRequest(BaseModel):
    username: str
    password: str


class PatientIn(BaseModel):
    first_name: str = Field(min_length=1, max_length=50)
    last_name: str = Field(min_length=1, max_length=50)
    ssn: str = Field(pattern=r"^\d{3}-\d{2}-\d{4}$")
    dob: str = Field(pattern=r"^\d{4}-\d{2}-\d{2}$")
    condition_code: str = Field(min_length=1, max_length=20)


@app.get("/health")
def health():
    return {"status": "ok"}


@app.post("/api/token")
def create_token(body: TokenRequest):
    user = authenticate(body.username, body.password)
    if not user:
        log.info("Failed login for user=%s", body.username)
        raise HTTPException(status_code=401, detail="Invalid credentials")
    token = secrets.token_urlsafe(24)
    SESSIONS[token] = user
    log.info("Issued token for user=%s role=%s", user["username"], user["role"])
    return {"access_token": token, "token_type": "bearer", "role": user["role"]}


@app.get("/api/patients")
def list_patients(user: dict = Depends(current_user)):
    with closing(get_connection(DB_PATH)) as conn:
        rows = conn.execute("SELECT * FROM patients ORDER BY id").fetchall()
    log.info("user=%s listed %d patients", user["username"], len(rows))
    return [public_patient(r) for r in rows]


@app.get("/api/patients/{patient_id}")
def get_patient(patient_id: int, user: dict = Depends(current_user)):
    with closing(get_connection(DB_PATH)) as conn:
        row = conn.execute("SELECT * FROM patients WHERE id = ?", (patient_id,)).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="Patient not found")
    log.info("user=%s viewed patient id=%s", user["username"], patient_id)
    return public_patient(row)


@app.post("/api/patients", status_code=201)
def create_patient(body: PatientIn, user: dict = Depends(require_admin)):
    with closing(get_connection(DB_PATH)) as conn:
        cur = conn.execute(
            "INSERT INTO patients (first_name, last_name, ssn, dob, condition_code) VALUES (?, ?, ?, ?, ?)",
            (body.first_name, body.last_name, body.ssn, body.dob, body.condition_code),
        )
        conn.commit()
        row = conn.execute("SELECT * FROM patients WHERE id = ?", (cur.lastrowid,)).fetchone()
    # Note: never log PHI — only the record id.
    log.info("user=%s created patient id=%s", user["username"], row["id"])
    return public_patient(row)


# ---------- HTML UI ----------

PAGE = """<!doctype html><html><head><title>MedPortal</title></head>
<body style="font-family:sans-serif;max-width:720px;margin:40px auto">{body}</body></html>"""


@app.get("/", response_class=HTMLResponse)
def login_page(error: str | None = None):
    err = '<p id="error" style="color:#b00">Invalid username or password</p>' if error else ""
    return PAGE.format(body=f"""
      <h1>MedPortal Login</h1>{err}
      <form method="post" action="/login">
        <label>Username <input id="username" name="username" required></label><br><br>
        <label>Password <input id="password" name="password" type="password" required></label><br><br>
        <button id="login-btn" type="submit">Log in</button>
      </form>""")


@app.post("/login")
def login(username: str = Form(...), password: str = Form(...)):
    user = authenticate(username, password)
    if not user:
        return RedirectResponse("/?error=1", status_code=303)
    token = secrets.token_urlsafe(24)
    SESSIONS[token] = user
    resp = RedirectResponse("/patients", status_code=303)
    resp.set_cookie("session", token, httponly=True, samesite="strict")
    return resp


@app.get("/logout")
def logout(request: Request):
    # Invalidate the token server-side too, so a copied cookie stops working after logout.
    token = request.cookies.get("session")
    if token:
        SESSIONS.pop(token, None)
    resp = RedirectResponse("/", status_code=303)
    resp.delete_cookie("session", httponly=True, samesite="strict")
    return resp


@app.get("/patients", response_class=HTMLResponse)
def patients_page(request: Request, q: str = ""):
    token = request.cookies.get("session")
    if not token or token not in SESSIONS:
        return RedirectResponse("/", status_code=303)
    user = SESSIONS[token]
    with closing(get_connection(DB_PATH)) as conn:
        rows = conn.execute(
            "SELECT * FROM patients WHERE last_name LIKE ? ORDER BY id", (f"%{q}%",)
        ).fetchall()
    trs = "".join(
        f'<tr data-testid="patient-row"><td>{p["id"]}</td><td>{p["first_name"]} {p["last_name"]}</td>'
        f'<td>{p["ssn"]}</td><td>{p["dob"]}</td><td>{p["condition_code"]}</td></tr>'
        for p in map(public_patient, rows)
    )
    return PAGE.format(body=f"""
      <h1>Patients</h1><p id="welcome">Signed in as {user["username"]} ({user["role"]})
      · <a id="logout" href="/logout">Log out</a></p>
      <form method="get"><input id="search" name="q" value="{q}" placeholder="Search last name">
      <button id="search-btn">Search</button></form>
      <table border="1" cellpadding="6"><thead><tr><th>ID</th><th>Name</th><th>SSN</th><th>DOB</th><th>Condition</th></tr></thead>
      <tbody>{trs}</tbody></table>
      <p id="count">{len(rows)} result(s)</p>""")
