"""What endpoints can ask FastAPI for, such as the current time and who is logged in."""

from datetime import UTC, datetime, timedelta
from typing import Annotated

from fastapi import Depends, HTTPException, Request, Response

from app import db
from app.config import Settings
from app.models import Account
from app.routers.login_cookie import LOGIN_COOKIE, set_login_cookie
from app.services import logins


def current_time() -> datetime:
    """The only place requests get the time from, so that tests can replace it."""
    return datetime.now(UTC)


def get_settings(request: Request) -> Settings:
    settings: Settings = request.app.state.settings
    return settings


def get_sessions(request: Request) -> db.Sessions:
    sessions: db.Sessions = request.app.state.sessions
    return sessions


type Now = Annotated[datetime, Depends(current_time)]
type AppSettings = Annotated[Settings, Depends(get_settings)]
type Sessions = Annotated[db.Sessions, Depends(get_sessions)]


def logged_in_account(
    request: Request, response: Response, sessions: Sessions, settings: AppSettings, now: Now
) -> Account:
    """Require a current login, and renew it."""
    login_token = request.cookies.get(LOGIN_COOKIE)
    if login_token is not None:
        lifetime = timedelta(days=settings.login_lifetime_days)
        account = logins.use_login(sessions, login_token, now, lifetime)
        if account is not None:
            set_login_cookie(response, login_token, settings)
            return account
    raise HTTPException(401, "Not logged in")


type LoggedInAccount = Annotated[Account, Depends(logged_in_account)]
