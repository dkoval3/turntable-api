"""Live updates (user story 6)."""

import time
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import select, text

from app.changes import LISTENER_NAME
from app.config import Settings
from app.domain.parties.standings import Standing
from app.models import Account, Login, Party
from app.security import sha256
from tests.conftest import PASSWORD, Clock, Database, logged_in_device, new_device
from tests.routers.conftest import ACTIVE, API, PARTIES, USERS, Connect, LiveUpdates

type Event = tuple[str, object]


def party_event(client: TestClient) -> Event:
    return "party", client.get(ACTIVE).json()


def users_event(client: TestClient) -> Event:
    return "users", client.get(USERS).json()


def rename(client: TestClient, party: Party, name: str) -> None:
    assert client.patch(f"{PARTIES}/{party.id}", json={"name": name}).status_code == 200


# Connecting


def test_the_current_state_is_sent_on_connecting(
    admin_client: TestClient,
    sam_client: TestClient,
    sam: Account,
    party: Party,
    database: Database,
    connect: Connect,
) -> None:
    database.add_participation(party, sam, "invited")

    admin_stream, sam_stream = connect(admin_client), connect(sam_client)

    assert admin_stream.next() == party_event(admin_client)
    assert admin_stream.next() == users_event(admin_client)
    assert sam_stream.next() == (
        "party",
        {"party": {"id": str(party.id), "name": "Friday", "standing": "invited"}},
    )
    # The next event is the rename, so Sam was never sent the users.
    rename(admin_client, party, "Saturday")
    assert sam_stream.next() == party_event(sam_client)


def test_connecting_without_an_active_party(
    admin_client: TestClient, sam_client: TestClient, connect: Connect
) -> None:
    assert connect(sam_client).next() == ("party", {"party": None})
    admin_stream = connect(admin_client)
    assert admin_stream.next() == ("party", {"party": None})
    assert admin_stream.next() == users_event(admin_client)


def test_the_stream_is_server_sent_events(sam_client: TestClient, connect: Connect) -> None:
    stream = connect(sam_client)

    assert stream.response.headers["content-type"].startswith("text/event-stream")
    assert "turntable_login=" in stream.response.headers["set-cookie"]


def test_reconnecting_gives_the_current_state(
    admin_client: TestClient,
    sam_client: TestClient,
    sam: Account,
    party: Party,
    database: Database,
    connect: Connect,
) -> None:
    """US6.6 and SC-007: within 5 seconds, which is the time limit of each wait."""
    database.add_participation(party, sam, "requested")
    stream = connect(sam_client)
    stream.next()
    stream.disconnect()
    url = f"{PARTIES}/{party.id}"
    assert admin_client.post(f"{url}/users/{sam.id}/approve").status_code == 204
    rename(admin_client, party, "Saturday")

    name, content = connect(sam_client).next()

    assert (name, content) == party_event(sam_client)
    assert content["party"]["name"] == "Saturday"
    assert content["party"]["standing"] == "member"


def test_disconnecting_stops_watching(
    app: FastAPI, sam_client: TestClient, connect: Connect
) -> None:
    """Otherwise a server would slowly fill up with connections that have closed."""
    stream = connect(sam_client)
    stream.next()
    assert app.state.changes.watcher_count == 1

    stream.disconnect()

    deadline = time.monotonic() + LiveUpdates.TIME_LIMIT
    while app.state.changes.watcher_count > 0:
        assert time.monotonic() < deadline, "Still watching"
        time.sleep(0.05)


# Who is sent each change


@dataclass
class Room:
    """Five connected people. Pat is the one whose standing changes."""

    database: Database
    party: Party | None
    accounts: dict[str, Account]
    clients: dict[str, TestClient]
    streams: dict[str, LiveUpdates] = field(default_factory=dict)

    def request(self, who: str, method: str, path: str, body: object = None) -> None:
        response = self.clients[who].request(method, f"{API}{path}", json=body)
        assert response.is_success, response.text

    def in_party(self, who: str, method: str, path: str = "", body: object = None) -> None:
        assert self.party is not None
        self.request(who, method, f"/parties/{self.party.id}{path}", body)

    def for_user(self, whom: str, method: str, path: str, body: object = None) -> None:
        self.in_party("dane", method, f"/users/{self.accounts[whom].id}{path}", body)

    def sign_up(self) -> None:
        body = {
            "token": self.database.add_token(),
            "username": "newbie",
            "email": "newbie@example.com",
            "display_name": "Newbie",
            "password": PASSWORD,
        }
        response = new_device(self.app).post(f"{API}/accounts", json=body)
        assert response.status_code == 201

    @property
    def app(self) -> FastAPI:
        app = self.clients["dane"].app
        assert isinstance(app, FastAPI)
        return app


EVERYONE = {"dane", "sam", "mia", "olly", "pat"}
MEMBERS = {"dane", "sam", "mia"}


