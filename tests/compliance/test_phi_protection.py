"""
HIPAA-inspired checks: PHI (SSN, full date of birth) must never leave the system unmasked —
not in API responses, not in rendered pages, and not in application logs.
"""
import pytest
from playwright.sync_api import Page, expect

from framework.config import settings
from framework.pages.portal import LoginPage, PatientsPage
from framework.utils.factories import portal_patient
from framework.utils.phi import contains_value, find_unmasked_ssns

pytestmark = pytest.mark.compliance


def test_api_responses_never_contain_full_ssn(viewer_client):
    resp = viewer_client.list_patients()
    assert find_unmasked_ssns(resp.text) == []


def test_api_masks_date_of_birth(viewer_client, db):
    full_dobs = [r["dob"] for r in db.execute("SELECT dob FROM patients")]
    leaked = contains_value(viewer_client.list_patients().text, full_dobs)
    assert leaked == [], f"Full DOBs leaked in API response: {leaked}"


@pytest.mark.ui  # drives a real browser, so it also belongs to the UI selection
def test_patients_page_never_shows_full_dob(page: Page, admin_client, db):
    admin_client.create_patient(portal_patient())  # include data created during the run, not just seed rows

    LoginPage(page).open().login(settings.viewer_user, settings.viewer_password)
    patients = PatientsPage(page)
    expect(patients.rows.first).to_be_visible()

    full_dobs = [r["dob"] for r in db.execute("SELECT dob FROM patients")]
    leaked = contains_value(page.content(), full_dobs)
    assert leaked == [], f"Full DOBs leaked on the patients page: {leaked}"


def test_create_response_masks_submitted_phi(admin_client):
    payload = portal_patient()
    resp = admin_client.create_patient(payload)
    assert payload["ssn"] not in resp.text
    assert payload["dob"] not in resp.text


def test_logs_do_not_contain_phi(admin_client, viewer_client, portal_log, db):
    payload = portal_patient()
    admin_client.create_patient(payload)
    viewer_client.list_patients()

    log_text = portal_log()
    assert log_text, "Expected the app to write audit logs"
    all_ssns = [r["ssn"] for r in db.execute("SELECT ssn FROM patients")]
    assert contains_value(log_text, all_ssns) == []
    assert payload["last_name"] not in log_text


def test_forbidden_access_is_audit_logged(viewer_client, portal_log):
    viewer_client.create_patient(portal_patient())
    assert "Forbidden write attempt by user=viewer" in portal_log()


def test_error_responses_do_not_echo_phi(admin_client):
    # Invalid DOB but a real-looking SSN: the validation error must not reflect the SSN back.
    payload = portal_patient(dob="bad-date")
    resp = admin_client.create_patient(payload)
    assert resp.status_code == 422
    assert payload["ssn"] not in resp.text
