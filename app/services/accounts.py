"""Creating accounts, and the tokens that allow it.

Public functions here are given the current time if they need it. All except list_people and
person_exists run their own database transaction.
"""

from collections.abc import Mapping
from datetime import datetime
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.changes import announce
from app.db import Sessions
from app.domain.accounts import DETAIL_FIELDS, Person, clean_details
from app.domain.validation import Problem
from app.models import Account, AccountCreationToken
from app.security import hash_password, new_account_creation_token, sha256
from app.services.logins import start_login


class InvalidTokenError(Exception):
    """The account creation token is missing, unknown or already used."""


class InvalidDetailsError(Exception):
    def __init__(self, problems: list[Problem]) -> None:
        super().__init__("Invalid account details")
        self.problems = problems


class AdminExistsError(Exception):
    """There can be only one admin account."""


# Account creation tokens


def create_token(sessions: Sessions, now: datetime) -> str:
    """Issue a token. Only its hash is stored, so it cannot be shown again."""
    token = new_account_creation_token()
    with sessions.begin() as session:
        session.add(AccountCreationToken(token_hash=sha256(token), created_at=now))
    return token


# Account details


def _check_details(session: Session, submitted: Mapping[str, object]) -> dict[str, str]:
    """Return the cleaned details, or raise an error listing every problem."""
    valid, problems = clean_details(submitted)
    for field, column in (("username", Account.username), ("email", Account.email)):
        if field in valid and session.scalar(
            select(Account.id).where(func.lower(column) == func.lower(valid[field]))
        ):
            problems[field] = f"This {field} is already taken"

    if problems:
        raise InvalidDetailsError(
            [Problem(field, problems[field]) for field in DETAIL_FIELDS if field in problems]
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
        announce(session)  # the admin sees every user
        return account, start_login(session, account, now)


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


# Showing people to others


def list_people(session: Session) -> list[Person]:
    """Every account, without email addresses, read in the caller's transaction."""
    rows = session.execute(
        select(Account.id, Account.username, Account.display_name, Account.is_admin)
    )
    return [Person(*row) for row in rows]


def person_exists(session: Session, account_id: UUID) -> bool:
    """Whether any account has this ID, read in the caller's transaction."""
    return session.scalar(select(Account.id).where(Account.id == account_id)) is not None
