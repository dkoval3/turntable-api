"""Party tables. See data-model.md in specs/002-party-management."""

from datetime import datetime
from uuid import UUID

from sqlalchemy import ForeignKey, Index, Text, UniqueConstraint, func, text
from sqlalchemy.orm import Mapped, mapped_column

from app.domain.parties.standings import StoredStanding
from app.models.base import Base


class Party(Base):
    __tablename__ = "parties"

    id: Mapped[UUID] = mapped_column(primary_key=True, server_default=func.gen_random_uuid())
    name: Mapped[str]
    default_song_limit: Mapped[int]
    time_window_minutes: Mapped[int]
    started_at: Mapped[datetime]
    # Empty while the Party is active.
    ended_at: Mapped[datetime | None]

    __table_args__ = (
        # Only active Parties are in this index, so there can be at most one.
        # CREATE UNIQUE INDEX uq_parties_single_active
        #     ON parties ((ended_at IS NULL))   -- the value indexed
        #     WHERE ended_at IS NULL;           -- the rows included
        Index(
            "uq_parties_single_active",
            text("(ended_at IS NULL)"),
            unique=True,
            postgresql_where=text("ended_at IS NULL"),
        ),
    )


class Participation(Base):
    """One user's standing with one Party. A user without a row has the standing "none"."""

    __tablename__ = "participations"

    id: Mapped[UUID] = mapped_column(primary_key=True, server_default=func.gen_random_uuid())
    party_id: Mapped[UUID] = mapped_column(ForeignKey("parties.id"))
    account_id: Mapped[UUID] = mapped_column(ForeignKey("accounts.id"))
    standing: Mapped[StoredStanding] = mapped_column(Text)
    # Empty means the Party's default applies. 0 is a real limit.
    individual_song_limit: Mapped[int | None]

    __table_args__ = (UniqueConstraint("party_id", "account_id"),)
