"""Settings, read from environment variables and the .env file."""

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    # Left out of repr because it contains the database password.
    database_url: str = Field(repr=False)
    login_failure_limit: int = Field(default=5, ge=1)
    login_block_minutes: int = Field(default=15, ge=1)
    # Browsers such as Chrome cap cookies at 400 days.
    login_lifetime_days: int = Field(default=30, ge=1, le=400)
    cookie_secure: bool = True
    # These two are copied into each new Party, so changing them does not affect an active one.
    default_song_limit: int = Field(default=10, ge=0, le=100)
    default_time_window_minutes: int = Field(default=60, ge=1, le=1440)
    live_check_seconds: int = Field(default=15, ge=1, le=60)
    spotify_client_id: str = ""
    spotify_client_secret: str = Field(default="", repr=False)
    spotify_country: str = ""
    search_limit_per_minute: int = -1
    search_reuse_minutes: int = -1
