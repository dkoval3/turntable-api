"""Asking to join, joining, and the admin's decisions (user story 2)."""

from collections.abc import Callable
from uuid import uuid4

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from httpx2 import Response

from app.domain.parties.standings import Standing
from app.models import Account, Participation, Party
from tests.conftest import Database, logged_in_device
from tests.routers.conftest import ACTIVE, PARTIES, USERS


def ask(client: TestClient, party: Party) -> Response:
    return client.post(f"{PARTIES}/{party.id}/request")


def join(client: TestClient, party: Party) -> Response:
    return client.post(f"{PARTIES}/{party.id}/join")


def decide(client: TestClient, party: Party, account: Account, decision: str) -> Response:
    return client.post(f"{PARTIES}/{party.id}/users/{account.id}/{decision}")


def outside(party: Party, standing: Standing) -> dict[str, object]:
    return {"party": {"id": str(party.id), "name": "Friday", "standing": standing}}


def test_asking_waits_for_the_admin(
    sam_client: TestClient, sam: Account, party: Party, database: Database
) -> None:
    """US2.1."""
    response = ask(sam_client, party)

    assert response.status_code == 200
    assert response.json() == outside(party, "requested")
    assert database.standing(party, sam) == "requested"


def test_approving_makes_the_user_a_member(
    admin_client: TestClient,
    sam_client: TestClient,
    sam: Account,
    party: Party,
    database: Database,
) -> None:
    """US2.2. They then see everyone in the Party."""
    database.add_participation(party, sam, "requested")

    response = decide(admin_client, party, sam, "approve")

    assert response.status_code == 204
    assert response.content == b""
    assert database.standing(party, sam) == "member"
    assert sam_client.get(ACTIVE).json() == {
        "party": {
            "id": str(party.id),
            "name": "Friday",
            "standing": "member",
            "time_window_minutes": 60,
            "song_limit": 10,
            "members": [
                {"username": "dane", "display_name": "Dane"},
                {"username": "sam", "display_name": "Sam"},
            ],
        }
    }


def test_rejecting_keeps_the_user_out(
    admin_client: TestClient,
    sam_client: TestClient,
    sam: Account,
    party: Party,
    database: Database,
) -> None:
    """US2.3."""
    database.add_participation(party, sam, "requested")

    assert decide(admin_client, party, sam, "reject").status_code == 204

    assert database.standing(party, sam) == "rejected"
    assert sam_client.get(ACTIVE).json() == outside(party, "rejected")


@pytest.mark.parametrize("standing", ["rejected", "requested"])
def test_asking_again(
    sam_client: TestClient, sam: Account, party: Party, database: Database, standing: Standing
) -> None:
    """US2.4 and US2.5. There is still only one request."""
    database.add_participation(party, sam, standing)

    response = ask(sam_client, party)

    assert response.status_code == 200
    assert response.json() == outside(party, "requested")
    assert database.standing(party, sam) == "requested"
    assert database.count(Participation) == 2  # with the admin's


def test_admin_sees_waiting_requests(
    admin_client: TestClient, sam: Account, party: Party, database: Database
) -> None:
    """FR-009."""
    database.add_participation(party, sam, "requested")
    database.add_participation(party, database.add_account("alex"), "invited")

    response = admin_client.get(USERS)

    assert response.status_code == 200
    waiting = [user for user in response.json()["users"] if user["standing"] == "requested"]
    assert [(user["username"], user["display_name"]) for user in waiting] == [("sam", "Sam")]


def test_ordinary_user_cannot_view_requests(
    app: FastAPI, sam: Account, party: Party, database: Database
) -> None:
    """US2.6."""
    database.add_participation(party, sam, "requested")
    alex = database.add_account("alex")
    database.add_participation(party, alex, "member")

    assert logged_in_device(app, database, alex).get(USERS).status_code == 403


@pytest.mark.parametrize("decision", ["approve", "reject"])
def test_ordinary_user_cannot_decide(
    app: FastAPI, sam: Account, party: Party, database: Database, decision: str
) -> None:
    """US2.6, including for their own request."""
    database.add_participation(party, sam, "requested")
    alex = database.add_account("alex")
    database.add_participation(party, alex, "member")

    for account in (alex, sam):
        client = logged_in_device(app, database, account)
        assert decide(client, party, sam, decision).status_code == 403
        assert database.standing(party, sam) == "requested"


def test_asking_without_an_active_party(
    sam_client: TestClient, admin: Account, database: Database
) -> None:
    """US2.7."""
    ended = database.add_party(admin, ended=True)

    response = ask(sam_client, ended)

    assert response.status_code == 409
    assert response.json() == {"detail": "There is no active Party"}
    assert database.count(Participation) == 1  # only the admin's


@pytest.mark.parametrize("standing", ["none", "requested", "rejected"])
def test_joining_without_approval(
    sam_client: TestClient, sam: Account, party: Party, database: Database, standing: Standing
) -> None:
    """SC-005. No request is created for them."""
    database.add_participation(party, sam, standing)
    before = database.party_rows()

    response = join(sam_client, party)

    assert response.status_code == 403
    assert isinstance(response.json()["detail"], str)
    assert database.party_rows() == before


@pytest.mark.parametrize("standing", ["invited", "left"])
def test_asking_with_approval_joins_straight_away(
    sam_client: TestClient, sam: Account, party: Party, database: Database, standing: Standing
) -> None:
    database.add_participation(party, sam, standing)

    response = ask(sam_client, party)

    assert response.status_code == 200
    assert response.json()["party"]["standing"] == "member"
    assert database.standing(party, sam) == "member"


@pytest.mark.parametrize("action", [ask, join])
@pytest.mark.parametrize("who", ["sam", "admin"])
def test_members_joining_again_changes_nothing(
    admin_client: TestClient,
    sam_client: TestClient,
    sam: Account,
    party: Party,
    database: Database,
    who: str,
    action: Callable[[TestClient, Party], Response],
) -> None:
    database.add_participation(party, sam, "member", 3)
    before = database.party_rows()

    response = action(admin_client if who == "admin" else sam_client, party)

    assert response.status_code == 200
    assert response.json()["party"]["standing"] == "member"
    assert database.party_rows() == before


@pytest.mark.parametrize("decision", ["approve", "reject"])
@pytest.mark.parametrize("standing", ["none", "rejected", "invited", "member", "left"])
def test_deciding_without_a_waiting_request(
    admin_client: TestClient,
    sam: Account,
    party: Party,
    database: Database,
    standing: Standing,
    decision: str,
) -> None:
    database.add_participation(party, sam, standing)
    before = database.party_rows()

    assert decide(admin_client, party, sam, decision).status_code == 409
    assert database.party_rows() == before


@pytest.mark.parametrize("decision", ["approve", "reject"])
def test_deciding_for_an_unknown_user(
    admin_client: TestClient, party: Party, database: Database, decision: str
) -> None:
    before = database.party_rows()

    response = admin_client.post(f"{PARTIES}/{party.id}/users/{uuid4()}/{decision}")

    assert response.status_code == 404
    assert database.party_rows() == before


def test_an_ended_party_is_reported_before_an_unknown_user(
    admin_client: TestClient, admin: Account, database: Database
) -> None:
    """The contract's order of checks: 409, then 404."""
    ended = database.add_party(admin, ended=True)

    response = admin_client.post(f"{PARTIES}/{ended.id}/users/{uuid4()}/approve")

    assert response.status_code == 409
    assert response.json() == {"detail": "There is no active Party"}
