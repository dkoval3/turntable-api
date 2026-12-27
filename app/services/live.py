"""Decides what to send on one live connection, and when to stop."""

from collections.abc import AsyncIterator, Callable
from datetime import datetime, timedelta
from typing import Literal
from uuid import UUID

from app.changes import Changes
from app.db import Sessions
from app.domain.parties.views import PartyResponse, UserList

type LiveEvent = tuple[Literal["party"], PartyResponse] | tuple[Literal["users"], UserList]


def live_events(
    sessions: Sessions,
    changes: Changes,
    account_id: UUID,
    login_token: str,
    clock: Callable[[], datetime],
    *,
    lifetime: timedelta,
    check_seconds: float,
) -> AsyncIterator[LiveEvent]:
    """The current state, and then each change this user may see, until their login ends."""
    raise NotImplementedError
