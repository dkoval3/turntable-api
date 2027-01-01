"""Searching for songs (User Story 1).

Logins, invalid IDs, ended Parties and renewing the login are tested for every endpoint in
parties/test_permissions.py and parties/test_start_end.py.
"""

from collections.abc import Callable
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from httpx2 import Response

from app.clients.spotify import SpotifyLimitedError, SpotifyUnavailableError
from app.config import Settings
from app.domain.parties.standings import Standing
from app.domain.songs import SongPage
from app.models import Account, Party
from tests.conftest import Clock, Database, FakeSpotify, a_song, all_at_once, logged_in_device
from tests.routers.conftest import PARTIES


def search(client: TestClient, party: Party, q: str | None = "dreams", **params: Any) -> Response:
    if q is not None:
        params["q"] = q
    return client.get(f"{PARTIES}/{party.id}/song-search", params=params)


def titles(response: Response) -> list[str]:
    assert response.status_code == 200, response.text
    return [song["title"] for song in response.json()["songs"]]


@pytest.fixture(autouse=True)
def sam_is_a_member(database: Database, party: Party, sam: Account) -> None:
    database.add_participation(party, sam, "member")


@pytest.fixture
def alex_client(app: FastAPI, database: Database, party: Party) -> TestClient:
    """Another member."""
    alex = database.add_account("alex")
    database.add_participation(party, alex, "member")
    return logged_in_device(app, database, alex)


@pytest.fixture
def other_server(
    make_app: Callable[[Settings], FastAPI], settings: Settings, database: Database, sam: Account
) -> TestClient:
    """The same member, on another server with the same database."""
    return logged_in_device(make_app(settings), database, sam)


@pytest.fixture
def client_with_limit(
    make_app: Callable[[Settings], FastAPI], settings: Settings, database: Database, sam: Account
) -> Callable[[int], TestClient]:
    def make(limit: int) -> TestClient:
        app = make_app(settings.model_copy(update={"search_limit_per_minute": limit}))
        return logged_in_device(app, database, sam)

    return make


# Results


def test_a_member_searches(sam_client: TestClient, party: Party, spotify: FakeSpotify) -> None:
    """US1.1."""
    spotify.results = SongPage([a_song("Dreams"), a_song("Dreams (Live)")], 2)

    response = search(sam_client, party, "  dreams ")

    def song(title: str) -> dict[str, object]:
        return {
            "id": f"id-of-{title}",
            "title": title,
            "artists": ["Fleetwood Mac", "Stevie Nicks"],
            "album": "Rumours",
            "artwork": [
                {"url": "https://i.scdn.co/image/large", "width": 640, "height": 640},
                {"url": "https://i.scdn.co/image/small", "width": 64, "height": 64},
            ],
            "duration_ms": 257800,
            "explicit": False,
            "spotify_url": f"https://open.spotify.com/track/{title}",
        }

    assert response.status_code == 200
    assert response.json() == {"songs": [song("Dreams"), song("Dreams (Live)")], "next_page": 2}
    assert spotify.searches == [("dreams", 1)]


def test_the_admin_searches(admin_client: TestClient, party: Party) -> None:
    """FR-001."""
    assert titles(search(admin_client, party)) == ["Song 1"]


def test_more_results(sam_client: TestClient, party: Party, spotify: FakeSpotify) -> None:
    """US1.2."""
    first = search(sam_client, party)
    assert titles(first) == ["Song 1"]
    assert first.json()["next_page"] == 2

    response = search(sam_client, party, page=2)

    assert titles(response) == ["Song 2"]
    assert response.json()["next_page"] == 3
    assert spotify.searches == [("dreams", 1), ("dreams", 2)]


def test_no_matches(sam_client: TestClient, party: Party, spotify: FakeSpotify) -> None:
    """US1.3."""
    spotify.results = SongPage([], None)

    response = search(sam_client, party)

    assert response.status_code == 200
    assert response.json() == {"songs": [], "next_page": None}


# Who may search (US1.4 and FR-001)


