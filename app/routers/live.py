"""The live updates endpoint. See contracts/live-updates.md in specs/002-party-management."""

from collections.abc import AsyncIterator
from contextlib import aclosing
from datetime import timedelta
from typing import Annotated

from fastapi import APIRouter, Depends, Request
from fastapi.sse import EventSourceResponse, ServerSentEvent

from app.routers.dependencies import AppSettings, Clock, LoggedInAccount, Sessions, get_clock
from app.routers.login_cookie import LOGIN_COOKIE
from app.services.live import live_events

router = APIRouter()


@router.get("/live", response_class=EventSourceResponse)
async def live(
    request: Request,
    account: LoggedInAccount,
    sessions: Sessions,
    settings: AppSettings,
    clock: Annotated[Clock, Depends(get_clock)],
) -> AsyncIterator[ServerSentEvent]:
    """Send the current state, and then each change, as Server-Sent Events."""
    events = live_events(
        sessions,
        request.app.state.changes,
        account.id,
        request.cookies[LOGIN_COOKIE],  # present, because LoggedInAccount requires it
        clock,
        lifetime=timedelta(days=settings.login_lifetime_days),
        check_seconds=settings.live_check_seconds,
    )
    async with aclosing(events):
        async for name, data in events:
            yield ServerSentEvent(event=name, data=data)
