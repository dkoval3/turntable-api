"""Tells every server when something changes, through Postgres.

See research.md, section 3, in specs/002-party-management.
"""

import asyncio
import logging
from collections.abc import AsyncIterator, Iterator
from contextlib import asynccontextmanager, contextmanager

import psycopg
from psycopg import sql
from sqlalchemy import func, make_url, select
from sqlalchemy.orm import Session

# The Postgres notification channel.
CHANNEL = "turntable_changes"
# The listening connection's name in Postgres.
LISTENER_NAME = "turntable-changes-listener"

_RETRY_SECONDS = 1

_logger = logging.getLogger(__name__)


def announce(session: Session) -> None:
    """Tell every server that something changed, if the caller's transaction commits."""
    session.execute(select(func.pg_notify(CHANNEL, "")))


class Changes:
    """Wakes this server's live connections when any server announces a change.

    One object per server that manages client notifications for live updates.

    It holds an event for each client connected to that server.
    """

    def __init__(self, database_url: str) -> None:
        self._database_url = database_url
        self._watchers: set[asyncio.Event] = set()

    @property
    def watcher_count(self) -> int:
        """How many live connections are watching."""
        return len(self._watchers)

    @asynccontextmanager
    async def listening(self) -> AsyncIterator[None]:
        """Listen for announcements until the block ends."""
        # In the background, so that the server can start while Postgres is unavailable.
        task = asyncio.create_task(self._keep_listening())
        try:
            yield
        finally:
            task.cancel()
            await asyncio.wait([task])

    @contextmanager
    def watch(self) -> Iterator[asyncio.Event]:
        """Give one live connection an event that is set when something may have changed."""
        event = asyncio.Event()
        self._watchers.add(event)
        try:
            yield event
        finally:
            self._watchers.remove(event)

    async def _keep_listening(self) -> None:
        while True:
            try:
                await self._listen()
            except (psycopg.Error, OSError) as error:
                # Only the kind of error, because its message can contain the database's address.
                _logger.warning(
                    "Not listening for changes (%s). Trying again", type(error).__name__
                )
            await asyncio.sleep(_RETRY_SECONDS)

    async def _listen(self) -> None:
        """Listen on one connection until it is lost."""
        # SQLAlchemy's address names its driver, which psycopg does not accept.
        address = make_url(self._database_url).set(drivername="postgresql")
        connection = await psycopg.AsyncConnection.connect(
            address.render_as_string(hide_password=False),
            autocommit=True,
            application_name=LISTENER_NAME,
            connect_timeout=10,
            # Notice a silently dropped network in about 25 seconds instead of hours.
            keepalives_idle=10,
            keepalives_interval=5,
            keepalives_count=3,
        )
        async with connection:
            await connection.execute(sql.SQL("LISTEN {}").format(sql.Identifier(CHANNEL)))
            # Something may have changed while nobody was listening.
            self._wake_everyone()
            async for _ in connection.notifies():
                self._wake_everyone()

    def _wake_everyone(self) -> None:
        for event in self._watchers:
            event.set()
