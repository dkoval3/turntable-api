"""How each action changes a user's standing with a Party.

See the table in data-model.md in specs/002-party-management.
"""

from typing import Literal

# "none" is what a user without a row has, so it is never stored.
type StoredStanding = Literal["requested", "rejected", "invited", "member", "left"]
type Standing = Literal["none"] | StoredStanding

# Approval lasts until the Party ends, so people who left still have it.
_APPROVED: tuple[Standing, ...] = ("invited", "member", "left")


class NotApprovedError(Exception):
    """Joining needs an invite, or a request that the admin approved."""


class NoWaitingRequestError(Exception):
    """There is no request to approve or reject."""


class LimitNotAllowedError(Exception):
    """Only approved users can have an individual song limit."""


class AdminCannotLeaveError(Exception):
    """The admin can only end the Party."""


def ask_to_join(current: Standing) -> Standing:
    return "member" if current in _APPROVED else "requested"


def join(current: Standing) -> Standing:
    if current not in _APPROVED:
        raise NotApprovedError
    return "member"


def leave(current: Standing, *, is_admin: bool) -> Standing:
    if is_admin:
        raise AdminCannotLeaveError
    return "left" if current == "member" else current


def invite(current: Standing) -> Standing:
    if current == "requested":
        return "member"
    return current if current in _APPROVED else "invited"


def approve(current: Standing) -> Standing:
    _check_waiting(current)
    return "member"


def reject(current: Standing) -> Standing:
    _check_waiting(current)
    return "rejected"


def _check_waiting(current: Standing) -> None:
    if current != "requested":
        raise NoWaitingRequestError


def check_limit_allowed(current: Standing) -> None:
    """Raise an error unless the user may have an individual song limit."""
    if current not in _APPROVED:
        raise LimitNotAllowedError
