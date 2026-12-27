"""Changing the name, limits and time window (user story 5).

Every valid and invalid value is tested in tests/domain/parties. These check that each endpoint
uses those rules.
"""

from uuid import UUID, uuid4

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from httpx2 import Response

from app.domain.parties.standings import Standing
from app.models import Account, Party
from tests.conftest import Database, logged_in_device
from tests.routers.conftest import ACTIVE, PARTIES, USERS

LIMIT = "Must be a whole number from 0 to 100"
WINDOW = "Must be a whole number from 1 to 1440"
NOT_AN_OBJECT = {"detail": [{"field": None, "message": "Must be a JSON object"}]}


def change(client: TestClient, party: Party, **settings: object) -> Response:
    return client.patch(f"{PARTIES}/{party.id}", json=settings)


def limit_url(party: Party, account_id: UUID) -> str:
    return f"{PARTIES}/{party.id}/users/{account_id}/song-limit"


def set_limit(client: TestClient, party: Party, account: Account, limit: object) -> Response:
    return client.put(limit_url(party, account.id), json={"song_limit": limit})


def my_limit(client: TestClient) -> object:
    return client.get(ACTIVE).json()["party"]["song_limit"]


@pytest.fixture
def alex_client(app: FastAPI, party: Party, database: Database) -> TestClient:
    """A member with no individual limit."""
    alex = database.add_account("alex")
    database.add_participation(party, alex, "member")
    return logged_in_device(app, database, alex)


# The Party's settings


def test_renaming(admin_client: TestClient, sam_client: TestClient, party: Party) -> None:
    """US5.1. Settings left out keep their values."""
    response = change(admin_client, party, name="  Saturday ")

    assert response.status_code == 200
    changed = response.json()["party"]
    assert changed["name"] == "Saturday"
    assert (changed["default_song_limit"], changed["time_window_minutes"]) == (10, 60)
    assert sam_client.get(ACTIVE).json()["party"]["name"] == "Saturday"


def test_individual_limits_override_the_default(
    admin_client: TestClient,
    sam_client: TestClient,
    alex_client: TestClient,
    sam: Account,
    party: Party,
    database: Database,
) -> None:
    """US5.2 to US5.4."""
    database.add_participation(party, sam, "member")

    response = set_limit(admin_client, party, sam, 15)
    assert response.status_code == 204
    assert response.content == b""
    assert (my_limit(sam_client), my_limit(alex_client), my_limit(admin_client)) == (15, 10, 10)

    assert change(admin_client, party, default_song_limit=5).status_code == 200
    assert (my_limit(sam_client), my_limit(alex_client), my_limit(admin_client)) == (15, 5, 5)

    assert admin_client.delete(limit_url(party, sam.id)).status_code == 204
    assert my_limit(sam_client) == 5


def test_limits_of_zero(
    admin_client: TestClient,
    sam_client: TestClient,
    alex_client: TestClient,
    sam: Account,
    party: Party,
    database: Database,
) -> None:
    """US5.5."""
    database.add_participation(party, sam, "member")

    assert set_limit(admin_client, party, sam, 0).status_code == 204
    assert (my_limit(sam_client), my_limit(alex_client)) == (0, 10)
    users = {user["username"]: user for user in admin_client.get(USERS).json()["users"]}
    assert users["sam"]["individual_song_limit"] == 0
    assert users["alex"]["individual_song_limit"] is None

    assert set_limit(admin_client, party, sam, 7).status_code == 204
    assert change(admin_client, party, default_song_limit=0).status_code == 200
    assert (my_limit(sam_client), my_limit(alex_client)) == (7, 0)


def test_changing_the_time_window(
    admin_client: TestClient,
    sam_client: TestClient,
    alex_client: TestClient,
    sam: Account,
    party: Party,
    database: Database,
) -> None:
    """US5.6."""
    database.add_participation(party, sam, "member", 15)

    assert change(admin_client, party, time_window_minutes=120).status_code == 200

    for client, limit in ((sam_client, 15), (alex_client, 10)):
        mine = client.get(ACTIVE).json()["party"]
        assert (mine["song_limit"], mine["time_window_minutes"]) == (limit, 120)


@pytest.mark.parametrize(
    ("field", "value", "message"),
    [
        ("name", "", "Must be 1 to 50 characters"),
        ("name", "x" * 51, "Must be 1 to 50 characters"),
        ("name", "Fri\nday", "Contains characters that are not allowed"),
        ("name", None, "Required, and must be text"),
        ("default_song_limit", -1, LIMIT),
        ("default_song_limit", 101, LIMIT),
        ("default_song_limit", 10.0, LIMIT),
        ("default_song_limit", "10", LIMIT),
        ("default_song_limit", True, LIMIT),
        ("default_song_limit", None, LIMIT),
        ("time_window_minutes", 0, WINDOW),
        ("time_window_minutes", 1441, WINDOW),
        ("time_window_minutes", 60.0, WINDOW),
        ("time_window_minutes", "60", WINDOW),
        ("time_window_minutes", True, WINDOW),
        ("time_window_minutes", None, WINDOW),
    ],
)
def test_invalid_settings(
    admin_client: TestClient,
    party: Party,
    database: Database,
    field: str,
    value: object,
    message: str,
) -> None:
    """US5.7."""
    before = database.party_rows()

    response = change(admin_client, party, **{field: value})

    assert response.status_code == 422
    assert response.json() == {"detail": [{"field": field, "message": message}]}
    assert database.party_rows() == before


