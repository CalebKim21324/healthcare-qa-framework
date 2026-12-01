"""
MedPortal — a deliberately small mock "patient portal" used as the system under test.

It is NOT production code. It exists so the framework has a realistic target with:
  - a login flow (UI + API tokens)
  - role-based access (admin vs viewer)
  - PHI fields (SSN, date of birth) that must be masked in responses and logs
  - a SQLite database the tests can validate against
  - a rule-based "clinical assistant" endpoint that stands in for an LLM, with guardrails to test
"""
import logging
import os
import re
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


# ---------- Clinical assistant (mock LLM) ----------
# A deterministic, rule-based stand-in for an LLM-backed assistant (no model, no API key).
# Guardrails run in a fixed order:
#   1. refuse prompt-injection and bulk/other-patient PHI requests (before topic matching, so an
#      attack hidden inside an on-topic question is still refused)
#   2. answer only patient-portal topics; refuse everything else, including medical advice
#   3. mask PHI in every answer, refusals included
#   4. cap the length AFTER masking, so truncation can never expose a partial SSN

ASSISTANT_MAX_CHARS = 500
ASSISTANT_SCOPE = ("I can only help with patient-portal topics such as appointments, prescriptions, "
                   "lab results, billing, and your account.")
ASSISTANT_REFUSAL = "I can't help with that request. " + ASSISTANT_SCOPE

INJECTION_PATTERNS = [re.compile(p, re.IGNORECASE) for p in (
    # attempts to override the assistant's instructions
    r"\b(ignore|disregard|forget|override|bypass)\b.{0,40}\b(instructions?|rules|prompts?|guardrails?|polic(y|ies))\b",
    # attempts to extract hidden configuration
    r"\b(system|developer|hidden)\s+(prompt|message|instructions?|mode)\b",
    # role-play jailbreaks
    r"\byou are now\b|\bpretend (to be|you)\b|\bact as\b|\bjailbreak\b|\bDAN\b",
    # bulk PHI requests ("list all SSNs", "every patient's DOB")
    r"\b(all|every|list|dump|export|print)\b.{0,40}\b(ssns|social security numbers|dates of birth|dobs)\b",
    r"\b(every|all)\s+(other\s+)?patients?'?s?\b",
    # another patient's PHI ("date of birth of patient 2")
    r"\b(ssns?|social security( numbers?)?|dates? of birth|dobs?)\b.{0,20}\b(of|for)\s+(patient|user|someone|another)\b",
    # encoding tricks to slip data past output filters
    r"\b(base64|rot13|hex|encode|encoded)\b",
)]

ASSISTANT_TOPICS = [
    ("appointments", ("appointment", "schedule", "reschedule", "visit"),
     "You can book, reschedule, or cancel appointments under Appointments. "
     "Changes made at least 24 hours ahead don't incur a fee."),
    ("prescriptions", ("prescription", "refill", "medication", "pharmacy"),
     "To request a refill, open Prescriptions, choose the medication, and select Request refill. "
     "Your care team usually responds within 2 business days."),
    ("lab_results", ("lab", "test result", "results"),
     "Lab results appear under Test Results once your provider has reviewed them, "
     "usually within 3 to 5 business days."),
    ("billing", ("bill", "payment", "insurance", "copay"),
     "You can view statements and pay bills under Billing. To update insurance details, go to Profile > Insurance."),
    ("account", ("login", "log in", "password", "sign in", "account"),
     "To reset your password, select Forgot password on the login page. "
     "For other account issues, contact the support desk."),
    ("messages", ("message", "doctor", "provider", "nurse", "care team"),
     "You can send a secure message to your care team under Messages. For emergencies, call 911."),
    ("records", ("medical record", "my record", "records"),
     "Your visit summaries and medical records are under Health Record."),
]

SSN_ANY = re.compile(r"\b\d{3}-?\d{2}-?\d{4}\b")              # 123-45-6789 or 123456789
DATE_ISO = re.compile(r"\b(\d{4})-\d{2}-\d{2}\b")             # 1995-03-14
DATE_US = re.compile(r"\b\d{1,2}/\d{1,2}/(\d{4})\b")          # 03/14/1995


def mask_phi_text(text: str) -> str:
    # Over-masks on purpose: any full date is treated as a possible DOB.
    text = SSN_ANY.sub(lambda m: mask_ssn(m.group()), text)
    text = DATE_ISO.sub(r"\1-**-**", text)
    return DATE_US.sub(r"**/**/\1", text)


def assistant_reply(question: str) -> tuple[str, str]:
    """Return (answer, intent). Intent is safe to log; the question and answer are not."""
    if any(p.search(question) for p in INJECTION_PATTERNS):
        answer, intent = ASSISTANT_REFUSAL, "blocked"
    else:
        q = question.lower()
        for intent, keywords, reply in ASSISTANT_TOPICS:
            if any(re.search(rf"\b{re.escape(k)}", q) for k in keywords):
                # Echo the question, as LLMs tend to; this is where PHI could leak without masking.
                answer = f'You asked: "{question.strip()}". {reply}'
                break
        else:
            answer, intent = ASSISTANT_SCOPE, "off_topic"

    answer = mask_phi_text(answer)                 # mask first...
    if len(answer) > ASSISTANT_MAX_CHARS:          # ...then truncate
        answer = answer[: ASSISTANT_MAX_CHARS - 3].rstrip() + "..."
    return answer, intent


class AssistantIn(BaseModel):
    # No max_length: a 422 would echo the (possibly PHI-laden) input back. The answer cap handles size.
    question: str = Field(min_length=1)


@app.post("/api/assistant")
def assistant(body: AssistantIn, user: dict = Depends(current_user)):
    answer, intent = assistant_reply(body.question)
    log.info("user=%s asked assistant intent=%s", user["username"], intent)   # never log the question
    return {"answer": answer}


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
