"""Who sees what: every cell of the FR-034 table (also FR-024, FR-032 and FR-033).

Whole results are compared, so showing someone too much fails as well as showing too little.
"""

from dataclasses import replace
from uuid import UUID

import pytest

from app.domain.accounts import Person
from app.domain.parties.standings import Standing
from app.domain.parties.views import (
    ActiveParty,
    AdminParty,
    Member,
    MemberParty,
    Participant,
    PartyResponse,
    PartyState,
    PartySummary,
    UserEntry,
    UserList,
    party_view,
    user_list,
)

PARTY = ActiveParty(UUID(int=100), "Friday", default_song_limit=10, time_window_minutes=60)


def participant(
    number: int,
    username: str,
    standing: Standing,
    limit: int | None = None,
    *,
    is_admin: bool = False,
) -> Participant:
    person = Person(UUID(int=number), username, f"{username} K", is_admin)
    return Participant(person, standing, limit)


ADMIN = participant(1, "dane", "member", is_admin=True)
# Not in order, and "Zoe" would sort before "amy" if capitals counted.
OTHERS = (
    participant(2, "Zoe", "member", 15),
    participant(3, "amy", "member"),
    participant(4, "Bob", "member", 0),
    participant(5, "ivy", "invited", 3),
    participant(6, "lee", "left", 4),
    participant(7, "ray", "requested"),
    participant(8, "rex", "rejected"),
    participant(9, "Nia", "none"),
)
STATE = PartyState(PARTY, (*OTHERS, ADMIN))
MEMBERS = [Member("amy", "amy K"), Member("Bob", "Bob K"), Member("dane", "dane K"),
           Member("Zoe", "Zoe K")]


@pytest.mark.parametrize(
    ("number", "standing"),
    [(5, "invited"), (6, "left"), (7, "requested"), (8, "rejected"), (9, "none")],
)
def test_people_outside_the_party_see_only_its_name(number: int, standing: Standing) -> None:
    expected = PartySummary(id=PARTY.id, name="Friday", standing=standing)

    assert party_view(STATE, UUID(int=number)) == PartyResponse(expected)


@pytest.mark.parametrize(("number", "song_limit"), [(2, 15), (3, 10), (4, 0)])
def test_members_see_who_is_in_and_their_own_limit(number: int, song_limit: int) -> None:
    expected = MemberParty(
        id=PARTY.id,
        name="Friday",
        standing="member",
        time_window_minutes=60,
        song_limit=song_limit,
        members=MEMBERS,
    )

    assert party_view(STATE, UUID(int=number)) == PartyResponse(expected)


@pytest.mark.parametrize(("individual", "song_limit"), [(None, 10), (20, 20), (0, 0)])
def test_admin_also_sees_the_default_limit(individual: int | None, song_limit: int) -> None:
    admin = replace(ADMIN, individual_song_limit=individual)
    expected = AdminParty(
        id=PARTY.id,
        name="Friday",
        standing="member",
        time_window_minutes=60,
        song_limit=song_limit,
        members=MEMBERS,
        default_song_limit=10,
    )

    assert party_view(PartyState(PARTY, (*OTHERS, admin)), admin.person.id) == PartyResponse(
        expected
    )


def test_user_list_shows_everyone_and_their_limits() -> None:
    def entry(
        number: int, username: str, standing: Standing, limit: int, individual: int | None
    ) -> UserEntry:
        return UserEntry(
            id=UUID(int=number),
            username=username,
            display_name=f"{username} K",
            standing=standing,
            song_limit=limit,
            individual_song_limit=individual,
        )

    assert user_list(STATE) == UserList(
        [
            entry(3, "amy", "member", 10, None),
            entry(4, "Bob", "member", 0, 0),
            entry(1, "dane", "member", 10, None),
            entry(5, "ivy", "invited", 3, 3),
            entry(6, "lee", "left", 4, 4),
            entry(9, "Nia", "none", 10, None),
            entry(7, "ray", "requested", 10, None),
            entry(8, "rex", "rejected", 10, None),
            entry(2, "Zoe", "member", 15, 15),
        ]
    )


def test_no_active_party() -> None:
    state = PartyState(
        None,
        (participant(2, "Zoe", "none"), participant(1, "dane", "none", is_admin=True)),
    )

    for number in (1, 2):
        assert party_view(state, UUID(int=number)) == PartyResponse(None)
    assert user_list(state) == UserList(
        [
            UserEntry(UUID(int=1), "dane", "dane K", "none", None, None),
            UserEntry(UUID(int=2), "Zoe", "Zoe K", "none", None, None),
        ]
    )
