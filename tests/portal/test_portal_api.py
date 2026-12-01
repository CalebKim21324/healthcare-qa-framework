"""MedPortal REST API: auth, role-based access, contracts and validation."""
import pytest
from jsonschema import validate

from framework.config import settings
from framework.schemas import PORTAL_PATIENT
from framework.utils.factories import portal_patient

pytestmark = pytest.mark.portal


def test_health_endpoint(anon_client):
    assert anon_client.session.get(f"{anon_client.base_url}/health").json() == {"status": "ok"}


def test_login_with_valid_credentials_returns_token(anon_client):
    resp = anon_client.login(settings.admin_user, settings.admin_password)
    assert resp.status_code == 200
    assert resp.json()["token_type"] == "bearer"
    assert resp.json()["role"] == "admin"


def test_login_with_wrong_password_returns_401(anon_client):
    assert anon_client.login(settings.admin_user, "wrong-password").status_code == 401


def test_login_with_empty_password_fails(anon_client):
    resp = anon_client.login(settings.admin_user, "")
    assert resp.status_code in (401, 422)   # rejected as bad credentials or as invalid input
    assert "access_token" not in resp.text


def test_patients_require_authentication(anon_client):
    assert anon_client.list_patients().status_code == 401


@pytest.mark.parametrize("auth_header", [
    "Bearer forged-token-that-was-never-issued",   # well-formed but unknown token
    "Token forged-token-that-was-never-issued",    # wrong auth scheme
    "Bearer ",                                     # scheme with an empty token
])
def test_invalid_bearer_token_returns_401(anon_client, auth_header):
    anon_client.session.headers["Authorization"] = auth_header
    assert anon_client.list_patients().status_code == 401


def test_list_patients_matches_contract(viewer_client):
    resp = viewer_client.list_patients()
    assert resp.status_code == 200
    patients = resp.json()
    assert len(patients) >= 1
    for p in patients:
        validate(p, PORTAL_PATIENT)


def test_get_unknown_patient_returns_404(viewer_client):
    assert viewer_client.get_patient(999_999).status_code == 404


def test_admin_can_create_patient(admin_client):
    payload = portal_patient()
    resp = admin_client.create_patient(payload)
    assert resp.status_code == 201
    body = resp.json()
    validate(body, PORTAL_PATIENT)
    assert body["last_name"] == payload["last_name"]


def test_viewer_cannot_create_patient(viewer_client):
    assert viewer_client.create_patient(portal_patient()).status_code == 403


@pytest.mark.parametrize("field,value", [
    ("ssn", "123456789"),        # missing dashes
    ("ssn", "12-345-6789"),      # wrong grouping
    ("dob", "03/14/1995"),       # wrong date format
    ("first_name", ""),          # empty required field
])
def test_create_patient_rejects_invalid_input(admin_client, field, value):
    resp = admin_client.create_patient(portal_patient(**{field: value}))
    assert resp.status_code == 422
