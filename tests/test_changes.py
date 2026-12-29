"""Telling every server about a change, through a real Postgres connection.

No event loop runs between tests, so each one starts its own with asyncio.run.
"""

import asyncio
import logging
import time
from collections.abc import Callable

import psycopg
import pytest
from psycopg import sql
from sqlalchemy import text

from app.changes import CHANNEL, LISTENER_NAME, Changes, announce
from app.config import Settings
from tests.conftest import Database

TIME_LIMIT = 10.0


def announce_change(database: Database) -> None:
    with database.sessions.begin() as session:
        announce(session)


async def woken(event: asyncio.Event) -> None:
    async with asyncio.timeout(TIME_LIMIT):
        await event.wait()


async def until_listening(database: Database, *events: asyncio.Event) -> None:
    """Announce until every watcher wakes, then forget those announcements."""
    async with asyncio.timeout(TIME_LIMIT):
        while not all(event.is_set() for event in events):
            announce_change(database)
            await asyncio.sleep(0.1)
    await asyncio.sleep(0.3)  # let the last announcement arrive everywhere
    for event in events:
        event.clear()


def listening_connections(database: Database) -> int:
    with database.sessions() as session:
        count: int = session.execute(
            text(
                "SELECT count(*) FROM pg_stat_activity"
                " WHERE application_name = :name AND datname = current_database()"
            ),
            {"name": LISTENER_NAME},
        ).scalar_one()
    return count


def cut_listening_connections(database: Database) -> int:
    with database.sessions.begin() as session:
        cut = session.scalars(
            text(
                "SELECT pg_terminate_backend(pid) FROM pg_stat_activity"
                " WHERE application_name = :name AND datname = current_database()"
            ),
            {"name": LISTENER_NAME},
        ).all()
    return len(cut)


async def until(condition: Callable[[], bool]) -> None:
    async with asyncio.timeout(TIME_LIMIT):
        while not condition():
            await asyncio.sleep(0.05)


def test_a_change_wakes_every_connection_on_every_server(
    database: Database, settings: Settings
) -> None:
    async def run() -> None:
        first, second = Changes(settings.database_url), Changes(settings.database_url)
        with first.watch() as a, first.watch() as b, second.watch() as c:
            async with first.listening(), second.listening():
                await until_listening(database, a, b, c)

                announce_change(database)

                for event in (a, b, c):
                    await woken(event)

    asyncio.run(run())


def test_an_undone_change_is_not_announced(database: Database, settings: Settings) -> None:
    address = settings.database_url.replace("postgresql+psycopg://", "postgresql://")
    with psycopg.connect(address, autocommit=True) as connection:
        connection.execute(sql.SQL("LISTEN {}").format(sql.Identifier(CHANNEL)))

        with pytest.raises(ZeroDivisionError), database.sessions.begin() as session:
            announce(session)
            raise ZeroDivisionError
        announce_change(database)

        # Notifications arrive in order, so the undone one would be here too.
        assert len(list(connection.notifies(timeout=1))) == 1


def test_listening_resumes_after_losing_the_connection(
    database: Database, settings: Settings
) -> None:
    async def run() -> None:
        changes = Changes(settings.database_url)
        with changes.watch() as a, changes.watch() as b:
            async with changes.listening():
                await until_listening(database, a, b)

                assert cut_listening_connections(database) == 1

                # Everyone is woken, in case something changed while nobody was listening.
                await woken(a)
                await woken(b)
                a.clear()
                b.clear()
                announce_change(database)
                await woken(a)
                await woken(b)

    asyncio.run(run())


def test_listening_stops_when_the_server_does(database: Database, settings: Settings) -> None:
    async def run() -> None:
        changes = Changes(settings.database_url)
        with changes.watch() as event:
            async with changes.listening():
                await until_listening(database, event)
                assert listening_connections(database) == 1
            await until(lambda: listening_connections(database) == 0)

    asyncio.run(run())


def test_starting_does_not_wait_for_postgres(caplog: pytest.LogCaptureFixture) -> None:
    async def run() -> None:
        # Nothing listens on port 1.
        changes = Changes("postgresql+psycopg://nobody:secret@127.0.0.1:1/nothing")
        started = time.monotonic()
        async with asyncio.timeout(TIME_LIMIT):
            async with changes.listening():
                assert time.monotonic() - started < 2
                await asyncio.sleep(0.2)  # long enough for the first attempt to fail

    asyncio.run(run())

    # The failure is logged, without the database's address.
    assert any(
        record.name == "app.changes"
        and record.levelno >= logging.WARNING
        and "OperationalError" in record.getMessage()
        for record in caplog.records
    )
    for part in ("secret", "nobody", "127.0.0.1"):
        assert part not in caplog.text


def test_closed_connections_are_forgotten(settings: Settings) -> None:
    async def run() -> None:
        changes = Changes(settings.database_url)
        assert changes.watcher_count == 0
        with changes.watch(), changes.watch():
            assert changes.watcher_count == 2
        assert changes.watcher_count == 0

        with pytest.raises(ZeroDivisionError), changes.watch():
            raise ZeroDivisionError
        assert changes.watcher_count == 0

    asyncio.run(run())
