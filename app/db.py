"""SQLite schema + seed data for the MedPortal mock app. All data is fake."""
import sqlite3
from contextlib import closing

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    username TEXT PRIMARY KEY,
    password TEXT NOT NULL,          -- plaintext is fine for a local test target only
    role     TEXT NOT NULL CHECK (role IN ('admin', 'viewer'))
);
CREATE TABLE IF NOT EXISTS patients (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    first_name     TEXT NOT NULL,
    last_name      TEXT NOT NULL,
    ssn            TEXT NOT NULL UNIQUE,
    dob            TEXT NOT NULL,
    condition_code TEXT NOT NULL
);
"""

SEED_USERS = [
    ("admin", "admin-test-pass", "admin"),
    ("viewer", "viewer-test-pass", "viewer"),
]

SEED_PATIENTS = [
    ("Ada", "Lovelace", "123-45-6789", "1985-12-10", "E11.9"),
    ("Alan", "Turing", "234-56-7890", "1972-06-23", "I10"),
    ("Grace", "Hopper", "345-67-8901", "1990-12-09", "J45.909"),
    ("Linus", "Torvalds", "456-78-9012", "1969-12-28", "M54.5"),
]


def get_connection(path: str) -> sqlite3.Connection:
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    return conn


def init_db(path: str) -> None:
    with closing(get_connection(path)) as conn:
        conn.executescript(SCHEMA)
        if conn.execute("SELECT COUNT(*) FROM users").fetchone()[0] == 0:
            conn.executemany("INSERT INTO users VALUES (?, ?, ?)", SEED_USERS)
            conn.executemany(
                "INSERT INTO patients (first_name, last_name, ssn, dob, condition_code) VALUES (?, ?, ?, ?, ?)",
                SEED_PATIENTS,
            )
        conn.commit()
