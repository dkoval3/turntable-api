"""What searching remembers, where no endpoint can show it."""

from datetime import timedelta

from sqlalchemy import select

from app.domain.songs import SongPage
from app.models import SavedSearch
from app.services.search_storage import PostgresSearchStorage
from tests.conftest import Database, a_song

LIFETIME = timedelta(minutes=10)


def test_saving_deletes_results_that_are_too_old(database: Database) -> None:
    """The only test that reads a search table, so another kind of storage needs its own."""
    storage = PostgresSearchStorage(database.sessions)
    page = SongPage([a_song()], 2)

    storage.save_results("first", 1, page, database.clock.now, LIFETIME)
    database.clock.advance(minutes=1)
    storage.save_results("second", 1, page, database.clock.now, LIFETIME)
    database.clock.advance(minutes=9)
    storage.save_results("third", 1, page, database.clock.now, LIFETIME)

    with database.sessions() as session:
        assert set(session.scalars(select(SavedSearch.search_text))) == {"second", "third"}


def test_a_pause_is_never_shortened(database: Database) -> None:
    """Two servers can be told to stop at almost the same moment, for different times."""
    storage = PostgresSearchStorage(database.sessions)
    now = database.clock.now
    assert storage.paused_until() is None

    storage.pause_until(now + timedelta(hours=1))
    storage.pause_until(now + timedelta(seconds=30))
    assert storage.paused_until() == now + timedelta(hours=1)

    storage.pause_until(now + timedelta(hours=2))
    assert storage.paused_until() == now + timedelta(hours=2)
