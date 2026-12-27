"""How each action changes a user's standing with a Party.

See the table in data-model.md in specs/002-party-management.
"""

from typing import Literal

# "none" is what a user without a row has, so it is never stored.
type StoredStanding = Literal["requested", "rejected", "invited", "member", "left"]
type Standing = Literal["none"] | StoredStanding


class NotApprovedError(Exception):
    """Joining needs an invite, or a request that the admin approved."""


class NoWaitingRequestError(Exception):
    """There is no request to approve or reject."""


class LimitNotAllowedError(Exception):
    """Only approved users can have an individual song limit."""


class AdminCannotLeaveError(Exception):
    """The admin can only end the Party."""


def ask_to_join(current: Standing) -> Standing:
    raise NotImplementedError


def join(current: Standing) -> Standing:
    raise NotImplementedError


def leave(current: Standing, *, is_admin: bool) -> Standing:
    raise NotImplementedError


def invite(current: Standing) -> Standing:
    raise NotImplementedError


def approve(current: Standing) -> Standing:
    raise NotImplementedError


def reject(current: Standing) -> Standing:
    raise NotImplementedError


def check_limit_allowed(current: Standing) -> None:
    """Raise an error unless the user may have an individual song limit."""
    raise NotImplementedError
