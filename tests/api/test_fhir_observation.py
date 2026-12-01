"""FHIR Observation resource linked to a Patient (vital signs)."""
import pytest

from framework.utils.factories import fhir_heart_rate, fhir_patient

pytestmark = [pytest.mark.api, pytest.mark.fhir]


@pytest.fixture
def patient_id(fhir, created_fhir_ids) -> str:
    pid = fhir.create(fhir_patient()).json()["id"]
    created_fhir_ids.append(("Patient", pid))
    return pid


def test_create_heart_rate_observation_for_patient(fhir, created_fhir_ids, patient_id):
    resp = fhir.create(fhir_heart_rate(patient_id, bpm=68))
    assert resp.status_code == 201
    obs = resp.json()
    created_fhir_ids.append(("Observation", obs["id"]))
    assert obs["subject"]["reference"] == f"Patient/{patient_id}"
    assert obs["code"]["coding"][0]["code"] == "8867-4"  # LOINC heart rate
    assert obs["valueQuantity"]["value"] == 68


def test_search_observations_by_patient(fhir, created_fhir_ids, patient_id):
    obs_id = fhir.create(fhir_heart_rate(patient_id)).json()["id"]
    created_fhir_ids.append(("Observation", obs_id))

    resp = fhir.search("Observation", subject=f"Patient/{patient_id}")
    assert resp.status_code == 200
    ids = [e["resource"]["id"] for e in resp.json().get("entry", [])]
    assert obs_id in ids
