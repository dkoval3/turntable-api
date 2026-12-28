"""Logging in and out, and staying logged in.

Every function here is given the current time if it needs it. All except start_login run their own
database transaction.
"""

import math
from datetime import datetime, timedelta

from sqlalchemy import ColumnElement, and_, delete, func, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.changes import announce
from app.db import Sessions
from app.domain.accounts import clean_username
from app.models import Account, Login, LoginFailures
from app.security import DUMMY_PASSWORD_HASH, new_login_token, sha256, verify_password


class WrongCredentialsError(Exception):
    """The password is wrong or the username does not exist. Never say which."""


class LoginBlockedError(Exception):
    def __init__(self, seconds_left: int) -> None:
        super().__init__("Too many failed logins")
        self.seconds_left = seconds_left


def start_login(session: Session, account: Account, now: datetime) -> str:
    """Log the account in as part of the caller's transaction. Returns the cookie value."""
    login_token = new_login_token()
    session.add(
        Login(account_id=account.id, token_hash=sha256(login_token), last_used_at=now)
    )
    return login_token


def _is_usable(login_token: str, now: datetime, lifetime: timedelta) -> ColumnElement[bool]:
    return and_(Login.token_hash == sha256(login_token), Login.last_used_at > now - lifetime)


def use_login(
    sessions: Sessions, login_token: str, now: datetime, lifetime: timedelta
) -> Account | None:
    """Return the logged-in account and restart the login's lifetime, if it is current."""
    with sessions.begin() as session:
        # Checking and renewing in one statement means a lapsed login cannot be revived.
        account_id = session.scalar(
            update(Login)
            .where(_is_usable(login_token, now, lifetime))
            .values(last_used_at=now)
            .returning(Login.account_id)
        )
        return None if account_id is None else session.get(Account, account_id)


def is_current(sessions: Sessions, login_token: str, now: datetime, lifetime: timedelta) -> bool:
    """Whether the login could still be used. Does not renew it."""
    with sessions() as session:
        login_id = session.scalar(
            select(Login.id).where(_is_usable(login_token, now, lifetime))
        )
        return login_id is not None


def log_in(
    sessions: Sessions,
    username: str,
    password: str,
    now: datetime,
    *,
    failure_limit: int,
    block_length: timedelta,
    lifetime: timedelta,
) -> tuple[Account, str]:
    """Start a login on one device. Returns the account and the login's cookie value."""
    with sessions.begin() as session:
        # The lock makes attempts on one username run one at a time, so that guesses sent
        # together are all counted.
        failures = _lock_login_failures(session, username)
        if failures.blocked_until is not None and failures.blocked_until > now:
            seconds_left = (failures.blocked_until - now).total_seconds()
            raise LoginBlockedError(math.ceil(seconds_left))

        account = _find_account(session, username)
        password_hash = DUMMY_PASSWORD_HASH if account is None else account.password_hash
        password_is_right = verify_password(password_hash, password)
        if account is not None and password_is_right:
            failures.failure_count = 0
            session.execute(
                delete(Login).where(
                    Login.account_id == account.id, Login.last_used_at <= now - lifetime
                )
            )
            return account, start_login(session, account, now)

        failures.failure_count += 1
        if failures.failure_count >= failure_limit:
            failures.failure_count = 0
            failures.blocked_until = now + block_length

    # Raised only after the block above has committed. Raising inside it would undo the count.
    raise WrongCredentialsError


def _lock_login_failures(session: Session, username: str) -> LoginFailures:
    """Return the username's failure row, locked, creating it if this is the first attempt."""
    username_hash = sha256(username.lower())
    session.execute(
        insert(LoginFailures).values(username_hash=username_hash).on_conflict_do_nothing()
    )
    return session.scalars(
        select(LoginFailures).where(LoginFailures.username_hash == username_hash).with_for_update()
    ).one()


def _find_account(session: Session, username: str) -> Account | None:
    try:
        clean_username(username)
    except ValueError:
        # No account can have this username, and Postgres refuses some text, such as broken
        # Unicode.
        return None
    return session.scalar(select(Account).where(func.lower(Account.username) == username.lower()))


def log_out(sessions: Sessions, login_token: str) -> None:
    """End one device's login. Does nothing if it has already ended."""
    with sessions.begin() as session:
        ended = session.scalar(
            delete(Login).where(Login.token_hash == sha256(login_token)).returning(Login.id)
        )
        if ended is not None:
            announce(session)  # live updates that use this login must stop
