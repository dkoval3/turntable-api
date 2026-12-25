"""Database connections."""

import logging

from sqlalchemy import URL, Engine, create_engine
from sqlalchemy.orm import Session, sessionmaker

type Sessions = sessionmaker[Session]


def _is_not_debug(record: logging.LogRecord) -> bool:
    return record.levelno > logging.DEBUG


def make_engine(database_url: str | URL) -> Engine:
    # At debug level SQLAlchemy logs every row it reads, which includes password hashes.
    logging.getLogger("sqlalchemy.engine.Engine").addFilter(_is_not_debug)
    # hide_parameters keeps submitted values, such as password hashes, out of error messages.
    return create_engine(database_url, hide_parameters=True)


def make_sessionmaker(engine: Engine) -> Sessions:
    # Objects stay readable after their transaction has finished.
    return sessionmaker(engine, expire_on_commit=False)
