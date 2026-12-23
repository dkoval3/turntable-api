"""HTTP endpoints. See contracts/http-api.md in specs/001-user-accounts."""

import json
from dataclasses import asdict
from datetime import UTC, datetime, timedelta
from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, ConfigDict
from sqlalchemy.orm import Session, sessionmaker

from app import accounts
from app.config import Settings
from app.models import Account

LOGIN_COOKIE = "turntable_login"

router = APIRouter(prefix="/api/v1")


class AccountResponse(BaseModel):
    """A user's own account. Includes their email, so never use it to show other users."""

    model_config = ConfigDict(from_attributes=True)

    username: str
    email: str
    display_name: str
    is_admin: bool


class LoginRequest(BaseModel):
    username: str
    password: str


# Shared by the endpoints


def current_time() -> datetime:
    """The only place requests get the time from, so that tests can replace it."""
    return datetime.now(UTC)


def get_settings(request: Request) -> Settings:
    settings: Settings = request.app.state.settings
    return settings


def get_sessions(request: Request) -> sessionmaker[Session]:
    sessions: sessionmaker[Session] = request.app.state.sessions
    return sessions


type Now = Annotated[datetime, Depends(current_time)]
type AppSettings = Annotated[Settings, Depends(get_settings)]
type Sessions = Annotated[sessionmaker[Session], Depends(get_sessions)]


def set_login_cookie(response: Response, login_token: str, settings: Settings) -> None:
    lifetime = timedelta(days=settings.login_lifetime_days)
    _set_cookie(response, login_token, lifetime, settings)


def clear_login_cookie(response: Response, settings: Settings) -> None:
    _set_cookie(response, "", timedelta(0), settings)


def _set_cookie(response: Response, value: str, lifetime: timedelta, settings: Settings) -> None:
    # Setting and clearing must use the same attributes, or browsers may keep the old cookie.
    response.set_cookie(
        LOGIN_COOKIE,
        value,
        max_age=int(lifetime.total_seconds()),
        path="/",
        secure=settings.cookie_secure,
        httponly=True,
        samesite="lax",
    )


def logged_in_account(
    request: Request, response: Response, sessions: Sessions, settings: AppSettings, now: Now
) -> Account:
    """Require a current login, and renew it."""
    login_token = request.cookies.get(LOGIN_COOKIE)
    if login_token is not None:
        lifetime = timedelta(days=settings.login_lifetime_days)
        account = accounts.use_login(sessions, login_token, now, lifetime)
        if account is not None:
            set_login_cookie(response, login_token, settings)
            return account
    raise HTTPException(401, "Not logged in")


type LoggedInAccount = Annotated[Account, Depends(logged_in_account)]


# Endpoints

# Written by hand because sign_up reads the request itself.
_SIGN_UP_BODY: dict[str, Any] = {
    "requestBody": {
        "required": True,
        "content": {
            "application/json": {
                "schema": {
                    "type": "object",
                    "required": ["token", "username", "email", "display_name", "password"],
                    "properties": {
                        "token": {"type": "string"},
                        "username": {
                            "type": "string",
                            "minLength": 3,
                            "maxLength": 30,
                            "pattern": "^[A-Za-z0-9_-]+$",
                        },
                        "email": {"type": "string", "format": "email"},
                        "display_name": {"type": "string", "minLength": 1, "maxLength": 50},
                        "password": {
                            "type": "string",
                            "format": "password",
                            "minLength": 8,
                            "maxLength": 128,
                        },
                    },
                }
            }
        },
    }
}


@router.post("/accounts", status_code=201, openapi_extra=_SIGN_UP_BODY)
async def sign_up(
    request: Request, response: Response, sessions: Sessions, settings: AppSettings, now: Now
) -> AccountResponse:
    """Create an account with a single-use token, and log in."""
    # FastAPI would check the whole body first and return 422. An invalid token must always
    # return 401, so read the body here and let accounts.sign_up check the token first.
    try:
        body = json.loads(await request.body())
    except (ValueError, RecursionError):
        body = None
    submitted = body if isinstance(body, dict) else {}

    try:
        account, login_token = await run_in_threadpool(accounts.sign_up, sessions, submitted, now)
    except accounts.InvalidTokenError:
        raise HTTPException(401, "Invalid account creation token") from None
    except accounts.InvalidDetailsError as error:
        raise HTTPException(422, [asdict(problem) for problem in error.problems]) from None

    set_login_cookie(response, login_token, settings)
    return AccountResponse.model_validate(account)


@router.get("/accounts/me")
def my_account(account: LoggedInAccount) -> AccountResponse:
    """The logged-in user's own account."""
    return AccountResponse.model_validate(account)


@router.post("/login")
def log_in(
    body: LoginRequest, response: Response, sessions: Sessions, settings: AppSettings, now: Now
) -> AccountResponse:
    """Log in on this device."""
    try:
        account, login_token = accounts.log_in(
            sessions,
            body.username,
            body.password,
            now,
            failure_limit=settings.login_failure_limit,
            block_length=timedelta(minutes=settings.login_block_minutes),
            lifetime=timedelta(days=settings.login_lifetime_days),
        )
    except accounts.WrongCredentialsError:
        raise HTTPException(401, "Wrong username or password") from None
    except accounts.LoginBlockedError as error:
        raise HTTPException(
            429,
            "Too many failed logins. Try again later",
            headers={"Retry-After": str(error.seconds_left)},
        ) from None

    set_login_cookie(response, login_token, settings)
    return AccountResponse.model_validate(account)


@router.post("/logout", status_code=204)
def log_out(
    request: Request, response: Response, sessions: Sessions, settings: AppSettings
) -> None:
    """Log out on this device. Harmless when not logged in, so it never returns 401."""
    login_token = request.cookies.get(LOGIN_COOKIE)
    if login_token is not None:
        accounts.log_out(sessions, login_token)
    clear_login_cookie(response, settings)
