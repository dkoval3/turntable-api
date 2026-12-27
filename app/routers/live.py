"""The live updates endpoint. See contracts/live-updates.md in specs/002-party-management."""

from fastapi import APIRouter, HTTPException

router = APIRouter()


@router.get("/live")
def live() -> None:
    """Send the current state, and then each change, as Server-Sent Events."""
    raise HTTPException(501)
