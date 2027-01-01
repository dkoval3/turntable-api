"""Searching for songs: saved results, then the pause, then the member's limit, then Spotify."""

from datetime import datetime, timedelta
from uuid import UUID

from app.clients.spotify import SpotifyClient
from app.domain.songs import SongPage
from app.services.search_storage import SearchStorage


class SearchLimitError(Exception):
    """The member has searched too often."""

    def __init__(self, seconds_left: int) -> None:
        super().__init__("Too many searches")
        self.seconds_left = seconds_left


class SearchUnavailableError(Exception):
    """Spotify is needed for this search, and cannot be used now."""

    def __init__(self, seconds_left: int | None) -> None:
        super().__init__("Search is unavailable")
        # Empty if it is not known when searching will work again.
        self.seconds_left = seconds_left


def search_songs(
    storage: SearchStorage,
    spotify: SpotifyClient,
    account_id: UUID,
    text: str,
    page: int,
    now: datetime,
    *,
    limit: int,
    lifetime: timedelta,
) -> SongPage:
    """Return one page of songs for a member. The text must already be clean."""
    raise NotImplementedError
