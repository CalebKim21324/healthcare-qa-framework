"""SQL-level checks: what the API reports must match what is stored in the database."""
import pytest

from framework.utils.factories import portal_patient

pytestmark = pytest.mark.db


def test_api_patient_count_matches_database(viewer_client, db):
    api_count = len(viewer_client.list_patients().json())
    db_count = db.execute("SELECT COUNT(*) FROM patients").fetchone()[0]
    assert api_count == db_count


def test_created_patient_is_persisted_correctly(admin_client, db):
    payload = portal_patient()
    created = admin_client.create_patient(payload).json()

    row = db.execute("SELECT * FROM patients WHERE id = ?", (created["id"],)).fetchone()
    assert row is not None
    assert row["last_name"] == payload["last_name"]
    assert row["ssn"] == payload["ssn"]          # stored in full...
    assert created["ssn"] != payload["ssn"]      # ...but never returned in full


def test_rejected_request_does_not_write_to_database(viewer_client, db):
    before = db.execute("SELECT COUNT(*) FROM patients").fetchone()[0]
    viewer_client.create_patient(portal_patient())  # 403 expected
    after = db.execute("SELECT COUNT(*) FROM patients").fetchone()[0]
    assert after == before


def test_ssns_are_unique(db):
    dupes = db.execute("SELECT ssn, COUNT(*) c FROM patients GROUP BY ssn HAVING c > 1").fetchall()
    assert dupes == []


def test_every_user_has_a_valid_role(db):
    bad = db.execute("SELECT username FROM users WHERE role NOT IN ('admin', 'viewer')").fetchall()
    assert bad == []
