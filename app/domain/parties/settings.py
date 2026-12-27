"""Rules for a Party's name, song limits and time window."""

from collections.abc import Mapping
from dataclasses import dataclass

from app.domain.validation import Problem


@dataclass(frozen=True)
class PartySettings:
    """Submitted settings. None means that the setting was left out."""

    name: str | None = None
    default_song_limit: int | None = None
    time_window_minutes: int | None = None


def check_settings(
    submitted: Mapping[str, object], *, name_required: bool
) -> tuple[PartySettings, list[Problem]]:
    """Return the valid settings, and every problem with the others."""
    raise NotImplementedError


def check_song_limit(submitted: Mapping[str, object]) -> tuple[int | None, list[Problem]]:
    """Return one user's song limit, or what is wrong with it."""
    raise NotImplementedError
