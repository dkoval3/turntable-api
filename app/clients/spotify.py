"""The only module that calls Spotify."""

from datetime import datetime

import httpx2

from app.domain.songs import SongPage

TIMEOUT_SECONDS = 5


class SpotifyUnavailableError(Exception):
    """Spotify could not be reached, or did not give a usable answer."""


class SpotifyLimitedError(Exception):
    """Spotify has told us to stop calling it for a while."""

    def __init__(self, retry_after: int | None) -> None:
        super().__init__("Spotify is limiting requests")
        # In seconds. Empty if Spotify did not say.
        self.retry_after = retry_after


class SpotifyClient:
    """Calls Spotify with the app's own credentials."""

    def __init__(
        self,
        client_id: str,
        client_secret: str,
        country: str,
        transport: httpx2.BaseTransport | None = None,
    ) -> None:
        """Tests pass a transport, which answers instead of Spotify."""
        self._client_id = client_id
        self._client_secret = client_secret
        self._country = country
        self._http = httpx2.Client(timeout=TIMEOUT_SECONDS, transport=transport)

    def search(self, text: str, page: int, now: datetime) -> SongPage:
        """One page of the songs that match, in Spotify's order."""
        raise NotImplementedError
