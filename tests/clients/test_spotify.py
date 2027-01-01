"""The real Spotify client, with made-up answers instead of Spotify's."""

import base64
import json
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from typing import Any
from urllib.parse import parse_qs

import httpx2
import pytest

from app.clients.spotify import SpotifyClient, SpotifyLimitedError, SpotifyUnavailableError
from app.domain.songs import Artwork, Song, SongPage
from tests.conftest import all_at_once

NOW = datetime(2026, 1, 1, 20, 0, tzinfo=UTC)

type Answer = httpx2.Response | Exception


def track(**changes: object) -> dict[str, Any]:
    """A song as Spotify describes it, with some of what the app does not use."""
    return {
        "id": "0ofHAoxe9vBkTCp2UQIavz",
        "name": "Dreams - 2004 Remaster",
        "type": "track",
        "uri": "spotify:track:0ofHAoxe9vBkTCp2UQIavz",
        "artists": [{"id": "1", "name": "Fleetwood Mac"}, {"id": "2", "name": "Stevie Nicks"}],
        "album": {
            "name": "Rumours (Super Deluxe)",
            "images": [
                {"url": "https://i.scdn.co/image/large", "width": 640, "height": 640},
                {"url": "https://i.scdn.co/image/small", "width": 64, "height": 64},
            ],
        },
        "duration_ms": 257800,
        "explicit": False,
        "is_playable": True,
        "external_urls": {"spotify": "https://open.spotify.com/track/0ofHAoxe9vBkTCp2UQIavz"},
    } | changes


def found(*tracks: dict[str, Any], more: bool = False, total: int | None = 1) -> httpx2.Response:
    """A page of results. A total of None leaves it out."""
    following = "https://api.spotify.com/v1/search?query=dreams" if more else None
    results: dict[str, Any] = {"items": list(tracks), "next": following}
    if total is not None:
        results["total"] = total
    return httpx2.Response(200, json={"tracks": results})


def limited(retry_after: str | None = None, **body: object) -> httpx2.Response:
    headers = {} if retry_after is None else {"Retry-After": retry_after}
    return httpx2.Response(429, headers=headers, json=body)


class Spotify:
    """Stands in for Spotify's servers. Answers are used in order, and the last one repeats."""

    def __init__(self) -> None:
        self.token_answers: list[Answer] = []
        self.search_answers: list[Answer] = [found(track())]
        self.token_requests: list[httpx2.Request] = []
        self.search_requests: list[httpx2.Request] = []
        self.client = SpotifyClient("the-id", "the-secret", "GB", httpx2.MockTransport(self._answer))

    def _answer(self, request: httpx2.Request) -> httpx2.Response:
        url = str(request.url.copy_with(query=None))
        if (request.method, url) == ("POST", "https://accounts.spotify.com/api/token"):
            self.token_requests.append(request)
            answers = self.token_answers
            if not answers:
                return httpx2.Response(
                    200,
                    json={
                        "access_token": f"token-{len(self.token_requests)}",
                        "token_type": "Bearer",
                        "expires_in": 3600,
                    },
                )
        else:
            assert (request.method, url) == ("GET", "https://api.spotify.com/v1/search")
            self.search_requests.append(request)
            answers = self.search_answers
        answer = answers.pop(0) if len(answers) > 1 else answers[0]
        if isinstance(answer, Exception):
            raise answer
        return answer

    def tokens_used(self) -> list[str]:
        return [request.headers["authorization"] for request in self.search_requests]


@pytest.fixture
def spotify() -> Spotify:
    return Spotify()


# What is sent


def test_a_search(spotify: Spotify) -> None:
    """FR-002 and FR-006."""
    spotify.client.search("AC/DC & más +1 #?", 1, NOW)

    [token_request] = spotify.token_requests
    assert parse_qs(token_request.content.decode()) == {"grant_type": ["client_credentials"]}
    credentials = base64.b64encode(b"the-id:the-secret").decode()
    assert token_request.headers["authorization"] == f"Basic {credentials}"

    [search] = spotify.search_requests
    assert dict(search.url.params) == {
        "q": "AC/DC & más +1 #?",
        "type": "track",
        "market": "GB",
        "limit": "10",
        "offset": "0",
    }
    assert search.headers["authorization"] == "Bearer token-1"

    for request in (token_request, search):
        assert set(request.extensions["timeout"].values()) == {5}


