"""Every cell of the table of standings in data-model.md in specs/002-party-management."""

from collections.abc import Callable

import pytest

from app.domain.parties.standings import (
    AdminCannotLeaveError,
    LimitNotAllowedError,
    NotApprovedError,
    NoWaitingRequestError,
    Standing,
    approve,
    ask_to_join,
    check_limit_allowed,
    invite,
    join,
    leave,
    reject,
)

STANDINGS: list[Standing] = ["none", "requested", "rejected", "invited", "member", "left"]


def leave_as_user(current: Standing) -> Standing:
    return leave(current, is_admin=False)


@pytest.mark.parametrize(
    ("action", "current", "expected"),
    [
        (ask_to_join, "none", "requested"),
        (ask_to_join, "requested", "requested"),
        (ask_to_join, "rejected", "requested"),
        (ask_to_join, "invited", "member"),
        (ask_to_join, "member", "member"),
        (ask_to_join, "left", "member"),
        (join, "invited", "member"),
        (join, "member", "member"),
        (join, "left", "member"),
        (leave_as_user, "none", "none"),
        (leave_as_user, "requested", "requested"),
        (leave_as_user, "rejected", "rejected"),
        (leave_as_user, "invited", "invited"),
        (leave_as_user, "member", "left"),
        (leave_as_user, "left", "left"),
        (invite, "none", "invited"),
        (invite, "requested", "member"),
        (invite, "rejected", "invited"),
        (invite, "invited", "invited"),
        (invite, "member", "member"),
        (invite, "left", "left"),
        (approve, "requested", "member"),
        (reject, "requested", "rejected"),
    ],
)
def test_new_standing(
    action: Callable[[Standing], Standing], current: Standing, expected: Standing
) -> None:
    assert action(current) == expected


@pytest.mark.parametrize("current", ["none", "requested", "rejected"])
def test_joining_needs_approval(current: Standing) -> None:
    with pytest.raises(NotApprovedError):
        join(current)


@pytest.mark.parametrize("action", [approve, reject])
@pytest.mark.parametrize("current", ["none", "rejected", "invited", "member", "left"])
def test_deciding_needs_a_waiting_request(
    action: Callable[[Standing], Standing], current: Standing
) -> None:
    with pytest.raises(NoWaitingRequestError):
        action(current)


@pytest.mark.parametrize("current", STANDINGS)
def test_only_approved_users_can_have_a_limit(current: Standing) -> None:
    if current in ("invited", "member", "left"):
        check_limit_allowed(current)
    else:
        with pytest.raises(LimitNotAllowedError):
            check_limit_allowed(current)


def test_admin_cannot_leave() -> None:
    with pytest.raises(AdminCannotLeaveError):
        leave("member", is_admin=True)
