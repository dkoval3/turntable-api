"""Decides what to send on one live connection, and when to stop."""

import asyncio
from collections.abc import AsyncGenerator, Callable
from contextlib import suppress
from datetime import datetime, timedelta
from typing import Literal
from uuid import UUID

from app.changes import Changes
from app.db import Sessions
from app.domain.parties.views import PartyResponse, PartyState, UserList, party_view, user_list
from app.services.logins import is_current
from app.services.parties import read_state

type LiveEvent = tuple[Literal["party"], PartyResponse] | tuple[Literal["users"], UserList]


def _events(state: PartyState, account_id: UUID) -> list[LiveEvent]:
    """Everything this user may see."""
    events: list[LiveEvent] = [("party", party_view(state, account_id))]
    if any(user.person.id == account_id and user.person.is_admin for user in state.participants):
        events.append(("users", user_list(state)))
    return events


async def live_events(
    sessions: Sessions,
    changes: Changes,
    account_id: UUID,
    login_token: str,
    clock: Callable[[], datetime],
    *,
    lifetime: timedelta,
    check_seconds: float,
) -> AsyncGenerator[LiveEvent]:
    """The current state, and then each change this user may see, until their login ends."""
    last_sent: dict[str, PartyResponse | UserList] = {}
    with changes.watch() as changed:
        while True:
            # Cleared before reading, so that a change during the read causes another one.
            changed.clear()
            state = await asyncio.to_thread(read_state, sessions)
            # Checked after reading, so that nothing read after the login ended is sent.
            if not await asyncio.to_thread(is_current, sessions, login_token, clock(), lifetime):
                return
            for event in _events(state, account_id):
                name, data = event
                if last_sent.get(name) != data:
                    last_sent[name] = data
                    yield event
            # Nothing announces that a login has lapsed, so look again regularly.
            with suppress(TimeoutError):
                await asyncio.wait_for(changed.wait(), check_seconds)
