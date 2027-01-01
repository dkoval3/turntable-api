"""What searching has to remember for a short time, shared by every server.

Each method is one complete action, and is safe when several servers call it at once.
"""

from abc import ABC, abstractmethod
from datetime import datetime, timedelta
from uuid import UUID

from app.db import Sessions
from app.domain.songs import SongPage


class SearchStorage(ABC):
    @abstractmethod
    def count_search(self, account_id: UUID, now: datetime, limit: int) -> int | None:
        """Count a search to be sent to Spotify, or return the seconds to wait if at the limit."""

    @abstractmethod
    def find_results(
        self, search_text: str, page: int, now: datetime, lifetime: timedelta
    ) -> SongPage | None:
        """Return the results saved for this search, if they are still usable."""

    @abstractmethod
    def save_results(
        self, search_text: str, page: int, results: SongPage, now: datetime, lifetime: timedelta
    ) -> None:
        """Save results for anyone to reuse, and delete those that are too old."""

    @abstractmethod
    def paused_until(self) -> datetime | None:
        """When searches may be sent to Spotify again, if there has been a pause."""

    @abstractmethod
    def pause_until(self, time: datetime) -> None:
        """Stop sending searches to Spotify. Never shortens a pause."""


class PostgresSearchStorage(SearchStorage):
    """Each method runs its own database transaction."""

    def __init__(self, sessions: Sessions) -> None:
        self._sessions = sessions

    def count_search(self, account_id: UUID, now: datetime, limit: int) -> int | None:
        raise NotImplementedError

    def find_results(
        self, search_text: str, page: int, now: datetime, lifetime: timedelta
    ) -> SongPage | None:
        raise NotImplementedError

    def save_results(
        self, search_text: str, page: int, results: SongPage, now: datetime, lifetime: timedelta
    ) -> None:
        raise NotImplementedError

    def paused_until(self) -> datetime | None:
        raise NotImplementedError

    def pause_until(self, time: datetime) -> None:
        raise NotImplementedError
