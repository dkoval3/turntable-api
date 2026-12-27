"""Which song limit applies to a user (FR-023)."""

import pytest

from app.domain.song_limits import song_limit


@pytest.mark.parametrize(
    ("individual", "default", "expected"),
    [
        (None, 10, 10),
        (15, 10, 15),
        (5, 10, 5),
        (0, 10, 0),  # 0 is a real limit, not a missing one
        (None, 0, 0),
        (15, 0, 15),
        (0, 0, 0),
    ],
)
def test_which_limit_applies(individual: int | None, default: int, expected: int) -> None:
    assert song_limit(individual, default) == expected
