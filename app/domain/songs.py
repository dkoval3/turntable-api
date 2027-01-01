"""Songs found on Spotify, and valid search text."""

from dataclasses import dataclass


@dataclass(frozen=True)
class Artwork:
    """One size of a song's cover image."""

    url: str
    # Spotify does not always give the size.
    width: int | None
    height: int | None


@dataclass(frozen=True)
class Song:
    id: str
    title: str
    artists: list[str]
    album: str
    # Widest first.
    artwork: list[Artwork]
    duration_ms: int
    explicit: bool
    spotify_url: str


@dataclass(frozen=True)
class SongPage:
    songs: list[Song]
    # Empty on the last page.
    next_page: int | None


def clean_search_text(text: str) -> str:
    """Check what a member searched for, and remove the spaces around it."""
    raise NotImplementedError
