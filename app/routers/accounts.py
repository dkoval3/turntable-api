"""Account endpoints. See contracts/http-api.md in specs/001-user-accounts."""

import json
from dataclasses import asdict
from typing import Any

from fastapi import APIRouter, HTTPException, Request, Response
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, ConfigDict

from app.routers.dependencies import AppSettings, LoggedInAccount, Now, Sessions
from app.routers.login_cookie import set_login_cookie
from app.services import accounts

router = APIRouter()


class AccountResponse(BaseModel):
    """A user's own account. Includes their email, so never use it to show other users."""

    model_config = ConfigDict(from_attributes=True)

    username: str
    email: str
    display_name: str
    is_admin: bool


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