@pytest.mark.parametrize("standing", ["none", "requested", "rejected", "invited", "left"])
def test_only_members_may_search(
    app: FastAPI, database: Database, party: Party, spotify: FakeSpotify, standing: Standing
) -> None:
    alex = database.add_account("alex")
    database.add_participation(party, alex, standing)

    response = search(logged_in_device(app, database, alex), party)

    assert response.status_code == 403
    assert isinstance(response.json()["detail"], str)
    assert spotify.searches == []


def test_membership_of_an_earlier_party_is_not_enough(
    sam_client: TestClient, admin: Account, party: Party, database: Database, spotify: FakeSpotify
) -> None:
    database.end_party(party)

    assert search(sam_client, database.add_party(admin, "Tonight")).status_code == 403
    assert spotify.searches == []


# Invalid requests (FR-005)


@pytest.mark.parametrize(
    ("q", "message"),
    [
        (None, "Required"),
        ("", "Must be 1 to 250 characters"),
        ("   ", "Must be 1 to 250 characters"),
        ("a" * 251, "Must be 1 to 250 characters"),
        ("a\x00b", "Contains characters that are not allowed"),
    ],
)
def test_invalid_text(
    sam_client: TestClient, party: Party, spotify: FakeSpotify, q: str | None, message: str
) -> None:
    response = search(sam_client, party, q)

    assert response.status_code == 422
    assert response.json() == {"detail": [{"field": "q", "message": message}]}
    assert spotify.searches == []


@pytest.mark.parametrize("page", ["0", "101", "-1", "two", ""])
def test_invalid_pages(
    sam_client: TestClient, party: Party, spotify: FakeSpotify, page: str
) -> None:
    response = search(sam_client, party, page=page)

    assert response.status_code == 422
    assert response.json() == {"detail": [{"field": "page", "message": "Invalid value"}]}
    assert spotify.searches == []


def test_the_longest_text_and_last_page(
    sam_client: TestClient, party: Party, spotify: FakeSpotify
) -> None:
    assert search(sam_client, party, f" {'a' * 250} ", page=100).status_code == 200
    assert spotify.searches == [("a" * 250, 100)]


# The order of checks


def test_checks_happen_in_order(
    client_with_limit: Callable[[int], TestClient],
    app: FastAPI,
    party: Party,
    database: Database,
    spotify: FakeSpotify,
) -> None:
    """422, then 409, then 403, then 429."""
    stranger = logged_in_device(app, database, database.add_account("alex"))
    member = client_with_limit(1)
    assert search(member, party).status_code == 200
    assert search(member, party, "another song").status_code == 429
    assert search(member, party, "").status_code == 422
    assert search(stranger, party, "").status_code == 422
    assert search(stranger, party).status_code == 403

    member.post(f"{PARTIES}/{party.id}/leave")
    assert search(member, party).status_code == 403

    database.end_party(party)
    assert search(stranger, party, "").status_code == 422
    assert search(stranger, party).status_code == 409
    assert len(spotify.searches) == 1


# Reusing results (US1.5 and FR-007)


@pytest.mark.parametrize("q", ["dreams", "DREAMS", "  Dreams  "])
def test_results_are_reused_by_anyone(
    sam_client: TestClient,
    alex_client: TestClient,
    other_server: TestClient,
    party: Party,
    spotify: FakeSpotify,
    q: str,
) -> None:
    first = search(sam_client, party)
    assert titles(first) == ["Song 1"]

    for client in (sam_client, alex_client, other_server):
        assert search(client, party, q).json() == first.json()
    assert len(spotify.searches) == 1


def test_empty_results_are_reused(
    sam_client: TestClient, party: Party, spotify: FakeSpotify
) -> None:
    spotify.results = SongPage([], None)

    assert [titles(search(sam_client, party)) for _ in range(2)] == [[], []]
    assert len(spotify.searches) == 1


