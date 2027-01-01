"""How often a member may search: a number of times in any 60 seconds."""

from collections.abc import Sequence
from datetime import datetime


def recent(searches: Sequence[datetime], now: datetime) -> list[datetime]:
    """The searches that still count toward the limit."""
    raise NotImplementedError


def seconds_to_wait(searches: Sequence[datetime], now: datetime, limit: int) -> int | None:
    """How long until the member may search again, or None if they may search now."""
    raise NotImplementedError
