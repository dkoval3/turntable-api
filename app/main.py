"""Creates the app. Run with: uvicorn app.main:create_app --factory"""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from app.changes import Changes
from app.clients.spotify import SpotifyClient
from app.config import Settings
from app.db import make_engine, make_sessionmaker
from app.routers import accounts, live, logins, parties, search
from app.services.search_storage import PostgresSearchStorage


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or Settings()
    app = FastAPI(title="Turntable API", lifespan=_listen_for_changes)
    app.state.settings = settings
    app.state.engine = make_engine(settings.database_url)
    app.state.sessions = make_sessionmaker(app.state.engine)
    app.state.changes = Changes(settings.database_url)
    app.state.spotify = SpotifyClient(
        settings.spotify_client_id, settings.spotify_client_secret, settings.spotify_country
    )
    app.state.search_storage = PostgresSearchStorage(app.state.sessions)
    app.add_exception_handler(RequestValidationError, _invalid_request)
    for router in (accounts.router, logins.router, parties.router, live.router, search.router):
        app.include_router(router, prefix="/api/v1")
    return app


@asynccontextmanager
async def _listen_for_changes(app: FastAPI) -> AsyncIterator[None]:
    """For as long as the server runs, so that live connections hear of every change."""
    async with app.state.changes.listening():
        yield


async def _invalid_request(request: Request, error: Exception) -> JSONResponse:
    """Replaces FastAPI's handler, which repeats submitted values such as passwords."""
    assert isinstance(error, RequestValidationError)
    problems = []
    for problem in error.errors():
        # The location is ("body", field name), or ("body", position) for unreadable JSON.
        field = problem["loc"][-1] if len(problem["loc"]) > 1 else None
        problems.append(
            {
                "field": field if isinstance(field, str) else None,
                "message": "Required" if problem["type"] == "missing" else "Invalid value",
            }
        )
    return JSONResponse({"detail": problems}, status_code=422)
