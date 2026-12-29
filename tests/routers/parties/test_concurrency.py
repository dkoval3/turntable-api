"""Simultaneous actions on a Party, using real threads and real database locks."""

from collections.abc import Callable

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from httpx2 import Response

from app.domain.parties.standings import Standing
from app.models import Account, Participation, Party
from tests.conftest import Database, all_at_once, logged_in_device
from tests.routers.conftest import PARTIES

ROUNDS = 20


def post(client: TestClient, url: str, body: object = None) -> Callable[[], Response]:
    return lambda: client.post(url, json=body)


def test_simultaneous_starts(app: FastAPI, admin: Account, database: Database) -> None:
    """SC-004: 100 rounds of 10 simultaneous starts."""
    devices = [logged_in_device(app, database, admin) for _ in range(10)]
    for round_number in range(1, 101):
        responses = all_at_once(
            [post(device, PARTIES, {"name": f"Party {n}"}) for n, device in enumerate(devices)]
        )

        assert sorted(r.status_code for r in responses) == [201] + [409] * 9
        assert database.count(Party) == round_number
        assert database.count(Participation) == round_number  # the admin, once in each
        winner = next(r for r in responses if r.status_code == 201)
        assert winner.json()["party"]["id"] == str(database.active_party_id())
        with database.sessions() as session:
            party = session.get_one(Party, database.active_party_id())
        database.end_party(party)


@pytest.mark.parametrize(
    ("action", "before", "after"),
    [
        ("request", "none", "requested"),
        ("request", "invited", "member"),
        ("join", "invited", "member"),
        ("approve", "requested", "member"),
    ],
)
def test_ending_during_another_action(
    app: FastAPI,
    admin: Account,
    sam: Account,
    database: Database,
    action: str,
    before: Standing,
    after: Standing,
) -> None:
    """Either may come first, but once the Party has ended the other action is refused."""
    laptop, phone = (logged_in_device(app, database, admin) for _ in range(2))
    sam_client = logged_in_device(app, database, sam)
    for _ in range(ROUNDS):
        party = database.add_party(admin)
        database.add_participation(party, sam, before)
        url = f"{PARTIES}/{party.id}"
        if action == "approve":
            other = post(phone, f"{url}/users/{sam.id}/approve")
        else:
            other = post(sam_client, f"{url}/{action}")

        ended, response = all_at_once([post(laptop, f"{url}/end"), other])

        assert ended.status_code == 204
        assert database.active_party_id() is None
        if response.status_code == 409:
            assert database.standing(party, sam) == before
        else:
            assert response.is_success
            assert database.standing(party, sam) == after


def test_approving_and_rejecting_at_once(
    app: FastAPI, admin: Account, party: Party, database: Database
) -> None:
    """The first decision counts, and the second is refused."""
    laptop, phone = (logged_in_device(app, database, admin) for _ in range(2))
    for number in range(ROUNDS):
        guest = database.add_account(f"guest-{number}")
        database.add_participation(party, guest, "requested")
        url = f"{PARTIES}/{party.id}/users/{guest.id}"

        approved, rejected = all_at_once(
            [post(laptop, f"{url}/approve"), post(phone, f"{url}/reject")]
        )

        assert sorted([approved.status_code, rejected.status_code]) == [204, 409]
        expected = "member" if approved.status_code == 204 else "rejected"
        assert database.standing(party, guest) == expected


def test_asking_several_times_at_once(
    app: FastAPI, party: Party, database: Database
) -> None:
    """FR-008: at most one waiting request each."""
    for number in range(1, ROUNDS + 1):
        guest = database.add_account(f"guest-{number}")
        devices = [logged_in_device(app, database, guest) for _ in range(5)]

        responses = all_at_once(
            [post(device, f"{PARTIES}/{party.id}/request") for device in devices]
        )

        assert [r.status_code for r in responses] == [200] * 5
        assert database.standing(party, guest) == "requested"
        assert database.count(Participation) == number + 1  # with the admin's