def test_other_searches_are_not_reused(
    sam_client: TestClient, party: Party, spotify: FakeSpotify
) -> None:
    assert titles(search(sam_client, party, "dreams")) == ["Song 1"]
    assert titles(search(sam_client, party, "dreams", page=2)) == ["Song 2"]
    assert titles(search(sam_client, party, "dream")) == ["Song 3"]
    # Spaces inside the text are part of it.
    assert titles(search(sam_client, party, "dre ams")) == ["Song 4"]


def test_results_are_reused_for_10_minutes(
    sam_client: TestClient, party: Party, clock: Clock
) -> None:
    assert titles(search(sam_client, party)) == ["Song 1"]
    clock.advance(minutes=9, seconds=59)
    assert titles(search(sam_client, party)) == ["Song 1"]

    # Reusing them did not make them last longer.
    clock.advance(seconds=1)
    assert titles(search(sam_client, party)) == ["Song 2"]

    # The new results replaced them, and last as long.
    clock.advance(minutes=9, seconds=59)
    assert titles(search(sam_client, party)) == ["Song 2"]


def test_how_long_results_are_reused_is_a_setting(
    make_app: Callable[[Settings], FastAPI],
    settings: Settings,
    database: Database,
    sam: Account,
    party: Party,
    clock: Clock,
) -> None:
    app = make_app(settings.model_copy(update={"search_reuse_minutes": 1}))
    client = logged_in_device(app, database, sam)

    assert titles(search(client, party)) == ["Song 1"]
    clock.advance(seconds=59)
    assert titles(search(client, party)) == ["Song 1"]
    clock.advance(seconds=1)
    assert titles(search(client, party)) == ["Song 2"]


def test_20_members_cause_one_request(
    app: FastAPI, database: Database, party: Party, spotify: FakeSpotify, clock: Clock
) -> None:
    """SC-002."""
    for number in range(20):
        account = database.add_account(f"user-{number}")
        database.add_participation(party, account, "member")
        assert titles(search(logged_in_device(app, database, account), party)) == ["Song 1"]
        clock.advance(seconds=30)
    assert len(spotify.searches) == 1


# The limit (US1.6 and FR-008)


def test_30_searches_in_any_60_seconds(
    sam_client: TestClient,
    alex_client: TestClient,
    other_server: TestClient,
    party: Party,
    spotify: FakeSpotify,
    clock: Clock,
) -> None:
    assert search(sam_client, party, "song 0").status_code == 200
    clock.advance(seconds=20)
    for number in range(1, 30):
        # Alternating servers, which share the limit.
        client = sam_client if number % 2 else other_server
        assert search(client, party, f"song {number}").status_code == 200

    # Refused searches do not count, so trying again does not make the wait longer.
    for client in (sam_client, other_server):
        response = search(client, party, "one more")
        assert response.status_code == 429
        assert response.headers["retry-after"] == "40"
        assert isinstance(response.json()["detail"], str)
    assert len(spotify.searches) == 30
    # Alex is allowed since the search is a per-user limit
    assert search(alex_client, party, "one more").status_code == 200

    # Only the first search stops counting; checks that the limit is rolling.
    clock.advance(seconds=40)
    assert search(sam_client, party, "two more").status_code == 200
    response = search(sam_client, party, "three more")
    assert response.status_code == 429
    assert response.headers["retry-after"] == "20"


def test_only_searches_sent_to_spotify_count(
    client_with_limit: Callable[[int], TestClient], party: Party, spotify: FakeSpotify
) -> None:
    client = client_with_limit(3)

    assert search(client, party).status_code == 200
    for _ in range(3):
        assert search(client, party).status_code == 200  # saved
    assert search(client, party, page=2).status_code == 200
    spotify.error = SpotifyUnavailableError()
    assert search(client, party, "another song").status_code == 503  # sent, but failed
    spotify.error = None

    assert search(client, party, "one more").status_code == 429
    assert len(spotify.searches) == 3
    # Saved results still work over the limit.
    assert titles(search(client, party)) == ["Song 1"]


