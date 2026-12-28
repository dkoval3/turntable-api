"""Party endpoints, and the list of users. See contracts/http-api.md in specs/002-party-management."""

from collections.abc import Iterator
from dataclasses import asdict
from typing import Any
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException

from app import db
from app.domain.parties import standings
from app.domain.parties.views import PartyResponse, UserList, party_view, user_list
from app.models import Account
from app.routers.dependencies import (
    AdminAccount,
    AdminJsonBody,
    AppSettings,
    LoggedInAccount,
    Now,
    Sessions,
    admin_account,
)
from app.services import parties

_REFUSALS: dict[type[Exception], tuple[int, str]] = {
    parties.NoActivePartyError: (409, "There is no active Party"),
    parties.PartyNotActiveError: (409, "This Party is not active"),
    parties.PartyAlreadyActiveError: (409, "A Party is already active"),
    parties.UserNotFoundError: (404, "There is no such user"),
    standings.NotApprovedError: (403, "You need an invite or the admin's approval to join"),
    standings.NoWaitingRequestError: (409, "This user has no waiting request"),
    standings.LimitNotAllowedError: (409, "This user has not been approved"),
    standings.AdminCannotLeaveError: (409, "The admin cannot leave. End the Party instead"),
}


def _refusals() -> Iterator[None]:
    """Turn what the services refuse into responses, for every endpoint here."""
    try:
        yield
    except parties.InvalidSettingsError as error:
        raise HTTPException(422, [asdict(problem) for problem in error.problems]) from None
    except tuple(_REFUSALS) as error:
        status, message = _REFUSALS[type(error)]
        raise HTTPException(status, message) from None


router = APIRouter(dependencies=[Depends(_refusals)])

# For endpoints that do not need to know which account it is.
_ADMIN_ONLY = [Depends(admin_account)]


def _json_body(required: list[str], properties: dict[str, Any]) -> dict[str, Any]:
    """Describes a body in the API docs, because AdminJsonBody reads the request itself."""
    schema = {"type": "object", "required": required, "properties": properties}
    return {
        "requestBody": {"required": True, "content": {"application/json": {"schema": schema}}}
    }


_SONG_LIMIT = {"type": "integer", "minimum": 0, "maximum": 100}
_SETTINGS = {
    "name": {"type": "string", "minLength": 1, "maxLength": 50},
    "default_song_limit": _SONG_LIMIT,
    "time_window_minutes": {"type": "integer", "minimum": 1, "maximum": 1440},
}


def _party_response(sessions: db.Sessions, account: Account) -> PartyResponse:
    return party_view(parties.read_state(sessions), account.id)


# The Party itself


@router.get("/parties/active")
def active_party(account: LoggedInAccount, sessions: Sessions) -> PartyResponse:
    """The active Party, as the logged-in user may see it."""
    return _party_response(sessions, account)


@router.post("/parties", status_code=201, openapi_extra=_json_body(["name"], _SETTINGS))
def start_party(
    admin: AdminAccount,
    submitted: AdminJsonBody,
    sessions: Sessions,
    settings: AppSettings,
    now: Now,
) -> PartyResponse:
    """Start a Party. Admin only."""
    parties.start_party(
        sessions,
        admin.id,
        submitted,
        now,
        default_song_limit=settings.default_song_limit,
        default_time_window_minutes=settings.default_time_window_minutes,
    )
    return _party_response(sessions, admin)


@router.patch("/parties/{party_id}", openapi_extra=_json_body([], _SETTINGS))
def change_settings(
    party_id: UUID, admin: AdminAccount, submitted: AdminJsonBody, sessions: Sessions
) -> PartyResponse:
    """Change the settings that are sent. Admin only."""
    parties.change_settings(sessions, party_id, submitted)
    return _party_response(sessions, admin)


@router.post("/parties/{party_id}/end", status_code=204, dependencies=_ADMIN_ONLY)
def end_party(party_id: UUID, sessions: Sessions, now: Now) -> None:
    """End the Party for everyone. Admin only."""
    parties.end_party(sessions, party_id, now)


# What users do for themselves


@router.post("/parties/{party_id}/request")
def ask_to_join(party_id: UUID, account: LoggedInAccount, sessions: Sessions) -> PartyResponse:
    """Ask the admin to let you in."""
    parties.ask_to_join(sessions, party_id, account.id)
    return _party_response(sessions, account)


@router.post("/parties/{party_id}/join")
def join(party_id: UUID, account: LoggedInAccount, sessions: Sessions) -> PartyResponse:
    """Join with approval."""
    parties.join(sessions, party_id, account.id)
    return _party_response(sessions, account)


@router.post("/parties/{party_id}/leave")
def leave(party_id: UUID, account: LoggedInAccount, sessions: Sessions) -> PartyResponse:
    """Leave the Party. You can rejoin while it is active."""
    parties.leave(sessions, party_id, account.id, is_admin=account.is_admin)
    return _party_response(sessions, account)


# What the admin does for a user


@router.get("/users", dependencies=_ADMIN_ONLY)
def list_users(sessions: Sessions) -> UserList:
    """Every user and their standing with the active Party. Admin only."""
    return user_list(parties.read_state(sessions))


@router.post(
    "/parties/{party_id}/users/{account_id}/invite", status_code=204, dependencies=_ADMIN_ONLY
)
def invite(party_id: UUID, account_id: UUID, sessions: Sessions) -> None:
    """Approve a user before they ask, or approve their request. Admin only."""
    parties.invite(sessions, party_id, account_id)


@router.post(
    "/parties/{party_id}/users/{account_id}/approve", status_code=204, dependencies=_ADMIN_ONLY
)
def approve(party_id: UUID, account_id: UUID, sessions: Sessions) -> None:
    """Approve a waiting request. Admin only."""
    parties.approve(sessions, party_id, account_id)


@router.post(
    "/parties/{party_id}/users/{account_id}/reject", status_code=204, dependencies=_ADMIN_ONLY
)
def reject(party_id: UUID, account_id: UUID, sessions: Sessions) -> None:
    """Reject a waiting request. Admin only."""
    parties.reject(sessions, party_id, account_id)


@router.put(
    "/parties/{party_id}/users/{account_id}/song-limit",
    status_code=204,
    openapi_extra=_json_body(["song_limit"], {"song_limit": _SONG_LIMIT}),
)
def set_song_limit(
    party_id: UUID, account_id: UUID, submitted: AdminJsonBody, sessions: Sessions
) -> None:
    """Give a user their own song limit. Admin only."""
    parties.set_song_limit(sessions, party_id, account_id, submitted)


@router.delete(
    "/parties/{party_id}/users/{account_id}/song-limit",
    status_code=204,
    dependencies=_ADMIN_ONLY,
)
def remove_song_limit(party_id: UUID, account_id: UUID, sessions: Sessions) -> None:
    """Return a user to the Party's default song limit. Admin only."""
    parties.remove_song_limit(sessions, party_id, account_id)
