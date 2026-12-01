"""Test-data factories. Each call returns fresh, unique, obviously fake data."""
import random
import uuid


def unique_tag() -> str:
    return f"qa-{uuid.uuid4().hex[:8]}"


def fhir_patient(family: str | None = None, given: str = "Test", birth_date: str = "1990-01-15") -> dict:
    return {
        "resourceType": "Patient",
        "identifier": [{"system": "urn:qa-framework:test", "value": unique_tag()}],
        "name": [{"use": "official", "family": family or unique_tag(), "given": [given]}],
        "gender": "female",
        "birthDate": birth_date,
    }


def fhir_heart_rate(patient_id: str, bpm: int = 72) -> dict:
    return {
        "resourceType": "Observation",
        "status": "final",
        "category": [{"coding": [{
            "system": "http://terminology.hl7.org/CodeSystem/observation-category", "code": "vital-signs"}]}],
        "code": {"coding": [{"system": "http://loinc.org", "code": "8867-4", "display": "Heart rate"}]},
        "subject": {"reference": f"Patient/{patient_id}"},
        "valueQuantity": {"value": bpm, "unit": "beats/minute", "system": "http://unitsofmeasure.org", "code": "/min"},
    }


def portal_patient(**overrides) -> dict:
    ssn = f"9{random.randint(10, 99)}-{random.randint(10, 99)}-{random.randint(1000, 9999)}"
    data = {
        "first_name": "Test",
        "last_name": unique_tag(),
        "ssn": ssn,
        "dob": "1995-03-14",
        "condition_code": "Z00.00",
    }
    data.update(overrides)
    return data