def test_every_problem_is_reported_and_nothing_changes(
    admin_client: TestClient, party: Party, database: Database
) -> None:
    """FR-025. The valid name is not saved either."""
    before = database.party_rows()

    response = change(
        admin_client, party, name="Saturday", default_song_limit=101, time_window_minutes=0
    )

    assert response.status_code == 422
    problems = response.json()["detail"]
    assert sorted((problem["field"], problem["message"]) for problem in problems) == [
        ("default_song_limit", LIMIT),
        ("time_window_minutes", WINDOW),
    ]
    assert database.party_rows() == before


@pytest.mark.parametrize("body", [{}, {"unknown": 1}])
def test_changing_no_settings(
    admin_client: TestClient, party: Party, database: Database, body: dict[str, object]
) -> None:
    before = database.party_rows()

    assert change(admin_client, party, **body).status_code == 200
    assert database.party_rows() == before


@pytest.mark.parametrize("content", [b"", b"{", b"[1]", b'"name"', b"null", b"\xff"])
def test_bodies_that_are_not_json_objects(
    admin_client: TestClient, sam: Account, party: Party, database: Database, content: bytes
) -> None:
    database.add_participation(party, sam, "member")
    before = database.party_rows()

    for method, url in (
        ("POST", PARTIES),
        ("PATCH", f"{PARTIES}/{party.id}"),
        ("PUT", limit_url(party, sam.id)),
    ):
        response = admin_client.request(method, url, content=content)
        assert response.status_code == 422
        assert response.json() == NOT_AN_OBJECT
    assert database.party_rows() == before


def test_an_invalid_body_is_reported_before_an_ended_party(
    admin_client: TestClient, admin: Account, sam: Account, database: Database
) -> None:
    """The contract's order of checks: 422, then 409."""
    ended = database.add_party(admin, ended=True)
    database.add_participation(ended, sam, "member")

    assert change(admin_client, ended, name="").status_code == 422
    assert set_limit(admin_client, ended, sam, 101).status_code == 422


# Individual limits


@pytest.mark.parametrize("value", [-1, 101, 10.0, "10", True, None])
def test_invalid_individual_limits(
    admin_client: TestClient, sam: Account, party: Party, database: Database, value: object
) -> None:
    """US5.7."""
    database.add_participation(party, sam, "member", 4)
    before = database.party_rows()

    response = set_limit(admin_client, party, sam, value)

    assert response.status_code == 422
    assert response.json() == {"detail": [{"field": "song_limit", "message": LIMIT}]}
    assert database.party_rows() == before


def test_individual_limit_is_required(
    admin_client: TestClient, sam: Account, party: Party, database: Database
) -> None:
    database.add_participation(party, sam, "member")

    response = admin_client.put(limit_url(party, sam.id), json={})

    assert response.status_code == 422
    assert response.json() == {"detail": [{"field": "song_limit", "message": LIMIT}]}


@pytest.mark.parametrize("standing", ["invited", "member", "left"])
def test_anyone_approved_can_have_a_limit(
    admin_client: TestClient, sam: Account, party: Party, database: Database, standing: Standing
) -> None:
    """FR-022. Setting, changing and removing a limit does not affect their standing."""
    database.add_participation(party, sam, standing)

    for limit in (15, 0):
        assert set_limit(admin_client, party, sam, limit).status_code == 204
        participation = database.participation(party, sam)
        assert participation is not None
        assert (participation.standing, participation.individual_song_limit) == (standing, limit)

    for _ in range(2):  # removing a limit that is not set also succeeds
        assert admin_client.delete(limit_url(party, sam.id)).status_code == 204
        participation = database.participation(party, sam)
        assert participation is not None
        assert (participation.standing, participation.individual_song_limit) == (standing, None)


def test_admin_can_change_their_own_limit(
    admin_client: TestClient, admin: Account, party: Party
) -> None:
    assert set_limit(admin_client, party, admin, 50).status_code == 204

    mine = admin_client.get(ACTIVE).json()["party"]
    assert (mine["song_limit"], mine["default_song_limit"]) == (50, 10)


@pytest.mark.parametrize("standing", ["none", "requested", "rejected"])
def test_limits_need_approval(
    admin_client: TestClient, sam: Account, party: Party, database: Database, standing: Standing
) -> None:
    database.add_participation(party, sam, standing)
    before = database.party_rows()

    assert set_limit(admin_client, party, sam, 5).status_code == 409
    assert admin_client.delete(limit_url(party, sam.id)).status_code == 409
    assert database.party_rows() == before


def test_limits_for_an_unknown_user(admin_client: TestClient, party: Party) -> None:
    url = limit_url(party, uuid4())

    assert admin_client.put(url, json={"song_limit": 5}).status_code == 404
    assert admin_client.delete(url).status_code == 404


def test_a_limit_survives_leaving_and_rejoining(
    admin_client: TestClient,
    sam_client: TestClient,
    sam: Account,
    party: Party,
    database: Database,
) -> None:
    """FR-017."""
    database.add_participation(party, sam, "member")
    assert set_limit(admin_client, party, sam, 3).status_code == 204

    assert sam_client.post(f"{PARTIES}/{party.id}/leave").status_code == 200
    assert sam_client.post(f"{PARTIES}/{party.id}/join").status_code == 200

    assert my_limit(sam_client) == 3


def test_ordinary_member_cannot_change_anything(
    sam_client: TestClient, sam: Account, admin: Account, party: Party, database: Database
) -> None:
    """US5.8, including their own limit."""
    database.add_participation(party, sam, "member", 5)
    before = database.party_rows()

    settings: list[dict[str, object]] = [
        {"name": "Mine"},
        {"default_song_limit": 100},
        {"time_window_minutes": 1},
    ]
    for setting in settings:
        assert change(sam_client, party, **setting).status_code == 403
    for account in (sam, admin):
        assert set_limit(sam_client, party, account, 100).status_code == 403
        assert sam_client.delete(limit_url(party, account.id)).status_code == 403
    assert database.party_rows() == before
