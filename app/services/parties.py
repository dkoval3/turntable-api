"""Starting, joining, configuring and ending Parties.

Every function here runs its own database transaction, and is given the current time if it needs
it.
"""

from collections.abc import Mapping
from datetime import datetime
from uuid import UUID

from app.db import Sessions
from app.domain.parties.views import PartyState
from app.domain.validation import Problem


class NoActivePartyError(Exception):
    """No Party is active."""


class PartyNotActiveError(Exception):
    """Another Party is active, not this one."""


class PartyAlreadyActiveError(Exception):
    """Only one Party can be active at a time."""


class UserNotFoundError(Exception):
    """No account has this ID."""


class InvalidSettingsError(Exception):
    def __init__(self, problems: list[Problem]) -> None:
        super().__init__("Invalid Party settings")
        self.problems = problems


def read_state(sessions: Sessions) -> PartyState:
    """The active Party and every user, all from the same moment."""
    raise NotImplementedError


# The Party itself


def start_party(
    sessions: Sessions,
    admin_id: UUID,
    submitted: Mapping[str, object],
    now: datetime,
    *,
    default_song_limit: int,
    default_time_window_minutes: int,
) -> None:
    raise NotImplementedError


def change_settings(sessions: Sessions, party_id: UUID, submitted: Mapping[str, object]) -> None:
    raise NotImplementedError


def end_party(sessions: Sessions, party_id: UUID, now: datetime) -> None:
    raise NotImplementedError


# What users do for themselves


def ask_to_join(sessions: Sessions, party_id: UUID, account_id: UUID) -> None:
    raise NotImplementedError


def join(sessions: Sessions, party_id: UUID, account_id: UUID) -> None:
    raise NotImplementedError


def leave(sessions: Sessions, party_id: UUID, account_id: UUID) -> None:
    raise NotImplementedError


# What the admin does for a user


def invite(sessions: Sessions, party_id: UUID, account_id: UUID) -> None:
    raise NotImplementedError


def approve(sessions: Sessions, party_id: UUID, account_id: UUID) -> None:
    raise NotImplementedError


def reject(sessions: Sessions, party_id: UUID, account_id: UUID) -> None:
    raise NotImplementedError


def set_song_limit(
    sessions: Sessions, party_id: UUID, account_id: UUID, submitted: Mapping[str, object]
) -> None:
    raise NotImplementedError


def remove_song_limit(sessions: Sessions, party_id: UUID, account_id: UUID) -> None:
    raise NotImplementedError
