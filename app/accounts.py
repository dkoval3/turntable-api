"""Rules for tokens, accounts and logins.

Every function here runs its own database transaction and is given the current time.
"""

import math
import re
import unicodedata
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime, timedelta

from email_validator import validate_email
from sqlalchemy import delete, func, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, sessionmaker

from app.models import Account, AccountCreationToken, Login, LoginFailures
from app.security import (
    DUMMY_PASSWORD_HASH,
    hash_password,
    new_account_creation_token,
    new_login_token,
    sha256,
    verify_password,
)

type Sessions = sessionmaker[Session]


@dataclass(frozen=True)
class Problem:
    """Something wrong with one field. Never includes the submitted value."""

    field: str
    message: str


class InvalidTokenError(Exception):
    """The account creation token is missing, unknown or already used."""


class InvalidDetailsError(Exception):
    def __init__(self, problems: list[Problem]) -> None:
        super().__init__("Invalid account details")
        self.problems = problems


class AdminExistsError(Exception):
    """There can be only one admin account."""


class WrongCredentialsError(Exception):
    """The password is wrong or the username does not exist. Never say which."""


class LoginBlockedError(Exception):
    def __init__(self, seconds_left: int) -> None:
        super().__init__("Too many failed logins")
        self.seconds_left = seconds_left


# Account creation tokens


def create_token(sessions: Sessions, now: datetime) -> str:
    """Issue a token. Only its hash is stored, so it cannot be shown again."""
    token = new_account_creation_token()
    with sessions.begin() as session:
        session.add(AccountCreationToken(token_hash=sha256(token), created_at=now))
    return token


# Account details


def _clean_username(value: str) -> str:
    if not re.fullmatch(r"[A-Za-z0-9_-]{3,30}", value):
        raise ValueError("Must be 3 to 30 letters (a-z), digits, underscores or hyphens")
    return value


def _clean_email(value: str) -> str:
    try:
        result = validate_email(value, check_deliverability=False, allow_smtputf8=False)
    except ValueError:
        raise ValueError("Must be a valid email address") from None
    return result.normalized


def _clean_display_name(value: str) -> str:
    value = value.strip()
    if not 1 <= len(value) <= 50:
        raise ValueError("Must be 1 to 50 characters")
    # Cc is control characters and Cs is broken Unicode.
    if any(unicodedata.category(character) in ("Cc", "Cs") for character in value):
        raise ValueError("Contains characters that are not allowed")
    return value


def _clean_password(value: str) -> str:
    if not 8 <= len(value) <= 128:
        raise ValueError("Must be 8 to 128 characters")
    if any(unicodedata.category(character) == "Cs" for character in value):
        raise ValueError("Contains characters that are not allowed")
    return value


_CLEANERS = {
    "username": _clean_username,
    "email": _clean_email,
    "display_name": _clean_display_name,
    "password": _clean_password,
}


def _check_details(session: Session, submitted: Mapping[str, object]) -> dict[str, str]:
    """Return the cleaned details, or raise an error listing every problem."""
    valid: dict[str, str] = {}
    problems: dict[str, str] = {}
    for field, clean in _CLEANERS.items():
        value = submitted.get(field)
        if not isinstance(value, str):
            problems[field] = "Required, and must be text"
            continue
        try:
            valid[field] = clean(value)
        except ValueError as error:
            problems[field] = str(error)

    for field, column in (("username", Account.username), ("email", Account.email)):
        if field in valid and session.scalar(
            select(Account.id).where(func.lower(column) == func.lower(valid[field]))
        ):
            problems[field] = f"This {field} is already taken"

    if problems:
        raise InvalidDetailsError(
            [Problem(field, problems[field]) for field in _CLEANERS if field in problems]
        )
    return valid


def _add_account(
    session: Session, details: Mapping[str, str], now: datetime, *, is_admin: bool = False
) -> Account:
    account = Account(
        username=details["username"],
        email=details["email"],
        display_name=details["display_name"],
        password_hash=hash_password(details["password"]),
        is_admin=is_admin,
        created_at=now,
    )
    session.add(account)
    session.flush()  # Postgres generates the account's ID
    return account


