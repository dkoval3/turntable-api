"""Shared test tools. Tests use their own database on the local Postgres server."""

from collections.abc import Callable, Iterator
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from functools import cache
from pathlib import Path
from threading import Barrier
from uuid import UUID

import pytest
from alembic import command
from alembic.config import Config
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import URL, Engine, make_url, select, text, update
from sqlalchemy.orm import Session, sessionmaker

from app.config import Settings
from app.db import make_engine, make_sessionmaker
from app.domain.parties.standings import Standing, StoredStanding
from app.main import create_app
from app.models import (
    Account,
    AccountCreationToken,
    Base,
    Login,
    Participation,
    Party,
)
from app.routers.dependencies import get_clock
from app.security import hash_password, new_account_creation_token, new_login_token, sha256

TEST_DATABASE = "turntable_test"
PASSWORD = "correct-horse-battery"


@cache
def _password_hash() -> str:
    """Hashing is slow on purpose, so accounts added directly share one hash."""
    return hash_password(PASSWORD)


class Clock:
    """The time as the app sees it. Only moves when a test moves it."""

    def __init__(self) -> None:
        self.now = datetime(2026, 1, 1, 20, 0, tzinfo=UTC)

    def advance(self, **amount: float) -> None:
        self.now += timedelta(**amount)


class Database:
    """Adds rows directly, so that each story can be tested without the others."""

    def __init__(self, sessions: sessionmaker[Session], clock: Clock) -> None:
        self.sessions = sessions
        self.clock = clock

    def add_token(self) -> str:
        token = new_account_creation_token()
        with self.sessions.begin() as session:
            session.add(AccountCreationToken(token_hash=sha256(token), created_at=self.clock.now))
        return token

    def add_account(self, username: str = "sam", *, is_admin: bool = False) -> Account:
        account = Account(
            username=username,
            email=f"{username}@example.com",
            display_name=username.title(),
            password_hash=_password_hash(),
            is_admin=is_admin,
            created_at=self.clock.now,
        )
        with self.sessions.begin() as session:
            session.add(account)
        return account

    def add_login(self, account: Account) -> str:
        """Logs the account in now, and returns the cookie value."""
        login_token = new_login_token()
        with self.sessions.begin() as session:
            session.add(
                Login(
                    account_id=account.id,
                    token_hash=sha256(login_token),
                    last_used_at=self.clock.now,
                )
            )
        return login_token

    def add_party(
        self,
        admin: Account,
        name: str = "Friday",
        *,
        default_song_limit: int = 10,
        time_window_minutes: int = 60,
        ended: bool = False,
    ) -> Party:
        """Adds a Party with the admin as its only member, as starting one does."""
        party = Party(
            name=name,
            default_song_limit=default_song_limit,
            time_window_minutes=time_window_minutes,
            started_at=self.clock.now,
            ended_at=self.clock.now if ended else None,
        )
        with self.sessions.begin() as session:
            session.add(party)
        self.add_participation(party, admin, "member")
        return party

    def end_party(self, party: Party) -> None:
        with self.sessions.begin() as session:
            session.execute(
                update(Party).where(Party.id == party.id).values(ended_at=self.clock.now)
            )

    def add_participation(
        self,
        party: Party,
        account: Account,
        standing: Standing,
        individual_song_limit: int | None = None,
    ) -> None:
        """Adds nothing for "none", which is what a user without a row has."""
        if standing == "none":
            return
        with self.sessions.begin() as session:
            session.add(
                Participation(
                    party_id=party.id,
                    account_id=account.id,
                    standing=standing,
                    individual_song_limit=individual_song_limit,
                )
            )

    def participation(self, party: Party, account: Account) -> Participation | None:
        with self.sessions() as session:
            return session.scalars(
                select(Participation).where(
                    Participation.party_id == party.id, Participation.account_id == account.id
                )
            ).one_or_none()

    def standing(self, party: Party, account: Account) -> Standing:
        participation = self.participation(party, account)
        if participation is None:
            return "none"
        standing: StoredStanding = participation.standing
        return standing

    def party_rows(self) -> tuple[set[tuple[object, ...]], set[tuple[object, ...]]]:
        """Everything stored about every Party, to check that nothing changed."""
        with self.sessions() as session:
            return (
                {tuple(row) for row in session.execute(select(Party.__table__))},
                {tuple(row) for row in session.execute(select(Participation.__table__))},
            )

    def active_party_id(self) -> UUID | None:
        with self.sessions() as session:
            return session.scalars(select(Party.id).where(Party.ended_at.is_(None))).one_or_none()

    def count(self, table: type[Base]) -> int:
        with self.sessions() as session:
            return session.query(table).count()