@pytest.mark.parametrize(("page", "offset"), [(1, "0"), (2, "10"), (100, "990")])
def test_pages(spotify: Spotify, page: int, offset: str) -> None:
    """FR-004."""
    spotify.client.search("dreams", page, NOW)

    assert spotify.search_requests[0].url.params["offset"] == offset


# The app's own token


def test_the_token_is_reused_until_shortly_before_it_expires(spotify: Spotify) -> None:
    for seconds in (0, 1, 3000):
        spotify.client.search("dreams", 1, NOW + timedelta(seconds=seconds))
    assert len(spotify.token_requests) == 1

    # Token should be refreshed shortly before expiry time,
    # # so a request 1 second before expiry should use a new token (tasks.md:77)
    spotify.client.search("dreams", 1, NOW + timedelta(seconds=3599))
    assert spotify.tokens_used() == ["Bearer token-1"] * 3 + ["Bearer token-2"]


def test_simultaneous_searches_share_a_token(spotify: Spotify) -> None:
    pages = all_at_once([lambda: spotify.client.search("dreams", 1, NOW)] * 10)

    assert len(pages) == 10
    assert len(spotify.token_requests) == 1


def test_a_refused_token_is_replaced(spotify: Spotify) -> None:
    spotify.search_answers = [httpx2.Response(401, json={}), found(track())]

    assert len(spotify.client.search("dreams", 1, NOW).songs) == 1
    assert spotify.tokens_used() == ["Bearer token-1", "Bearer token-2"]


def test_a_token_is_replaced_only_once_per_search(spotify: Spotify) -> None:
    spotify.search_answers = [httpx2.Response(401, json={})]

    with pytest.raises(SpotifyUnavailableError):
        spotify.client.search("dreams", 1, NOW)
    # Check for only one retry
    assert spotify.tokens_used() == ["Bearer token-1", "Bearer token-2"]


# What comes back


def test_every_detail_of_a_song(spotify: Spotify) -> None:
    """FR-003."""
    assert spotify.client.search("dreams", 1, NOW) == SongPage(
        songs=[
            Song(
                id="0ofHAoxe9vBkTCp2UQIavz",
                title="Dreams - 2004 Remaster",
                artists=["Fleetwood Mac", "Stevie Nicks"],
                album="Rumours (Super Deluxe)",
                artwork=[
                    Artwork("https://i.scdn.co/image/large", 640, 640),
                    Artwork("https://i.scdn.co/image/small", 64, 64),
                ],
                duration_ms=257800,
                explicit=False,
                spotify_url="https://open.spotify.com/track/0ofHAoxe9vBkTCp2UQIavz",
            )
        ],
        next_page=None,
    )


def test_songs_stay_in_order_without_unplayable_ones(spotify: Spotify) -> None:
    """FR-004 and FR-006."""
    unknown = track(id="3", explicit=True)
    del unknown["is_playable"]
    spotify.search_answers = [
        found(track(id="1"), track(id="2", is_playable=False), unknown, track(id="0"))
    ]

    songs = spotify.client.search("dreams", 1, NOW).songs

    assert [(song.id, song.explicit) for song in songs] == [
        ("1", False), ("3", True), ("0", False),
    ]


def test_artwork_is_widest_first_and_may_have_no_size(spotify: Spotify) -> None:
    images = [
        {"url": "unknown", "width": None, "height": None},
        {"url": "small", "width": 64, "height": 64},
        {"url": "large", "width": 640, "height": 640},
        {"url": "medium", "width": 300, "height": 300},
    ]
    spotify.search_answers = [found(track(album={"name": "Rumours", "images": images}))]

    [song] = spotify.client.search("dreams", 1, NOW).songs

    assert song.artwork == [
        Artwork("large", 640, 640),
        Artwork("medium", 300, 300),
        Artwork("small", 64, 64),
        Artwork("unknown", None, None),
    ]


def test_missing_artwork(spotify: Spotify) -> None:
    spotify.search_answers = [found(track(album={"name": "Rumours", "images": []}))]

    [song] = spotify.client.search("dreams", 1, NOW).songs

    assert song.artwork == []


def test_no_songs(spotify: Spotify) -> None:
    spotify.search_answers = [found(total=0)]

    assert spotify.client.search("dreams", 1, NOW) == SongPage([], None)


