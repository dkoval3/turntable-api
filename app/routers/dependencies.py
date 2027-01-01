"""What endpoints can ask FastAPI for, such as the current time and who is logged in."""

import json
from collections.abc import Callable, Mapping
from datetime import UTC, datetime, timedelta
from typing import Annotated

from fastapi import Depends, HTTPException, Request, Response

from app import db
from app.clients.spotify import SpotifyClient
from app.config import Settings
from app.models import Account
from app.routers.login_cookie import LOGIN_COOKIE, set_login_cookie
from app.services import logins
from app.services.search_storage import SearchStorage

type Clock = Callable[[], datetime]


def get_clock() -> Clock:
    """The only place requests get the time from, so that tests can replace it."""
    return lambda: datetime.now(UTC)


def current_time(clock: Annotated[Clock, Depends(get_clock)]) -> datetime:
    return clock()


def get_settings(request: Request) -> Settings:
    settings: Settings = request.app.state.settings
    return settings


def get_sessions(request: Request) -> db.Sessions:
    sessions: db.Sessions = request.app.state.sessions
    return sessions


def get_spotify(request: Request) -> SpotifyClient:
    """The only place requests get the Spotify client from, so that tests can replace it."""
    spotify: SpotifyClient = request.app.state.spotify
    return spotify


def get_search_storage(request: Request) -> SearchStorage:
    storage: SearchStorage = request.app.state.search_storage
    return storage


type Now = Annotated[datetime, Depends(current_time)]
type AppSettings = Annotated[Settings, Depends(get_settings)]
type Sessions = Annotated[db.Sessions, Depends(get_sessions)]
type Spotify = Annotated[SpotifyClient, Depends(get_spotify)]
type Storage = Annotated[SearchStorage, Depends(get_search_storage)]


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


def admin_account(account: LoggedInAccount) -> Account:
    """Require the admin's login."""
    if not account.is_admin:
        raise HTTPException(403, "Only the admin can do this")
    return account


type AdminAccount = Annotated[Account, Depends(admin_account)]


async def json_object_for_admin(request: Request, admin: AdminAccount) -> Mapping[str, object]:
    """Read a JSON object, after checking that the admin sent it."""
    # FastAPI would read the body first, and return 422 even without a login.
    try:
        body = json.loads(await request.body())
    except (ValueError, RecursionError):
        body = None
    if not isinstance(body, dict):
        raise HTTPException(422, [{"field": None, "message": "Must be a JSON object"}])
    return body


type AdminJsonBody = Annotated[Mapping[str, object], Depends(json_object_for_admin)]
