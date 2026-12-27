"""Tells every server when something changes, through Postgres.

See research.md, section 3, in specs/002-party-management.
"""

import asyncio
from contextlib import AbstractAsyncContextManager, AbstractContextManager

from sqlalchemy.orm import Session

# The Postgres notification channel.
CHANNEL = "turntable_changes"
# The listening connection's name in Postgres.
LISTENER_NAME = "turntable-changes-listener"


def announce(session: Session) -> None:
    """Tell every server that something changed, if the caller's transaction commits."""
    raise NotImplementedError


class Changes:
    """Wakes this server's live connections when any server announces a change.

    One object per server that manages client notifications for live updates.

    It holds an event for each client connected to that server.
    """

    def __init__(self, database_url: str) -> None:
        self._database_url = database_url

    @property
    def watcher_count(self) -> int:
        """How many live connections are watching."""
        raise NotImplementedError

    def listening(self) -> AbstractAsyncContextManager[None]:
        """Listen for announcements until the block ends."""
        raise NotImplementedError

    def watch(self) -> AbstractContextManager[asyncio.Event]:
        """Give one live connection an event that is set when something may have changed."""
        raise NotImplementedError
