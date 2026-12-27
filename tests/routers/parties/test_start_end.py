"""Starting, seeing and ending a Party (user story 1)."""

from collections.abc import Callable

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.config import Settings
from app.domain.parties.standings import Standing
from app.models import Account, Participation, Party
from tests.conftest import Clock, Database, logged_in_device
from tests.routers.conftest import ACTIVE, ENDPOINTS, PARTIES, USERS, Endpoint

NO_PARTY = {"party": None}


def end(client: TestClient, party: Party) -> int:
    return client.post(f"{PARTIES}/{party.id}/end").status_code


# Starting


def test_admin_starts_a_party(
    admin_client: TestClient, admin: Account, database: Database, clock: Clock
) -> None:
    """US1.1 and US1.2."""
    response = admin_client.post(PARTIES, json={"name": "  Friday  "})

    assert response.status_code == 201
    party_id = database.active_party_id()
    assert response.json() == {
        "party": {
            "id": str(party_id),
            "name": "Friday",
            "standing": "member",
            "time_window_minutes": 60,
            "song_limit": 10,
            "members": [{"username": "dane", "display_name": "Dane"}],
            "default_song_limit": 10,
        }
    }
    assert admin_client.get(ACTIVE).json() == response.json()
    with database.sessions() as session:
        party = session.scalars(select(Party)).one()
        participation = session.scalars(select(Participation)).one()
    assert (party.started_at, party.ended_at) == (clock.now, None)
    assert (participation.account_id, participation.standing) == (admin.id, "member")
    assert participation.individual_song_limit is None


@pytest.mark.parametrize(
    ("chosen", "song_limit", "window"),
    [
        ({"default_song_limit": 0}, 0, 60),
        ({"time_window_minutes": 1440}, 10, 1440),
        ({"default_song_limit": 100, "time_window_minutes": 1}, 100, 1),
    ],
)
def test_admin_can_choose_the_limit_and_window(
    admin_client: TestClient, chosen: dict[str, int], song_limit: int, window: int
) -> None:
    """FR-001."""
    response = admin_client.post(PARTIES, json={"name": "Friday"} | chosen)

    assert response.status_code == 201
    party = response.json()["party"]
    assert party["default_song_limit"] == song_limit
    assert party["song_limit"] == song_limit
    assert party["time_window_minutes"] == window


def test_invalid_details_start_nothing(admin_client: TestClient, database: Database) -> None:
    body = {"name": "x" * 51, "default_song_limit": 101, "time_window_minutes": 0}

    response = admin_client.post(PARTIES, json=body)

    assert response.status_code == 422
    assert sorted(problem["field"] for problem in response.json()["detail"]) == [
        "default_song_limit",
        "name",
        "time_window_minutes",
    ]
    assert database.count(Party) == 0
    assert database.count(Participation) == 0


def test_name_is_required(admin_client: TestClient, database: Database) -> None:
    response = admin_client.post(PARTIES, json={"default_song_limit": 5})

    assert response.status_code == 422
    assert response.json() == {
        "detail": [{"field": "name", "message": "Required, and must be text"}]
    }
    assert database.count(Party) == 0


def test_only_one_party_can_be_active(
    admin_client: TestClient, party: Party, database: Database
) -> None:
    """US1.3."""
    before = database.party_rows()

    response = admin_client.post(PARTIES, json={"name": "Saturday"})

    assert response.status_code == 409
    assert "already active" in response.json()["detail"]
    assert database.party_rows() == before


def test_ordinary_user_cannot_start_a_party(sam_client: TestClient, database: Database) -> None:
    """US1.4."""
    assert sam_client.post(PARTIES, json={"name": "Friday"}).status_code == 403
    assert database.count(Party) == 0


# Seeing it


@pytest.mark.parametrize("standing", ["none", "requested", "rejected", "invited", "left"])
def test_people_outside_see_the_name_and_their_standing(
    sam_client: TestClient, sam: Account, party: Party, database: Database, standing: Standing
) -> None:
    """US1.5. Comparing the whole response proves that nothing else is shown."""
    database.add_participation(party, sam, standing)

    response = sam_client.get(ACTIVE)

    assert response.status_code == 200
    assert response.json() == {
        "party": {"id": str(party.id), "name": "Friday", "standing": standing}
    }


def test_no_active_party(sam_client: TestClient, admin: Account, database: Database) -> None:
    database.add_party(admin, ended=True)

    response = sam_client.get(ACTIVE)

    assert response.status_code == 200
    assert response.json() == NO_PARTY


# Ending