@pytest.fixture(scope="session")
def database_url() -> URL:
    """Creates the test database if it is missing, and applies the real migrations."""
    main_url = make_url(Settings().database_url)
    test_url = main_url.set(database=TEST_DATABASE)

    server = make_engine(main_url)
    with server.connect().execution_options(isolation_level="AUTOCOMMIT") as connection:
        exists = connection.scalar(
            text("SELECT 1 FROM pg_database WHERE datname = :name"), {"name": TEST_DATABASE}
        )
        if not exists:
            connection.execute(text(f"CREATE DATABASE {TEST_DATABASE}"))
    server.dispose()

    config = Config(Path(__file__).parent.parent / "alembic.ini")
    config.attributes["database_url"] = test_url
    command.upgrade(config, "head")
    return test_url


@pytest.fixture(scope="session")
def engine(database_url: URL) -> Iterator[Engine]:
    engine = make_engine(database_url)
    yield engine
    engine.dispose()


@pytest.fixture
def clock() -> Clock:
    return Clock()


@pytest.fixture
def database(engine: Engine, clock: Clock) -> Database:
    """An empty database."""
    # Emptying tables is destructive, so make sure this is not the development database.
    assert engine.url.database == TEST_DATABASE
    tables = ", ".join(table.name for table in Base.metadata.sorted_tables)
    with engine.begin() as connection:
        connection.execute(text(f"TRUNCATE {tables}"))
    return Database(make_sessionmaker(engine), clock)


@pytest.fixture
def settings(database_url: URL) -> Settings:
    """The default settings, whatever the local .env file says."""
    return Settings(
        database_url=database_url.render_as_string(hide_password=False),
        login_failure_limit=5,
        login_block_minutes=15,
        login_lifetime_days=30,
        cookie_secure=True,
        default_song_limit=10,
        default_time_window_minutes=60,
        # The longest allowed, so that the regular check cannot hide a missing announcement.
        live_check_seconds=60,
    )


@pytest.fixture
def make_app(database: Database, clock: Clock) -> Iterator[Callable[[Settings], FastAPI]]:
    """Builds apps with any settings."""
    apps: list[FastAPI] = []

    def make(settings: Settings) -> FastAPI:
        app = create_app(settings)
        app.dependency_overrides[get_clock] = lambda: lambda: clock.now
        apps.append(app)
        return app

    yield make
    for app in apps:
        app.state.engine.dispose()


@pytest.fixture
def app(make_app: Callable[[Settings], FastAPI], settings: Settings) -> FastAPI:
    return make_app(settings)


def new_device(app: FastAPI) -> TestClient:
    """A client with its own cookies. Uses https because the login cookie is Secure."""
    return TestClient(app, base_url="https://testserver")


def logged_in_device(app: FastAPI, database: Database, account: Account) -> TestClient:
    """A new device that is already logged in as the account."""
    device = new_device(app)
    login_token = database.add_login(account)
    device.cookies.set("turntable_login", login_token, domain="testserver.local", path="/")
    return device


@pytest.fixture
def client(app: FastAPI) -> TestClient:
    return new_device(app)


def all_at_once[T](requests: list[Callable[[], T]]) -> list[T]:
    """Runs every request in its own thread, released at the same moment."""
    barrier = Barrier(len(requests))

    def run(request: Callable[[], T]) -> T:
        barrier.wait()
        return request()

    with ThreadPoolExecutor(len(requests)) as pool:
        return list(pool.map(run, requests))
