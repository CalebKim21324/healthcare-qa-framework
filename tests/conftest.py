"""
Shared fixtures.

The MedPortal app is started ONCE per test session in a subprocess, against a throwaway
SQLite DB and log file, so every run starts from a known, clean state.
"""
import os
import sqlite3
import subprocess
import sys
import time
from pathlib import Path

import pytest
import requests

from framework.clients.fhir_client import FhirClient
from framework.clients.portal_client import PortalClient
from framework.config import settings

ROOT = Path(__file__).resolve().parents[1]


# ---------- MedPortal (system under test) ----------

@pytest.fixture(scope="session")
def portal_paths(tmp_path_factory) -> dict:
    tmp = tmp_path_factory.mktemp("medportal")
    return {"db": str(tmp / "medportal.db"), "log": str(tmp / "medportal.log")}


@pytest.fixture(scope="session")
def portal_server(portal_paths):
    env = {**os.environ, "PORTAL_DB_PATH": portal_paths["db"], "PORTAL_LOG_PATH": portal_paths["log"]}
    proc = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "app.main:app",
         "--host", settings.portal_host, "--port", str(settings.portal_port), "--log-level", "warning"],
        cwd=ROOT, env=env,
    )
    deadline = time.time() + 15
    while time.time() < deadline:
        try:
            if requests.get(f"{settings.portal_url}/health", timeout=1).ok:
                break
        except requests.ConnectionError:
            time.sleep(0.2)
    else:
        proc.terminate()
        pytest.fail("MedPortal did not start within 15s")
    yield settings.portal_url
    proc.terminate()
    proc.wait(timeout=10)


@pytest.fixture
def anon_client(portal_server) -> PortalClient:
    return PortalClient(portal_server)


@pytest.fixture
def admin_client(portal_server) -> PortalClient:
    client = PortalClient(portal_server)
    assert client.login(settings.admin_user, settings.admin_password).status_code == 200
    return client


@pytest.fixture
def viewer_client(portal_server) -> PortalClient:
    client = PortalClient(portal_server)
    assert client.login(settings.viewer_user, settings.viewer_password).status_code == 200
    return client


@pytest.fixture
def db(portal_server, portal_paths):
    """Read-only-by-convention connection to the portal's database, for data-integrity checks."""
    conn = sqlite3.connect(portal_paths["db"])
    conn.row_factory = sqlite3.Row
    yield conn
    conn.close()


@pytest.fixture
def portal_log(portal_paths):
    def read() -> str:
        path = Path(portal_paths["log"])
        return path.read_text() if path.exists() else ""
    return read


# ---------- Playwright ----------

@pytest.fixture(scope="session")
def base_url(portal_server):
    """pytest-playwright uses this so tests can call page.goto('/')."""
    return portal_server


# ---------- FHIR ----------

@pytest.fixture(scope="session")
def fhir() -> FhirClient:
    client = FhirClient()
    try:
        client.session.get(f"{client.base_url}/metadata", timeout=client.timeout)
    except requests.RequestException as exc:
        pytest.skip(f"FHIR server unreachable ({client.base_url}): {exc}")
    return client


@pytest.fixture
def created_fhir_ids(fhir):
    """Collects (resource_type, id) pairs created during a test and deletes them afterwards."""
    created: list[tuple[str, str]] = []
    yield created
    for resource_type, resource_id in reversed(created):
        fhir.delete(resource_type, resource_id)
