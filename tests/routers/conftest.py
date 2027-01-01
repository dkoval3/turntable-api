"""Tools for testing the Party endpoints and live updates."""

import json
import time
from collections.abc import Callable, Iterator
from contextlib import ExitStack
from dataclasses import dataclass
from queue import Empty, Queue
from threading import Thread
from typing import Any
from uuid import UUID

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.config import Settings
from app.domain.parties.standings import Standing
from app.models import Account, Party
from tests.conftest import Database, logged_in_device, new_device

API = "/api/v1"
ACTIVE = f"{API}/parties/active"
PARTIES = f"{API}/parties"
USERS = f"{API}/users"
LIVE = f"{API}/live"

# People


@pytest.fixture
def admin(database: Database) -> Account:
    return database.add_account("dane", is_admin=True)


@pytest.fixture
def admin_client(app: FastAPI, database: Database, admin: Account) -> TestClient:
    return logged_in_device(app, database, admin)


@pytest.fixture
def sam(database: Database) -> Account:
    """An ordinary user."""
    return database.add_account("sam")


@pytest.fixture
def sam_client(app: FastAPI, database: Database, sam: Account) -> TestClient:
    return logged_in_device(app, database, sam)


@pytest.fixture
def party(database: Database, admin: Account) -> Party:
    """An active Party with only the admin in it."""
    return database.add_party(admin)


# Endpoints


@dataclass(frozen=True)
class Endpoint:
    """One endpoint, with what a request needs to succeed."""

    method: str
    path: str
    success: int
    admin_only: bool = False
    body: dict[str, object] | None = None
    # The standing that {account_id}, or the user making the request, must have.
    standing: Standing = "none"
    party_is_active: bool = True

    def __str__(self) -> str:
        return f"{self.method} {self.path}"

    def url(self, party_id: UUID | str, account_id: UUID | str) -> str:
        return API + self.path.format(party_id=party_id, account_id=account_id)


_USER = "/parties/{party_id}/users/{account_id}"

STREAM = Endpoint("GET", "/live", 200)
ENDPOINTS = [
    Endpoint("GET", "/parties/active", 200),
    Endpoint("POST", "/parties/{party_id}/request", 200),
    Endpoint("POST", "/parties/{party_id}/join", 200, standing="invited"),
    Endpoint("POST", "/parties/{party_id}/leave", 200, standing="member"),
    Endpoint("GET", "/parties/{party_id}/song-search?q=dreams", 200, standing="member"),
    Endpoint(
        "POST", "/parties", 201, admin_only=True, body={"name": "New"}, party_is_active=False
    ),
    Endpoint("PATCH", "/parties/{party_id}", 200, admin_only=True, body={"name": "New"}),
    Endpoint("POST", "/parties/{party_id}/end", 204, admin_only=True),
    Endpoint("GET", "/users", 200, admin_only=True),
    Endpoint("POST", f"{_USER}/invite", 204, admin_only=True),
    Endpoint("POST", f"{_USER}/approve", 204, admin_only=True, standing="requested"),
    Endpoint("POST", f"{_USER}/reject", 204, admin_only=True, standing="requested"),
    Endpoint(
        "PUT", f"{_USER}/song-limit", 204, admin_only=True, body={"song_limit": 3},
        standing="member",
    ),
    Endpoint("DELETE", f"{_USER}/song-limit", 204, admin_only=True, standing="member"),
]


# Live updates


class LiveUpdates:
    """A client's live updates connection, for reading the events the server sends.

    Every wait has a time limit, so a missing event fails and never hangs.
    """

    TIME_LIMIT = 5.0

    def __init__(self, client: TestClient) -> None:
        self.response = client.send(client.build_request("GET", LIVE), stream=True)
        if self.response.status_code != 200:
            status = self.response.status_code
            self.response.close()
            raise AssertionError(f"The stream did not start: {status}")
        # Even name, with it's data, and their arrival times; None once the stream closes, or its error.
        self._received: Queue[tuple[str, Any, float] | Exception | None] = Queue()
        self._thread = Thread(target=self._read, daemon=True)
        self._thread.start()

    def _read(self) -> None:
        name = ""
        try:
            for line in self.response.iter_lines():
                if line.startswith("event:"):
                    name = line.removeprefix("event:").strip()
                elif line.startswith("data:"):
                    data = json.loads(line.removeprefix("data:"))
                    self._received.put((name, data, time.monotonic()))
        except Exception as error:
            # A crash must not look like a stream that closed properly. Disconnecting also ends
            # up here, but nothing is read after that.
            self._received.put(error)
        else:
            self._received.put(None)

    def _receive(self, time_limit: float, otherwise: str) -> tuple[str, Any, float] | None:
        try:
            received = self._received.get(timeout=time_limit)
        except Empty:
            raise AssertionError(f"{otherwise} after {time_limit} seconds") from None
        if isinstance(received, Exception):
            raise AssertionError("The stream failed") from received
        return received

    def next_with_time(self, time_limit: float = TIME_LIMIT) -> tuple[str, Any, float]:
        received = self._receive(time_limit, "No event")
        assert received is not None, "The stream closed instead of sending an event"
        return received

    def next(self, time_limit: float = TIME_LIMIT) -> tuple[str, Any]:
        """The next event's name and content."""
        name, data, _ = self.next_with_time(time_limit)
        return name, data

    def assert_closes(self, time_limit: float = TIME_LIMIT) -> None:
        """The server closes the stream, and sends nothing more first."""
        received = self._receive(time_limit, "Still open")
        assert received is None, f"Sent {received} instead of closing"

    def disconnect(self) -> None:
        self.response.close()
        self._thread.join(self.TIME_LIMIT)
        assert not self._thread.is_alive()


type Connect = Callable[[TestClient], LiveUpdates]


@pytest.fixture
def connect(make_app: Callable[[Settings], FastAPI]) -> Iterator[Connect]:
    """Opens live updates on a device, starting its app first if needed.

    Only a started app listens for changes. Every stream on an app must use the event loop it was
    started in, or changes could not wake it, so devices share the first one's portal. Depends on
    make_app so that streams close before it closes the database connections.
    """
    started: dict[int, TestClient] = {}

    # Closes everything in reverse order, even if closing one of them fails.
    with ExitStack() as cleanup:

        def connect(client: TestClient) -> LiveUpdates:
            app = client.app
            if id(app) not in started:
                assert isinstance(app, FastAPI)
                started[id(app)] = cleanup.enter_context(new_device(app))
            client.portal = started[id(app)].portal
            stream = LiveUpdates(client)
            cleanup.callback(stream.disconnect)
            return stream

        yield connect
