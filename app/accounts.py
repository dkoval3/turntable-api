"""Rules for tokens, accounts and logins.

Every function here runs its own database transaction and is given the current time.
"""

import re
import unicodedata
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime, timedelta

from email_validator import validate_email
from sqlalchemy import func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, sessionmaker

from app.models import Account, AccountCreationToken, Login
from app.security import hash_password, new_account_creation_token, new_login_token, sha256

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
        account = Account(
            username=details["username"],
            email=details["email"],
            display_name=details["display_name"],
            password_hash=hash_password(details["password"]),
            created_at=now,
        )
        session.add(account)
        session.flush()  # Postgres generates the account's ID
        token.used_by_account_id = account.id
        return account, _start_login(session, account, now)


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
