"""Login and logout endpoints. See contracts/http-api.md in specs/001-user-accounts."""

from datetime import timedelta

from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import BaseModel

from app.routers.accounts import AccountResponse
from app.routers.dependencies import AppSettings, Now, Sessions
from app.routers.login_cookie import LOGIN_COOKIE, clear_login_cookie, set_login_cookie
from app.services import logins

router = APIRouter()


class LoginRequest(BaseModel):
    username: str
    password: str


@router.post("/login")
def log_in(
    body: LoginRequest, response: Response, sessions: Sessions, settings: AppSettings, now: Now
) -> AccountResponse:
    """Log in on this device."""
    try:
        account, login_token = logins.log_in(
            sessions,
            body.username,
            body.password,
            now,
            failure_limit=settings.login_failure_limit,
            block_length=timedelta(minutes=settings.login_block_minutes),
            lifetime=timedelta(days=settings.login_lifetime_days),
        )
    except logins.WrongCredentialsError:
        raise HTTPException(401, "Wrong username or password") from None
    except logins.LoginBlockedError as error:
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
        logins.log_out(sessions, login_token)
    clear_login_cookie(response, settings)
