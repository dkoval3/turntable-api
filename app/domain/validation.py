"""Rules for valid input that several features share."""

import unicodedata
from dataclasses import dataclass


@dataclass(frozen=True)
class Problem:
    """Something wrong with one field. Never includes the submitted value."""

    # Empty if the problem is with the whole request.
    field: str | None
    message: str


def clean_name(value: str) -> str:
    """Check a name that people see, and remove the spaces around it."""
    value = value.strip()
    if not 1 <= len(value) <= 50:
        raise ValueError("Must be 1 to 50 characters")
    # Cc is control characters and Cs is broken Unicode.
    if any(unicodedata.category(character) in ("Cc", "Cs") for character in value):
        raise ValueError("Contains characters that are not allowed")
    return value