@dataclass(frozen=True)
class Change:
    """One row of "What causes an event" in contracts/live-updates.md."""

    name: str
    make: Callable[[Room], None]
    # Who is sent a "party" event, and whether the admin is sent a "users" event.
    party_for: set[str]
    users: bool
    pat: Standing = "none"
    party_is_active: bool = True

    def __str__(self) -> str:
        return self.name


CHANGES = [
    Change(
        "a Party starts",
        lambda room: room.request("dane", "POST", "/parties", {"name": "Friday"}),
        EVERYONE,
        True,
        party_is_active=False,
    ),
    Change("the Party ends", lambda room: room.in_party("dane", "POST", "/end"), EVERYONE, True),
    Change(
        "the Party is renamed",
        lambda room: room.in_party("dane", "PATCH", body={"name": "Saturday"}),
        EVERYONE,
        False,
    ),
    Change("someone asks", lambda room: room.in_party("pat", "POST", "/request"), {"pat"}, True),
    Change(
        "someone is rejected",
        lambda room: room.for_user("pat", "POST", "/reject"),
        {"pat"},
        True,
        pat="requested",
    ),
    Change(
        "someone is invited", lambda room: room.for_user("pat", "POST", "/invite"), {"pat"}, True
    ),
    Change(
        "someone joins",
        lambda room: room.in_party("pat", "POST", "/join"),
        MEMBERS | {"pat"},
        True,
        pat="invited",
    ),
    Change(
        "someone is approved",
        lambda room: room.for_user("pat", "POST", "/approve"),
        MEMBERS | {"pat"},
        True,
        pat="requested",
    ),
    Change(
        "someone leaves",
        lambda room: room.in_party("pat", "POST", "/leave"),
        MEMBERS | {"pat"},
        True,
        pat="member",
    ),
    Change(
        "the time window changes",
        lambda room: room.in_party("dane", "PATCH", body={"time_window_minutes": 90}),
        MEMBERS,
        False,
    ),
    Change(
        "the default limit changes",
        lambda room: room.in_party("dane", "PATCH", body={"default_song_limit": 5}),
        {"dane", "sam"},  # Mia has her own limit
        True,
    ),
    Change(
        "a member's limit changes",
        lambda room: room.for_user("mia", "PUT", "/song-limit", {"song_limit": 8}),
        {"mia"},
        True,
    ),
    Change(
        "a member's limit is removed",
        lambda room: room.for_user("mia", "DELETE", "/song-limit"),
        {"mia"},
        True,
    ),
    Change(
        "a member is given a limit equal to the default",
        lambda room: room.for_user("sam", "PUT", "/song-limit", {"song_limit": 10}),
        set(),
        True,
    ),
    Change(
        "someone outside is given a limit",
        lambda room: room.for_user("pat", "PUT", "/song-limit", {"song_limit": 8}),
        set(),
        True,
        pat="invited",
    ),
    Change("someone creates an account", lambda room: room.sign_up(), set(), True),
]


@pytest.mark.parametrize("change", CHANGES, ids=str)
def test_who_is_sent_each_change(
    app: FastAPI, admin: Account, database: Database, connect: Connect, change: Change
) -> None:
    """US6.1 to US6.5 and US6.7, FR-026, FR-032 and FR-033."""
    accounts = {"dane": admin}
    for name in sorted(EVERYONE - {"dane"}):
        accounts[name] = database.add_account(name)
    spare = database.add_account("spare")
    party = database.add_party(admin) if change.party_is_active else None
    if party is not None:
        database.add_participation(party, accounts["sam"], "member")
        database.add_participation(party, accounts["mia"], "member", 3)
        database.add_participation(party, accounts["pat"], change.pat)
    clients = {
        name: logged_in_device(app, database, account) for name, account in accounts.items()
    }
    room = Room(database, party, accounts, clients)
    for name, client in clients.items():
        room.streams[name] = connect(client)
        assert room.streams[name].next() == party_event(client)
    assert room.streams["dane"].next() == users_event(clients["dane"])

    change.make(room)

    for name in sorted(change.party_for):
        assert room.streams[name].next() == party_event(clients[name]), name
    if change.users:
        assert room.streams["dane"].next() == users_event(clients["dane"])

    # A change that everyone may see. If it is not the next event, someone was sent too much.
    party_id = database.active_party_id()
    no_party = party_id is None
    if no_party:
        room.request("dane", "POST", "/parties", {"name": "Last"})
        party_id = database.active_party_id()
    else:
        room.request("dane", "PATCH", f"/parties/{party_id}", {"name": "Last"})
    for name, stream in room.streams.items():
        event_name, content = stream.next()
        assert (event_name, content) == party_event(clients[name]), name
        assert content["party"]["name"] == "Last"
    if no_party:
        assert room.streams["dane"].next() == users_event(clients["dane"])

    # The same for the list of users, which only the admin may see.
    room.request("dane", "POST", f"/parties/{party_id}/users/{spare.id}/invite")
    assert room.streams["dane"].next() == users_event(clients["dane"])


# Logins


