"""Database connections."""

from sqlalchemy import URL, Engine, create_engine
from sqlalchemy.orm import Session, sessionmaker


def make_engine(database_url: str | URL) -> Engine:
    # hide_parameters keeps submitted values, such as password hashes, out of error messages.
    return create_engine(database_url, hide_parameters=True)


def make_sessionmaker(engine: Engine) -> sessionmaker[Session]:
    # Objects stay readable after their transaction has finished.
    return sessionmaker(engine, expire_on_commit=False)
