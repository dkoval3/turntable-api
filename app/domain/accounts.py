"""Rules for what counts as valid account details."""

import re
import unicodedata
from collections.abc import Mapping
from dataclasses import dataclass
from uuid import UUID

from email_validator import validate_email

from app.domain.validation import clean_name


@dataclass(frozen=True)
class Person:
    """An account as other people may see it. Never add an email address here."""

    id: UUID
    username: str
    display_name: str
    is_admin: bool


def clean_username(value: str) -> str:
    if not re.fullmatch(r"[A-Za-z0-9_-]{3,30}", value):
        raise ValueError("Must be 3 to 30 letters (a-z), digits, underscores or hyphens")
    return value


def _clean_email(value: str) -> str:
    try:
        result = validate_email(value, check_deliverability=False, allow_smtputf8=False)
    except ValueError:
        raise ValueError("Must be a valid email address") from None
    return result.normalized


def _clean_password(value: str) -> str:
    if not 8 <= len(value) <= 128:
        raise ValueError("Must be 8 to 128 characters")
    if any(unicodedata.category(character) == "Cs" for character in value):
        raise ValueError("Contains characters that are not allowed")
    return value


_CLEANERS = {
    "username": clean_username,
    "email": _clean_email,
    "display_name": clean_name,
    "password": _clean_password,
}

DETAIL_FIELDS = tuple(_CLEANERS)


def clean_details(submitted: Mapping[str, object]) -> tuple[dict[str, str], dict[str, str]]:
    """Return the cleaned valid details, and a message for each invalid one, both by field."""
    valid: dict[str, str] = {}
    problems: dict[str, str] = {}
    for field, clean in _CLEANERS.items():
        value = submitted.get(field)
        if not isinstance(value, str):
            problems[field] = "Required, and must be text"
            continue
        try:
            valid[field] = clean(value)
        except ValueError as error:
            problems[field] = str(error)
    return valid, problems
