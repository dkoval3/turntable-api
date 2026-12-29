"""Rules for a Party's name, song limits and time window."""

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import Any

from app.domain.validation import Problem, clean_name


@dataclass(frozen=True)
class PartySettings:
    """Submitted settings. None means that the setting was left out."""

    name: str | None = None
    default_song_limit: int | None = None
    time_window_minutes: int | None = None


def _clean_party_name(value: object) -> str:
    if not isinstance(value, str):
        raise ValueError("Required, and must be text")
    return clean_name(value)


def _clean_whole_number(value: object, lowest: int, highest: int) -> int:
    # Python treats True as 1, so it has to be refused separately.
    if (
        not isinstance(value, int)
        or isinstance(value, bool)
        or not lowest <= value <= highest
    ):
        raise ValueError(f"Must be a whole number from {lowest} to {highest}")
    return value


def _clean_song_limit(value: object) -> int:
    return _clean_whole_number(value, 0, 100)


def _clean_time_window(value: object) -> int:
    return _clean_whole_number(value, 1, 1440)


_CLEANERS: dict[str, Callable[[object], object]] = {
    "name": _clean_party_name,
    "default_song_limit": _clean_song_limit,
    "time_window_minutes": _clean_time_window,
}


def check_settings(
    submitted: Mapping[str, object], *, name_required: bool
) -> tuple[PartySettings, list[Problem]]:
    """Return the valid settings, and every problem with the others."""
    valid: dict[str, Any] = {}
    problems: list[Problem] = []
    for field, clean in _CLEANERS.items():
        if field in submitted or (field == "name" and name_required):
            try:
                valid[field] = clean(submitted.get(field))
            except ValueError as error:
                problems.append(Problem(field, str(error)))
    return PartySettings(**valid), problems


def check_song_limit(submitted: Mapping[str, object]) -> tuple[int | None, list[Problem]]:
    """Return one user's song limit, or what is wrong with it."""
    try:
        return _clean_song_limit(submitted.get("song_limit")), []
    except ValueError as error:
        return None, [Problem("song_limit", str(error))]