@pytest.mark.parametrize("total", [None, 0, 5000])
@pytest.mark.parametrize(
    ("page", "more", "next_page"),
    [
        (1, True, 2),
        (1, False, None),
        (99, True, 100),
        # Spotify refuses anything past 1,000 results.
        (100, True, None),
    ],
)
def test_the_next_page(
    spotify: Spotify, page: int, more: bool, next_page: int | None, total: int | None
) -> None:
    """Only Spotify's "next" matters. Its "total" is unreliable (research.md, section 4)."""
    spotify.search_answers = [found(track(), more=more, total=total)]

    assert spotify.client.search("dreams", page, NOW).next_page == next_page


# When Spotify limits requests (FR-009)

LIMITS = [
    (limited("17"), 17),
    (limited("86400", error={"status": 429, "reason": "QUOTA_EXCEEDED"}), 86400),
    (limited(), None),
    (limited("soon"), None),
    (limited("-5"), None),
    (httpx2.Response(429, text="Too many requests"), None),
]


@pytest.mark.parametrize("asking_for", ["token", "search"])
@pytest.mark.parametrize(("answer", "retry_after"), LIMITS)
def test_too_many_requests(
    spotify: Spotify, asking_for: str, answer: httpx2.Response, retry_after: int | None
) -> None:
    setattr(spotify, f"{asking_for}_answers", [answer])

    with pytest.raises(SpotifyLimitedError) as error:
        spotify.client.search("dreams", 1, NOW)

    assert error.value.retry_after == retry_after
    assert len(spotify.token_requests) == 1
    assert len(spotify.search_requests) == (1 if asking_for == "search" else 0)


# When Spotify gives no usable answer


def without(field: str) -> dict[str, Any]:
    return {key: value for key, value in track().items() if key != field}


FAILURES: list[Callable[[], Answer]] = [
    lambda: httpx2.Response(500, json={}),
    lambda: httpx2.Response(503, headers={"Retry-After": "5"}),
    lambda: httpx2.Response(400, json={"error": "invalid_client"}),
    lambda: httpx2.Response(403, json={}),
    lambda: httpx2.Response(302, headers={"Location": "https://example.com"}),
    lambda: httpx2.ReadTimeout("Too slow"),
    lambda: httpx2.ConnectError("No connection"),
    lambda: httpx2.Response(200, text="<html>Not JSON</html>"),
    lambda: httpx2.Response(200, content=b"\xff\xfe"),
    lambda: httpx2.Response(200, json=[]),
    lambda: httpx2.Response(200, json={}),
]


@pytest.mark.parametrize("asking_for", ["token", "search"])
@pytest.mark.parametrize("failure", FAILURES)
def test_failures_are_not_tried_again(
    spotify: Spotify, asking_for: str, failure: Callable[[], Answer]
) -> None:
    setattr(spotify, f"{asking_for}_answers", [failure()])

    with pytest.raises(SpotifyUnavailableError):
        spotify.client.search("dreams", 1, NOW)

    assert len(spotify.token_requests) == 1
    assert len(spotify.search_requests) == (1 if asking_for == "search" else 0)


@pytest.mark.parametrize(
    "answer",
    [
        *[
            found(without(field))
            for field in ("id", "name", "artists", "album", "duration_ms", "explicit")
        ],
        found(track(external_urls={})),
        httpx2.Response(200, json={"tracks": {"items": [track()]}}),
        httpx2.Response(200, content=json.dumps({"tracks": None}).encode()),
    ],
)
def test_missing_details(spotify: Spotify, answer: httpx2.Response) -> None:
    spotify.search_answers = [answer]

    with pytest.raises(SpotifyUnavailableError):
        spotify.client.search("dreams", 1, NOW)


def test_searching_works_again_after_a_failure(spotify: Spotify) -> None:
    spotify.token_answers = [
        httpx2.ConnectError("No connection"),
        httpx2.Response(200, json={"access_token": "later", "expires_in": 3600}),
    ]
    with pytest.raises(SpotifyUnavailableError):
        spotify.client.search("dreams", 1, NOW)

    assert len(spotify.client.search("dreams", 1, NOW).songs) == 1
    assert spotify.tokens_used() == ["Bearer later"]
