"""The list of users, and inviting them (user story 3)."""

from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from httpx2 import Response

from app.domain.parties.standings import Standing
from app.models import Account, Party
from tests.conftest import Database
from tests.routers.conftest import ACTIVE, PARTIES, USERS


def invite(client: TestClient, party: Party, account_id: UUID) -> Response:
    return client.post(f"{PARTIES}/{party.id}/users/{account_id}/invite")


def test_user_list(
    admin_client: TestClient, admin: Account, sam: Account, party: Party, database: Database
) -> None:
    """US3.1. Sorted by username, ignoring capitals. Comparing it all proves there is no email."""
    zoe, bob = database.add_account("Zoe"), database.add_account("Bob")
    database.add_participation(party, sam, "requested")
    database.add_participation(party, zoe, "invited", 0)

    response = admin_client.get(USERS)

    def entry(
        account: Account, standing: Standing, song_limit: int, individual: int | None
    ) -> dict[str, object]:
        return {
            "id": str(account.id),
            "username": account.username,
            "display_name": account.display_name,
            "standing": standing,
            "song_limit": song_limit,
            "individual_song_limit": individual,
        }

    assert response.status_code == 200
    assert response.json() == {
        "users": [
            entry(bob, "none", 10, None),
            entry(admin, "member", 10, None),
            entry(sam, "requested", 10, None),
            entry(zoe, "invited", 0, 0),
        ]
    }


def test_user_list_without_an_active_party(
    admin_client: TestClient, admin: Account, sam: Account, database: Database
) -> None:
    ended = database.add_party(admin, ended=True)
    database.add_participation(ended, sam, "member", 5)

    response = admin_client.get(USERS)

    assert response.status_code == 200
    users = response.json()["users"]
    assert [user["username"] for user in users] == ["dane", "sam"]
    for user in users:
        assert user["standing"] == "none"
        assert user["song_limit"] is None
        assert user["individual_song_limit"] is None


@pytest.mark.parametrize("standing", ["none", "rejected"])
def test_invited_user_joins_when_ready(
    admin_client: TestClient,
    sam_client: TestClient,
    sam: Account,
    party: Party,
    database: Database,
    standing: Standing,
) -> None:
    """US3.2, US3.3 and US3.5."""
    database.add_participation(party, sam, standing)

    response = invite(admin_client, party, sam.id)

    assert response.status_code == 204
    assert response.content == b""
    assert sam_client.get(ACTIVE).json() == {
        "party": {"id": str(party.id), "name": "Friday", "standing": "invited"}
    }

    joined = sam_client.post(f"{PARTIES}/{party.id}/join")

    assert joined.status_code == 200
    assert joined.json()["party"]["standing"] == "member"
    assert [m["username"] for m in joined.json()["party"]["members"]] == ["dane", "sam"]
    assert database.standing(party, sam) == "member"


def test_inviting_approves_a_waiting_request(
    admin_client: TestClient, sam: Account, party: Party, database: Database
) -> None:
    """US3.4."""
    database.add_participation(party, sam, "requested")

    assert invite(admin_client, party, sam.id).status_code == 204
    assert database.standing(party, sam) == "member"


@pytest.mark.parametrize("standing", ["invited", "member", "left"])
def test_inviting_someone_already_approved_changes_nothing(
    admin_client: TestClient, sam: Account, party: Party, database: Database, standing: Standing
) -> None:
    """US3.6. Someone who left can already rejoin."""
    database.add_participation(party, sam, standing, 4)
    before = database.party_rows()

    assert invite(admin_client, party, sam.id).status_code == 204
    assert database.party_rows() == before


def test_ordinary_user_cannot_list_or_invite(
    sam_client: TestClient, sam: Account, party: Party, database: Database
) -> None:
    """US3.7, including inviting themselves."""
    database.add_participation(party, sam, "requested")
    alex = database.add_account("alex")
    before = database.party_rows()

    assert sam_client.get(USERS).status_code == 403
    for account in (alex, sam):
        assert invite(sam_client, party, account.id).status_code == 403
    assert database.party_rows() == before


def test_inviting_an_unknown_user(
    admin_client: TestClient, party: Party, database: Database
) -> None:
    before = database.party_rows()

    response = invite(admin_client, party, uuid4())

    assert response.status_code == 404
    # Not FastAPI's message for an address that does not exist.
    assert response.json()["detail"] != "Not Found"
    assert database.party_rows() == before
