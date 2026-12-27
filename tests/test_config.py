from pathlib import Path

import pytest
from pydantic import ValidationError

from app.config import Settings

VARIABLES = [
    "DATABASE_URL",
    "LOGIN_FAILURE_LIMIT",
    "LOGIN_BLOCK_MINUTES",
    "LOGIN_LIFETIME_DAYS",
    "COOKIE_SECURE",
    "DEFAULT_SONG_LIMIT",
    "DEFAULT_TIME_WINDOW_MINUTES",
    "LIVE_CHECK_SECONDS",
]


@pytest.fixture(autouse=True)
def no_local_settings(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.chdir(tmp_path)  # a folder with no .env file
    for variable in VARIABLES:
        monkeypatch.delenv(variable, raising=False)


def test_defaults(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DATABASE_URL", "postgresql+psycopg://localhost/example")

    settings = Settings()

    assert settings.login_failure_limit == 5
    assert settings.login_block_minutes == 15
    assert settings.login_lifetime_days == 30
    assert settings.cookie_secure is True


def test_party_defaults(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DATABASE_URL", "postgresql+psycopg://localhost/example")

    settings = Settings()

    assert settings.default_song_limit == 10
    assert settings.default_time_window_minutes == 60
    assert settings.live_check_seconds == 15


@pytest.mark.parametrize(
    ("variable", "lowest", "highest"),
    [
        ("DEFAULT_SONG_LIMIT", 0, 100),
        ("DEFAULT_TIME_WINDOW_MINUTES", 1, 1440),
        ("LIVE_CHECK_SECONDS", 1, 60),
    ],
)
def test_party_setting_ranges(
    monkeypatch: pytest.MonkeyPatch, variable: str, lowest: int, highest: int
) -> None:
    monkeypatch.setenv("DATABASE_URL", "postgresql+psycopg://localhost/example")

    for value in (lowest, highest):
        monkeypatch.setenv(variable, str(value))
        assert getattr(Settings(), variable.lower()) == value
    for value in (lowest - 1, highest + 1):
        monkeypatch.setenv(variable, str(value))
        with pytest.raises(ValidationError) as error:
            Settings()
        assert variable.lower() in str(error.value).lower()


def test_database_url_is_required() -> None:
    with pytest.raises(ValidationError):
        Settings()


@pytest.mark.parametrize(
    ("variable", "value"),
    [
        ("LOGIN_FAILURE_LIMIT", "0"),
        ("LOGIN_BLOCK_MINUTES", "0"),
        ("LOGIN_LIFETIME_DAYS", "0"),
        ("LOGIN_LIFETIME_DAYS", "401"),
    ],
)
def test_out_of_range_values_are_refused(
    monkeypatch: pytest.MonkeyPatch, variable: str, value: str
) -> None:
    monkeypatch.setenv("DATABASE_URL", "postgresql+psycopg://localhost/example")
    monkeypatch.setenv(variable, value)

    with pytest.raises(ValidationError):
        Settings()


def test_repr_hides_the_database_password() -> None:
    settings = Settings(database_url="postgresql+psycopg://user:hunter2@localhost/example")

    assert "hunter2" not in repr(settings)
