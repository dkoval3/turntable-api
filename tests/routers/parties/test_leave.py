"""Leaving and coming back (user story 4)."""

import pytest
from fastapi.testclient import TestClient
from httpx2 import Response

from app.domain.parties.standings import Standing
from app.models import Account, Party
from tests.conftest import Database
from tests.routers.conftest import ACTIVE, API, PARTIES


def leave(client: TestClient, party: Party) -> Response:
    return client.post(f"{PARTIES}/{party.id}/leave")


def outside(party: Party, standing: Standing) -> dict[str, object]:
    return {"party": {"id": str(party.id), "name": "Friday", "standing": standing}}


def test_leaving(
    admin_client: TestClient,
    sam_client: TestClient,
    sam: Account,
    party: Party,
    database: Database,
) -> None:
    """US4.1."""
    database.add_participation(party, sam, "member")

    response = leave(sam_client, party)

    assert response.status_code == 200
    assert response.json() == outside(party, "left")
    assert sam_client.get(ACTIVE).json() == outside(party, "left")
    members = admin_client.get(ACTIVE).json()["party"]["members"]
    assert [member["username"] for member in members] == ["dane"]


@pytest.mark.parametrize("limit", [None, 0, 15])
@pytest.mark.parametrize("action", ["join", "request"])
def test_rejoining_needs_no_approval_and_keeps_the_limit(
    sam_client: TestClient,
    sam: Account,
    party: Party,
    database: Database,
    limit: int | None,
    action: str,
) -> None:
    """US4.2, FR-016 and FR-017."""
    database.add_participation(party, sam, "member", limit)
    assert leave(sam_client, party).status_code == 200

    response = sam_client.post(f"{PARTIES}/{party.id}/{action}")

    assert response.status_code == 200
    assert response.json()["party"]["standing"] == "member"
    assert response.json()["party"]["song_limit"] == (10 if limit is None else limit)
    participation = database.participation(party, sam)
    assert participation is not None
    assert participation.individual_song_limit == limit


def test_admin_cannot_leave(admin_client: TestClient, party: Party, database: Database) -> None:
    """US4.3."""
    before = database.party_rows()

    response = leave(admin_client, party)

    assert response.status_code == 409
    assert "end the party" in response.json()["detail"].lower()
    assert database.party_rows() == before


def test_approval_ends_with_the_party(
    admin_client: TestClient,
    sam_client: TestClient,
    sam: Account,
    party: Party,
    database: Database,
) -> None:
    """US4.4."""
    database.add_participation(party, sam, "member")
    assert leave(sam_client, party).status_code == 200
    assert admin_client.post(f"{PARTIES}/{party.id}/end").status_code == 204
    new = admin_client.post(PARTIES, json={"name": "Saturday"}).json()["party"]

    assert sam_client.get(ACTIVE).json()["party"]["standing"] == "none"
    assert sam_client.post(f"{PARTIES}/{new['id']}/join").status_code == 403


@pytest.mark.parametrize("standing", ["none", "requested", "rejected", "invited", "left"])
def test_leaving_without_being_a_member_changes_nothing(
    sam_client: TestClient, sam: Account, party: Party, database: Database, standing: Standing
) -> None:
    """Includes leaving twice."""
    database.add_participation(party, sam, standing)
    before = database.party_rows()

    response = leave(sam_client, party)

    assert response.status_code == 200
    assert response.json() == outside(party, standing)
    assert database.party_rows() == before


def test_logging_out_does_not_leave(
    admin_client: TestClient,
    sam_client: TestClient,
    sam: Account,
    party: Party,
    database: Database,
) -> None:
    database.add_participation(party, sam, "member")

    assert sam_client.post(f"{API}/logout").status_code == 204

    response = admin_client.get(ACTIVE)
    assert response.status_code == 200
    members = response.json()["party"]["members"]
    assert [member["username"] for member in members] == ["dane", "sam"]
