"""Who may see what about a Party. See FR-034 in specs/002-party-management.

Both ordinary requests and live updates use these, so they cannot disagree.
"""

from dataclasses import dataclass
from uuid import UUID

from app.domain.accounts import Person
from app.domain.parties.standings import Standing

# What the views are built from


@dataclass(frozen=True)
class ActiveParty:
    id: UUID
    name: str
    default_song_limit: int
    time_window_minutes: int


@dataclass(frozen=True)
class Participant:
    """Any user, including those whose standing is "none"."""

    person: Person
    standing: Standing
    individual_song_limit: int | None


@dataclass(frozen=True)
class PartyState:
    """Everything, so never send this to anyone."""

    party: ActiveParty | None
    participants: tuple[Participant, ...]


# What people are shown


@dataclass(frozen=True)
class Member:
    username: str
    display_name: str


@dataclass(frozen=True)
class PartySummary:
    """For anyone who is not in the Party."""

    id: UUID
    name: str
    standing: Standing


@dataclass(frozen=True)
class MemberParty(PartySummary):
    time_window_minutes: int
    song_limit: int
    members: list[Member]


@dataclass(frozen=True)
class AdminParty(MemberParty):
    default_song_limit: int


@dataclass(frozen=True)
class PartyResponse:
    party: AdminParty | MemberParty | PartySummary | None


@dataclass(frozen=True)
class UserEntry:
    """One user as the admin sees them. The limits are empty when no Party is active."""

    id: UUID
    username: str
    display_name: str
    standing: Standing
    song_limit: int | None
    individual_song_limit: int | None


@dataclass(frozen=True)
class UserList:
    users: list[UserEntry]


def party_view(state: PartyState, account_id: UUID) -> PartyResponse:
    """The active Party as one user may see it."""
    raise NotImplementedError


def user_list(state: PartyState) -> UserList:
    """Every user, for the admin only."""
    raise NotImplementedError
