"""Helpers for detecting unmasked PHI (protected health information) in text."""
import re

SSN_PATTERN = re.compile(r"\b\d{3}-\d{2}-\d{4}\b")          # full, unmasked SSN
FULL_DOB_PATTERN = re.compile(r"\b(19|20)\d{2}-\d{2}-\d{2}\b")  # full YYYY-MM-DD date


def find_unmasked_ssns(text: str) -> list[str]:
    return SSN_PATTERN.findall(text)


def contains_value(text: str, values: list[str]) -> list[str]:
    """Return which of the given sensitive values appear verbatim in the text."""
    return [v for v in values if v in text]
