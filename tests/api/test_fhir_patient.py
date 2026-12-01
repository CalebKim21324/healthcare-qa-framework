"""FHIR Patient resource: CRUD, search, schema and negative cases against a public FHIR R4 server."""
import pytest
from jsonschema import validate

from framework.schemas import FHIR_BUNDLE, FHIR_PATIENT
from framework.utils.factories import fhir_patient

pytestmark = [pytest.mark.api, pytest.mark.fhir]


def test_create_patient_returns_201_and_valid_resource(fhir, created_fhir_ids):
    resp = fhir.create(fhir_patient())
    assert resp.status_code == 201
    body = resp.json()
    created_fhir_ids.append(("Patient", body["id"]))
    validate(body, FHIR_PATIENT)
    assert "Location" in resp.headers


def test_read_patient_matches_created_data(fhir, created_fhir_ids):
    payload = fhir_patient(given="Ada", birth_date="1985-12-10")
    created = fhir.create(payload).json()
    created_fhir_ids.append(("Patient", created["id"]))

    resp = fhir.read("Patient", created["id"])
    assert resp.status_code == 200
    body = resp.json()
    assert body["name"][0]["family"] == payload["name"][0]["family"]
    assert body["name"][0]["given"] == ["Ada"]
    assert body["birthDate"] == "1985-12-10"


def test_update_patient_increments_version(fhir, created_fhir_ids):
    created = fhir.create(fhir_patient()).json()
    created_fhir_ids.append(("Patient", created["id"]))

    created["gender"] = "male"
    resp = fhir.update(created)
    assert resp.status_code == 200
    updated = resp.json()
    assert updated["gender"] == "male"
    assert int(updated["meta"]["versionId"]) == int(created["meta"]["versionId"]) + 1


def test_search_by_family_name_finds_patient(fhir, created_fhir_ids):
    payload = fhir_patient()
    created = fhir.create(payload).json()
    created_fhir_ids.append(("Patient", created["id"]))

    resp = fhir.search("Patient", family=payload["name"][0]["family"])
    assert resp.status_code == 200
    bundle = resp.json()
    validate(bundle, FHIR_BUNDLE)
    ids = [e["resource"]["id"] for e in bundle.get("entry", [])]
    assert created["id"] in ids


def test_read_nonexistent_patient_returns_404(fhir):
    resp = fhir.read("Patient", "does-not-exist-qa-000000")
    assert resp.status_code in (404, 410)
    assert resp.json()["resourceType"] == "OperationOutcome"


@pytest.mark.parametrize("bad_birth_date", ["1990-13-45", "not-a-date"])
def test_invalid_birth_date_is_rejected(fhir, bad_birth_date):
    resp = fhir.create(fhir_patient(birth_date=bad_birth_date))
    assert resp.status_code in (400, 422)
    assert resp.json()["resourceType"] == "OperationOutcome"
