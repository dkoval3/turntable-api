"""How often a member may search (FR-008)."""

from datetime import UTC, datetime, timedelta

import pytest

from app.domain.search_limit import recent, seconds_to_wait

NOW = datetime(2026, 1, 1, 20, 0, tzinfo=UTC)


def ago(*seconds: float) -> list[datetime]:
    return [NOW - timedelta(seconds=second) for second in seconds]


def test_only_the_last_60_seconds_count() -> None:
    assert recent(ago(300, 60, 59.999, 59, 0), NOW) == ago(59.999, 59, 0)
    assert recent([], NOW) == []


@pytest.mark.parametrize(
    ("searches", "limit", "expected"),
    [
        ([], 1, None),
        # One below the limit, and at it.
        (ago(50, 10), 3, None),
        (ago(50, 20, 10), 3, 10),
        # The oldest has just stopped counting, or is just about to.
        (ago(60, 20, 10), 3, None),
        (ago(59, 20, 10), 3, 1),
        # Rounded up, so that waiting this long is always enough.
        (ago(59.5, 20, 10), 3, 1),
        (ago(49.5, 20, 10), 3, 11),
        # All at once.
        (ago(0, 0, 0), 3, 60),
        # Above the limit, because it was lowered. Two, then three, must stop counting.
        (ago(50, 40, 20, 10), 3, 20),
        (ago(50, 40, 20), 1, 40),
        # The order does not matter.
        (ago(10, 50, 20), 3, 10),
    ],
)
def test_how_long_to_wait(searches: list[datetime], limit: int, expected: int | None) -> None:
    assert seconds_to_wait(searches, NOW, limit) == expected
