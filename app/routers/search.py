"""Song search. See contracts/http-api.md in specs/003-spotify-connection-search."""

from fastapi import APIRouter, HTTPException

router = APIRouter()


@router.get("/parties/{party_id}/song-search")
def search_songs() -> None:
    """Songs on Spotify that match some text, for members of the active Party."""
    raise HTTPException(501)
