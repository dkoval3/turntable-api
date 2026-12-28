"""Who may see what about a Party. See FR-034 in specs/002-party-management.

Both ordinary requests and live updates use these, so they cannot disagree.
"""

from dataclasses import dataclass
from uuid import UUID

from app.domain.accounts import Person
from app.domain.parties.standings import Standing
from app.domain.song_limits import song_limit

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
    party = state.party
    if party is None:
        return PartyResponse(None)

    me = next(user for user in state.participants if user.person.id == account_id)
    if me.standing != "member":
        return PartyResponse(PartySummary(party.id, party.name, me.standing))

    member_party = MemberParty(
        id=party.id,
        name=party.name,
        standing=me.standing,
        time_window_minutes=party.time_window_minutes,
        song_limit=song_limit(me.individual_song_limit, party.default_song_limit),
        members=[
            Member(user.person.username, user.person.display_name)
            for user in _by_username(state.participants)
            if user.standing == "member"
        ],
    )
    if not me.person.is_admin:
        return PartyResponse(member_party)
    return PartyResponse(
        AdminParty(**vars(member_party), default_song_limit=party.default_song_limit)
    )


def user_list(state: PartyState) -> UserList:
    """Every user, for the admin only."""
    party = state.party
    return UserList(
        [
            UserEntry(
                id=user.person.id,
                username=user.person.username,
                display_name=user.person.display_name,
                standing=user.standing,
                song_limit=None
                if party is None
                else song_limit(user.individual_song_limit, party.default_song_limit),
                individual_song_limit=user.individual_song_limit,
            )
            for user in _by_username(state.participants)
        ]
    )


def _by_username(participants: tuple[Participant, ...]) -> list[Participant]:
    """Sorted here and not by Postgres, whose order depends on how it was set up."""
    return sorted(participants, key=lambda user: user.person.username.lower())