def last_used(database: Database, client: TestClient) -> datetime:
    token_hash = sha256(client.cookies["turntable_login"])
    with database.sessions() as session:
        return session.scalars(select(Login.last_used_at).where(Login.token_hash == token_hash)).one()


def test_logging_out_closes_the_stream(
    app: FastAPI,
    admin_client: TestClient,
    sam_client: TestClient,
    sam: Account,
    party: Party,
    database: Database,
    connect: Connect,
) -> None:
    """FR-028. The regular check is every 60 seconds here, so this must be announced."""
    other_client = logged_in_device(app, database, sam)
    stream, other_stream = connect(sam_client), connect(other_client)
    stream.next()
    other_stream.next()

    assert sam_client.post(f"{API}/logout").status_code == 204

    stream.assert_closes()
    # Sam's other device is still logged in.
    rename(admin_client, party, "Saturday")
    assert other_stream.next() == party_event(other_client)


def test_nothing_is_sent_after_a_login_lapses(
    app: FastAPI,
    sam_client: TestClient,
    admin: Account,
    party: Party,
    database: Database,
    clock: Clock,
    connect: Connect,
) -> None:
    stream = connect(sam_client)
    stream.next()
    clock.advance(days=30)

    rename(logged_in_device(app, database, admin), party, "Saturday")

    stream.assert_closes()


@pytest.fixture
def quick_app(make_app: Callable[[Settings], FastAPI], settings: Settings) -> FastAPI:
    """Checks logins every second."""
    return make_app(settings.model_copy(update={"live_check_seconds": 1}))


def test_a_lapsed_login_closes_the_stream(
    quick_app: FastAPI, sam: Account, database: Database, clock: Clock, connect: Connect
) -> None:
    """FR-028. Nothing announces that a login has lapsed, so the regular check must find it."""
    stream = connect(logged_in_device(quick_app, database, sam))
    stream.next()

    clock.advance(days=30)

    stream.assert_closes()


def test_an_open_stream_does_not_keep_the_login_alive(
    quick_app: FastAPI,
    admin: Account,
    sam: Account,
    party: Party,
    database: Database,
    clock: Clock,
    connect: Connect,
) -> None:
    """Opening it counts as using the login, but leaving it open does not."""
    client = logged_in_device(quick_app, database, sam)
    clock.advance(days=20)
    stream = connect(client)
    stream.next()
    opened_at = clock.now
    assert last_used(database, client) == opened_at

    clock.advance(days=20)
    rename(logged_in_device(quick_app, database, admin), party, "Saturday")

    assert stream.next()[0] == "party"  # so the login has been checked since
    assert last_used(database, client) == opened_at
    clock.advance(days=10)
    stream.assert_closes()


# Several servers


def test_a_change_through_one_server_reaches_another(
    make_app: Callable[[Settings], FastAPI],
    settings: Settings,
    admin_client: TestClient,
    sam: Account,
    party: Party,
    database: Database,
    connect: Connect,
) -> None:
    other_server = make_app(settings)
    sam_client = logged_in_device(other_server, database, sam)
    stream = connect(sam_client)
    stream.next()

    rename(admin_client, party, "Saturday")

    assert stream.next() == party_event(sam_client)


def test_changes_arrive_after_the_listening_connection_is_lost(
    admin_client: TestClient,
    sam_client: TestClient,
    party: Party,
    database: Database,
    connect: Connect,
) -> None:
    stream = connect(sam_client)
    stream.next()
    rename(admin_client, party, "Saturday")
    stream.next()  # so the server is listening

    with database.sessions.begin() as session:
        cut = session.scalars(
            text(
                "SELECT pg_terminate_backend(pid) FROM pg_stat_activity"
                " WHERE application_name = :name AND datname = current_database()"
            ),
            {"name": LISTENER_NAME},
        ).all()
    assert len(cut) == 1
    rename(admin_client, party, "Sunday")

    assert stream.next(time_limit=10) == party_event(sam_client)


def test_twenty_connections_are_quick(
    app: FastAPI,
    make_app: Callable[[Settings], FastAPI],
    settings: Settings,
    admin_client: TestClient,
    party: Party,
    database: Database,
    connect: Connect,
) -> None:
    """SC-003: at least 95% arrive within 2 seconds, with the connections on two servers."""
    servers = [app, make_app(settings)]
    streams = []
    for number in range(20):
        account = database.add_account(f"guest-{number}")
        database.add_participation(party, account, "member")
        stream = connect(logged_in_device(servers[number % 2], database, account))
        stream.next()
        streams.append(stream)

    delays = []
    for number in range(10):
        name = f"Name {number}"
        started = time.monotonic()
        rename(admin_client, party, name)
        for stream in streams:
            _, content, arrived = stream.next_with_time(time_limit=10)
            assert content["party"]["name"] == name
            delays.append(arrived - started)

    assert len(delays) == 200
    assert sum(delay <= 2 for delay in delays) >= 190, sorted(delays)[-20:]