def test_searches_during_a_pause_do_not_count(
    client_with_limit: Callable[[int], TestClient],
    party: Party,
    spotify: FakeSpotify,
    clock: Clock,
) -> None:
    client = client_with_limit(2)
    spotify.error = SpotifyLimitedError(30)
    assert search(client, party).status_code == 503  # sent, and starts the pause
    spotify.error = None
    for _ in range(3):
        assert search(client, party).status_code == 503

    clock.advance(seconds=30)
    assert search(client, party).status_code == 200
    assert search(client, party, "another song").status_code == 429
    assert len(spotify.searches) == 2


def test_refused_searches_do_not_count(
    client_with_limit: Callable[[int], TestClient],
    admin: Account,
    sam: Account,
    party: Party,
    database: Database,
) -> None:
    client = client_with_limit(1)
    assert search(client, party, "").status_code == 422
    assert search(client, party, page=0).status_code == 422
    database.end_party(party)
    assert search(client, party).status_code == 409
    tonight = database.add_party(admin, "Tonight")
    assert search(client, tonight).status_code == 403

    database.add_participation(tonight, sam, "member")
    assert search(client, tonight).status_code == 200
    assert search(client, tonight, "another song").status_code == 429


def test_simultaneous_searches_cannot_exceed_the_limit(
    app: FastAPI,
    other_server: TestClient,
    database: Database,
    sam: Account,
    party: Party,
    spotify: FakeSpotify,
) -> None:
    clients = [logged_in_device(app, database, sam) for _ in range(30)] + [other_server]

    def request(number: int, client: TestClient) -> Callable[[], int]:
        return lambda: search(client, party, f"song {number}").status_code

    statuses = all_at_once([request(*client) for client in enumerate(clients)])

    assert sorted(statuses) == [200] * 30 + [429]
    assert len(spotify.searches) == 30


# When Spotify limits requests (FR-009)


@pytest.mark.parametrize(("retry_after", "pause"), [(120, 120), (86400, 86400), (None, 30)])
def test_no_server_searches_during_a_pause(
    sam_client: TestClient,
    other_server: TestClient,
    party: Party,
    spotify: FakeSpotify,
    clock: Clock,
    retry_after: int | None,
    pause: int,
) -> None:
    spotify.error = SpotifyLimitedError(retry_after)
    response = search(sam_client, party)
    assert response.status_code == 503
    assert response.headers["retry-after"] == str(pause)
    assert isinstance(response.json()["detail"], str)

    spotify.error = None
    clock.advance(seconds=pause - 1)
    for client in (sam_client, other_server):
        response = search(client, party, "another song")
        assert response.status_code == 503
        assert response.headers["retry-after"] == "1"
    assert len(spotify.searches) == 1

    clock.advance(seconds=1)
    assert search(other_server, party).status_code == 200
    assert search(sam_client, party, "another song").status_code == 200


def test_saved_results_work_during_a_pause(
    sam_client: TestClient, party: Party, spotify: FakeSpotify
) -> None:
    assert titles(search(sam_client, party)) == ["Song 1"]
    spotify.error = SpotifyLimitedError(120)
    assert search(sam_client, party, "another song").status_code == 503

    assert titles(search(sam_client, party)) == ["Song 1"]


# When Spotify is down


def test_spotify_is_down(sam_client: TestClient, party: Party, spotify: FakeSpotify) -> None:
    """There is no pause, and the failure is not saved."""
    spotify.error = SpotifyUnavailableError()
    response = search(sam_client, party)
    assert response.status_code == 503
    assert "retry-after" not in response.headers
    assert isinstance(response.json()["detail"], str)

    spotify.error = None
    assert titles(search(sam_client, party)) == ["Song 2"]


def test_saved_results_work_while_spotify_is_down(
    sam_client: TestClient, party: Party, spotify: FakeSpotify
) -> None:
    assert titles(search(sam_client, party)) == ["Song 1"]
    spotify.error = SpotifyUnavailableError()

    assert titles(search(sam_client, party)) == ["Song 1"]
