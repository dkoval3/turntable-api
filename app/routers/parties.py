"""Party endpoints, and the list of users. See contracts/http-api.md in specs/002-party-management."""

from fastapi import APIRouter, HTTPException

from app.domain.parties.views import PartyResponse, UserList

router = APIRouter()


@router.get("/parties/active")
def active_party() -> PartyResponse:
    """The active Party, as the logged-in user may see it."""
    raise HTTPException(501)


@router.post("/parties", status_code=201)
def start_party() -> PartyResponse:
    """Start a Party. Admin only."""
    raise HTTPException(501)


@router.patch("/parties/{party_id}")
def change_settings() -> PartyResponse:
    """Change the settings that are sent. Admin only."""
    raise HTTPException(501)


@router.post("/parties/{party_id}/end", status_code=204)
def end_party() -> None:
    """End the Party for everyone. Admin only."""
    raise HTTPException(501)


@router.post("/parties/{party_id}/request")
def ask_to_join() -> PartyResponse:
    """Ask the admin to let you in."""
    raise HTTPException(501)


@router.post("/parties/{party_id}/join")
def join() -> PartyResponse:
    """Join with approval."""
    raise HTTPException(501)


@router.post("/parties/{party_id}/leave")
def leave() -> PartyResponse:
    """Leave the Party. You can rejoin while it is active."""
    raise HTTPException(501)


@router.get("/users")
def list_users() -> UserList:
    """Every user and their standing with the active Party. Admin only."""
    raise HTTPException(501)


@router.post("/parties/{party_id}/users/{account_id}/invite", status_code=204)
def invite() -> None:
    """Approve a user before they ask, or approve their request. Admin only."""
    raise HTTPException(501)


@router.post("/parties/{party_id}/users/{account_id}/approve", status_code=204)
def approve() -> None:
    """Approve a waiting request. Admin only."""
    raise HTTPException(501)


@router.post("/parties/{party_id}/users/{account_id}/reject", status_code=204)
def reject() -> None:
    """Reject a waiting request. Admin only."""
    raise HTTPException(501)


@router.put("/parties/{party_id}/users/{account_id}/song-limit", status_code=204)
def set_song_limit() -> None:
    """Give a user their own song limit. Admin only."""
    raise HTTPException(501)


@router.delete("/parties/{party_id}/users/{account_id}/song-limit", status_code=204)
def remove_song_limit() -> None:
    """Return a user to the Party's default song limit. Admin only."""
    raise HTTPException(501)