# Signing up


def sign_up(
    sessions: Sessions, submitted: Mapping[str, object], now: datetime
) -> tuple[Account, str]:
    """Create an account and log it in. Returns the account and its login cookie value."""
    try:
        return _sign_up_once(sessions, submitted, now)
    except IntegrityError:
        # Someone took the username or email at the same moment, after we checked. They have
        # finished now, so a second run finds the name taken and reports it normally.
        return _sign_up_once(sessions, submitted, now)


def _sign_up_once(
    sessions: Sessions, submitted: Mapping[str, object], now: datetime
) -> tuple[Account, str]:
    submitted_token = submitted.get("token")
    if not isinstance(submitted_token, str):
        raise InvalidTokenError

    # Any error in this block undoes everything, which leaves the token unused.
    with sessions.begin() as session:
        # The lock makes other sign-ups with this token wait here until this one finishes.
        token = session.scalar(
            select(AccountCreationToken)
            .where(
                AccountCreationToken.token_hash == sha256(submitted_token.strip()),
                AccountCreationToken.used_by_account_id.is_(None),
            )
            .with_for_update()
        )
        if token is None:
            raise InvalidTokenError

        details = _check_details(session, submitted)
        account = _add_account(session, details, now)
        token.used_by_account_id = account.id
        return account, _start_login(session, account, now)


# The admin account


def admin_exists(sessions: Sessions) -> bool:
    with sessions() as session:
        return _admin_exists(session)


def _admin_exists(session: Session) -> bool:
    return session.scalar(select(Account.id).where(Account.is_admin)) is not None


def find_problems(sessions: Sessions, submitted: Mapping[str, object]) -> list[Problem]:
    """Check account details without creating anything."""
    with sessions() as session:
        try:
            _check_details(session, submitted)
        except InvalidDetailsError as error:
            return error.problems
    return []


def create_admin(sessions: Sessions, submitted: Mapping[str, object], now: datetime) -> Account:
    """Create the one admin account. Does not log anyone in."""
    try:
        return _create_admin_once(sessions, submitted, now)
    except IntegrityError:
        # Someone created an admin, or took the username or email, at the same moment. As in
        # sign_up, a second run finds and reports the problem normally.
        return _create_admin_once(sessions, submitted, now)


def _create_admin_once(
    sessions: Sessions, submitted: Mapping[str, object], now: datetime
) -> Account:
    with sessions.begin() as session:
        if _admin_exists(session):
            raise AdminExistsError
        details = _check_details(session, submitted)
        return _add_account(session, details, now, is_admin=True)


# Logins


def _start_login(session: Session, account: Account, now: datetime) -> str:
    login_token = new_login_token()
    session.add(
        Login(account_id=account.id, token_hash=sha256(login_token), last_used_at=now)
    )
    return login_token


def use_login(
    sessions: Sessions, login_token: str, now: datetime, lifetime: timedelta
) -> Account | None:
    """Return the logged-in account and restart the login's lifetime, if it is current."""
    with sessions.begin() as session:
        # Checking and renewing in one statement means a lapsed login cannot be revived.
        account_id = session.scalar(
            update(Login)
            .where(Login.token_hash == sha256(login_token), Login.last_used_at > now - lifetime)
            .values(last_used_at=now)
            .returning(Login.account_id)
        )
        return None if account_id is None else session.get(Account, account_id)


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
            return account, _start_login(session, account, now)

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
        _clean_username(username)
    except ValueError:
        # No account can have this username, and Postgres refuses some text, such as broken
        # Unicode.
        return None
    return session.scalar(select(Account).where(func.lower(Account.username) == username.lower()))


def log_out(sessions: Sessions, login_token: str) -> None:
    """End one device's login. Does nothing if it has already ended."""
    with sessions.begin() as session:
        session.execute(delete(Login).where(Login.token_hash == sha256(login_token)))
