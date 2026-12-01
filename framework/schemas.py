"""JSON Schemas used to validate API response contracts."""

FHIR_PATIENT = {
    "type": "object",
    "required": ["resourceType", "id", "meta", "name"],
    "properties": {
        "resourceType": {"const": "Patient"},
        "id": {"type": "string", "minLength": 1},
        "meta": {"type": "object", "required": ["versionId"]},
        "name": {"type": "array", "minItems": 1},
        "birthDate": {"type": "string", "pattern": r"^\d{4}(-\d{2}(-\d{2})?)?$"},
    },
}

FHIR_BUNDLE = {
    "type": "object",
    "required": ["resourceType", "type"],
    "properties": {
        "resourceType": {"const": "Bundle"},
        "type": {"const": "searchset"},
        "entry": {"type": "array"},
    },
}

PORTAL_PATIENT = {
    "type": "object",
    "required": ["id", "first_name", "last_name", "ssn", "dob", "condition_code"],
    "additionalProperties": False,
    "properties": {
        "id": {"type": "integer"},
        "first_name": {"type": "string"},
        "last_name": {"type": "string"},
        "ssn": {"type": "string", "pattern": r"^\*\*\*-\*\*-\d{4}$"},
        "dob": {"type": "string", "pattern": r"^\d{4}-\*\*-\*\*$"},
        "condition_code": {"type": "string"},
    },
}