def test_ending_a_party_ends_everything_in_it(
    app: FastAPI,
    admin_client: TestClient,
    party: Party,
    database: Database,
    clock: Clock,
) -> None:
    """US1.6 and FR-006: nothing carries over to the next Party."""
    standings: list[Standing] = ["member", "invited", "requested", "rejected", "left"]
    guests = {}
    for standing in standings:
        account = database.add_account(f"{standing}-guest")
        database.add_participation(party, account, standing)
        guests[standing] = logged_in_device(app, database, account)
    clock.advance(hours=3)

    response = admin_client.post(f"{PARTIES}/{party.id}/end")

    assert response.status_code == 204
    assert response.content == b""
    with database.sessions() as session:
        assert session.scalars(select(Party.ended_at)).one() == clock.now
    for client in [admin_client, *guests.values()]:
        assert client.get(ACTIVE).json() == NO_PARTY

    new = admin_client.post(PARTIES, json={"name": "Saturday"})

    assert new.status_code == 201
    new_party = new.json()["party"]
    assert [member["username"] for member in new_party["members"]] == ["dane"]
    for client in guests.values():
        assert client.get(ACTIVE).json() == {
            "party": {"id": new_party["id"], "name": "Saturday", "standing": "none"}
        }


def test_limits_and_settings_do_not_carry_over(
    admin_client: TestClient, admin: Account, database: Database
) -> None:
    """FR-006, for the admin, who is a member of both. Names can be used again (FR-019)."""
    old = database.add_party(admin, default_song_limit=3, time_window_minutes=5, ended=True)
    with database.sessions.begin() as session:
        rows = session.scalars(select(Participation).where(Participation.party_id == old.id))
        rows.one().individual_song_limit = 77

    response = admin_client.post(PARTIES, json={"name": old.name})

    assert response.status_code == 201
    party = response.json()["party"]
    assert (party["song_limit"], party["default_song_limit"]) == (10, 10)
    assert party["time_window_minutes"] == 60


@pytest.mark.parametrize("standing", ["none", "member"])
def test_ordinary_user_cannot_end_a_party(
    sam_client: TestClient, sam: Account, party: Party, database: Database, standing: Standing
) -> None:
    """US1.7."""
    database.add_participation(party, sam, standing)

    assert end(sam_client, party) == 403
    assert database.active_party_id() == party.id


@pytest.mark.parametrize("another_is_active", [False, True])
@pytest.mark.parametrize("endpoint", [e for e in ENDPOINTS if "{party_id}" in e.path], ids=str)
def test_an_ended_party_refuses_every_action(
    admin_client: TestClient,
    sam_client: TestClient,
    admin: Account,
    sam: Account,
    database: Database,
    endpoint: Endpoint,
    another_is_active: bool,
) -> None:
    """The action would succeed in either Party if it were addressed to the active one."""
    ended = database.add_party(admin, "Last week", ended=True)
    database.add_participation(ended, sam, endpoint.standing)
    if another_is_active:
        current = database.add_party(admin, "Tonight")
        database.add_participation(current, sam, endpoint.standing)
    before = database.party_rows()
    client = admin_client if endpoint.admin_only else sam_client

    response = client.request(
        endpoint.method, endpoint.url(ended.id, sam.id), json=endpoint.body
    )

    assert response.status_code == 409
    expected = "This Party is not active" if another_is_active else "There is no active Party"
    assert response.json() == {"detail": expected}
    assert database.party_rows() == before


# Changed settings and restarts


def test_changed_defaults_affect_only_the_next_party(
    make_app: Callable[[Settings], FastAPI],
    settings: Settings,
    admin_client: TestClient,
    admin: Account,
    database: Database,
) -> None:
    """FR-035. A second app on the same database stands in for a restarted server."""
    started = admin_client.post(PARTIES, json={"name": "Friday"})
    assert started.status_code == 201
    changed = settings.model_copy(
        update={"default_song_limit": 4, "default_time_window_minutes": 90}
    )
    client = logged_in_device(make_app(changed), database, admin)

    assert client.get(ACTIVE).json() == started.json()

    party_id = started.json()["party"]["id"]
    assert client.post(f"{PARTIES}/{party_id}/end").status_code == 204
    new = client.post(PARTIES, json={"name": "Saturday"}).json()["party"]
    assert (new["default_song_limit"], new["song_limit"]) == (4, 4)
    assert new["time_window_minutes"] == 90


def test_a_restart_keeps_the_party(
    make_app: Callable[[Settings], FastAPI],
    settings: Settings,
    admin_client: TestClient,
    admin: Account,
    database: Database,
) -> None:
    party = database.add_party(admin, default_song_limit=7, time_window_minutes=45)
    standings: list[Standing] = ["member", "invited", "requested", "rejected", "left"]
    for standing in standings:
        limit = 2 if standing in ("member", "invited", "left") else None
        database.add_participation(party, database.add_account(standing), standing, limit)
    before = admin_client.get(ACTIVE)
    assert before.status_code == 200
    restarted = logged_in_device(make_app(settings), database, admin)

    assert restarted.get(ACTIVE).json() == before.json()
    assert before.json()["party"]["time_window_minutes"] == 45
    users = restarted.get(USERS).json()["users"]
    assert {user["username"]: (user["standing"], user["song_limit"]) for user in users} == {
        "dane": ("member", 7),
        "member": ("member", 2),
        "invited": ("invited", 2),
        "requested": ("requested", 7),
        "rejected": ("rejected", 7),
        "left": ("left", 2),
    }
