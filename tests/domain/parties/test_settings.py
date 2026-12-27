"""Valid Party names, song limits and time windows (FR-019 to FR-021, FR-025)."""

import pytest

from app.domain.parties.settings import PartySettings, check_settings, check_song_limit
from app.domain.validation import Problem

LENGTH = "Must be 1 to 50 characters"
NOT_TEXT = "Required, and must be text"
CHARACTERS = "Contains characters that are not allowed"
LIMIT = "Must be a whole number from 0 to 100"
WINDOW = "Must be a whole number from 1 to 1440"

NOT_WHOLE_NUMBERS = [True, False, "10", 10.0, 10.5, None, [10], {}]


@pytest.mark.parametrize(
    ("submitted", "stored"),
    [
        ("F", "F"),
        ("x" * 50, "x" * 50),
        ("  Friday night  ", "Friday night"),
        (" " + "x" * 50 + " ", "x" * 50),
        ("Fête 🎉", "Fête 🎉"),
    ],
)
def test_valid_names(submitted: str, stored: str) -> None:
    settings, problems = check_settings({"name": submitted}, name_required=True)

    assert problems == []
    assert settings == PartySettings(name=stored)


@pytest.mark.parametrize(
    ("submitted", "message"),
    [
        ("", LENGTH),
        ("   ", LENGTH),
        ("x" * 51, LENGTH),
        ("Fri\nday", CHARACTERS),
        ("Fri\x00day", CHARACTERS),
        ("Fri\ud800day", CHARACTERS),
        (None, NOT_TEXT),
        (5, NOT_TEXT),
        (["Friday"], NOT_TEXT),
    ],
)
@pytest.mark.parametrize("name_required", [True, False])
def test_invalid_names(submitted: object, message: str, name_required: bool) -> None:
    _, problems = check_settings({"name": submitted}, name_required=name_required)

    assert problems == [Problem("name", message)]


def test_name_can_be_left_out_only_when_not_required() -> None:
    assert check_settings({}, name_required=True)[1] == [Problem("name", NOT_TEXT)]
    assert check_settings({}, name_required=False) == (PartySettings(), [])


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("default_song_limit", 0),
        ("default_song_limit", 1),
        ("default_song_limit", 100),
        ("time_window_minutes", 1),
        ("time_window_minutes", 1440),
    ],
)
def test_valid_numbers(field: str, value: int) -> None:
    settings, problems = check_settings({field: value}, name_required=False)

    assert problems == []
    assert getattr(settings, field) == value
    assert settings.name is None


@pytest.mark.parametrize("value", [-1, 101, 10**30, *NOT_WHOLE_NUMBERS])
def test_invalid_default_song_limits(value: object) -> None:
    _, problems = check_settings({"default_song_limit": value}, name_required=False)

    assert problems == [Problem("default_song_limit", LIMIT)]


@pytest.mark.parametrize("value", [-1, 0, 1441, 10**30, *NOT_WHOLE_NUMBERS])
def test_invalid_time_windows(value: object) -> None:
    _, problems = check_settings({"time_window_minutes": value}, name_required=False)

    assert problems == [Problem("time_window_minutes", WINDOW)]


def test_every_problem_is_listed() -> None:
    _, problems = check_settings(
        {"name": "", "default_song_limit": 101, "time_window_minutes": 0}, name_required=True
    )

    assert len(problems) == 3
    assert set(problems) == {
        Problem("name", LENGTH),
        Problem("default_song_limit", LIMIT),
        Problem("time_window_minutes", WINDOW),
    }


def test_unknown_fields_are_ignored() -> None:
    submitted = {"name": "Friday", "ended_at": "now", "song_limit": -5}

    assert check_settings(submitted, name_required=True) == (PartySettings(name="Friday"), [])


@pytest.mark.parametrize("value", [0, 1, 100])
def test_valid_song_limits(value: int) -> None:
    assert check_song_limit({"song_limit": value}) == (value, [])


@pytest.mark.parametrize("value", [-1, 101, 10**30, *NOT_WHOLE_NUMBERS])
def test_invalid_song_limits(value: object) -> None:
    _, problems = check_song_limit({"song_limit": value})

    assert problems == [Problem("song_limit", LIMIT)]


def test_song_limit_is_required() -> None:
    _, problems = check_song_limit({"default_song_limit": 5})

    assert problems == [Problem("song_limit", LIMIT)]
