"""The cookie that keeps a device logged in."""

from datetime import timedelta

from fastapi import Response

from app.config import Settings

LOGIN_COOKIE = "turntable_login"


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
