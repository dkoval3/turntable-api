"""Database tables. Import every table here, so that Alembic and the tests know about it."""

from app.models.accounts import Account, AccountCreationToken, Login, LoginFailures
from app.models.base import Base
from app.models.parties import Participation, Party
from app.models.search import RecentSearches, SavedSearch, SpotifyPause

__all__ = [
    "Account",
    "AccountCreationToken",
    "Base",
    "Login",
    "LoginFailures",
    "Participation",
    "Party",
    "RecentSearches",
    "SavedSearch",
    "SpotifyPause",
]
