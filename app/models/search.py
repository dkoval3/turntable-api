"""Song search tables. See data-model.md in specs/003-spotify-connection-search.

Only PostgresSearchStorage uses them, so that another kind of storage can replace them.
"""

from datetime import datetime
from typing import Any
from uuid import UUID

from sqlalchemy import ARRAY, DateTime, ForeignKey
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class SavedSearch(Base):
    """One page of results, reused when anyone searches for the same thing."""

    __tablename__ = "saved_searches"

    # Without surrounding spaces, and in lower case.
    search_text: Mapped[str] = mapped_column(primary_key=True)
    page: Mapped[int] = mapped_column(primary_key=True)
    results: Mapped[dict[str, Any]] = mapped_column(JSONB)
    saved_at: Mapped[datetime]


class RecentSearches(Base):
    """When one member's searches were sent to Spotify in the last 60 seconds."""

    __tablename__ = "recent_searches"

    account_id: Mapped[UUID] = mapped_column(ForeignKey("accounts.id"), primary_key=True)
    searched_at: Mapped[list[datetime]] = mapped_column(ARRAY(DateTime(timezone=True)))


class SpotifyPause(Base):
    """Until when Spotify has told us to stop calling some of its endpoints."""

    __tablename__ = "spotify_pauses"

    # Only "search" for now.
    endpoints: Mapped[str] = mapped_column(primary_key=True)
    paused_until: Mapped[datetime]
