"""Starting, joining, configuring and ending Parties.

Every function here runs its own database transaction, and is given the current time if it needs
it.
"""

from collections.abc import Callable, Mapping
from datetime import datetime
from functools import partial
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.changes import announce
from app.db import Sessions
from app.domain.parties import standings
from app.domain.parties.settings import check_settings, check_song_limit
from app.domain.parties.standings import Standing
from app.domain.parties.views import ActiveParty, Participant, PartyState
from app.domain.validation import Problem
from app.models import Participation, Party
from app.services.accounts import list_people, person_exists


class NoActivePartyError(Exception):
    """No Party is active."""


class PartyNotActiveError(Exception):
    """Another Party is active, not this one."""


class PartyAlreadyActiveError(Exception):
    """Only one Party can be active at a time."""


class UserNotFoundError(Exception):
    """No account has this ID."""


class NotAMemberError(Exception):
    """Only members of the Party can do this."""


class InvalidSettingsError(Exception):
    def __init__(self, problems: list[Problem]) -> None:
        super().__init__("Invalid Party settings")
        self.problems = problems


def read_state(sessions: Sessions) -> PartyState:
    """The active Party and every user, all from the same moment."""
    with sessions() as session:
        # Every query in this transaction sees the database as it was at the first one.
        session.connection(execution_options={"isolation_level": "REPEATABLE READ"})
        party = session.scalar(select(Party).where(Party.ended_at.is_(None)))
        people = list_people(session)
        if party is None:
            return PartyState(None, tuple(Participant(person, "none", None) for person in people))

        participations = {
            participation.account_id: participation
            for participation in session.scalars(
                select(Participation).where(Participation.party_id == party.id)
            )
        }
        participants = []
        for person in people:
            participation = participations.get(person.id)
            limit = None if participation is None else participation.individual_song_limit
            participants.append(Participant(person, _standing(participation), limit))
        active_party = ActiveParty(
            party.id, party.name, party.default_song_limit, party.time_window_minutes
        )
        return PartyState(active_party, tuple(participants))


def check_member(sessions: Sessions, party_id: UUID, account_id: UUID) -> None:
    """Refuse anyone who is not a member of this Party, or if it is not active."""
    raise NotImplementedError


# Shared by the actions below


def _lock_party(session: Session, party_id: UUID) -> Party:
    """Return the Party if it is active. Every action on a Party must start with this.

    The lock makes other actions on the Party wait until this transaction finishes.
    """
    party = session.scalar(
        select(Party).where(Party.id == party_id, Party.ended_at.is_(None)).with_for_update()
    )
    if party is not None:
        return party
    if session.scalar(select(Party.id).where(Party.ended_at.is_(None))) is None:
        raise NoActivePartyError
    raise PartyNotActiveError


def _find_participation(
    session: Session, party_id: UUID, account_id: UUID
) -> Participation | None:
    """Return an existing user's participation, which is empty if their standing is "none"."""
    if not person_exists(session, account_id):
        raise UserNotFoundError
    return session.scalar(
        select(Participation).where(
            Participation.party_id == party_id, Participation.account_id == account_id
        )
    )


def _standing(participation: Participation | None) -> Standing:
    return "none" if participation is None else participation.standing


def _change_standing(
    sessions: Sessions, party_id: UUID, account_id: UUID, action: Callable[[Standing], Standing]
) -> None:
    """Apply one of the actions in domain/parties/standings.py to a user."""
    with sessions.begin() as session:
        _lock_party(session, party_id)
        participation = _find_participation(session, party_id, account_id)
        current = _standing(participation)
        new = action(current)
        # No action leads back to "none", so it can only mean that nothing changed.
        if new == current or new == "none":
            return
        if participation is None:
            session.add(Participation(party_id=party_id, account_id=account_id, standing=new))
        else:
            participation.standing = new
        announce(session)


# The Party itself


def start_party(
    sessions: Sessions,
    admin_id: UUID,
    submitted: Mapping[str, object],
    now: datetime,
    *,
    default_song_limit: int,
    default_time_window_minutes: int,
) -> None:
    """Start a Party with the admin as its first member. The defaults fill in what is left out."""
    settings, problems = check_settings(submitted, name_required=True)
    if problems:
        raise InvalidSettingsError(problems)
    if settings.default_song_limit is not None:
        default_song_limit = settings.default_song_limit
    if settings.time_window_minutes is not None:
        default_time_window_minutes = settings.time_window_minutes

    with sessions.begin() as session:
        # The index uq_parties_single_active allows one active Party. If there is one already,
        # or another start wins at the same moment, this adds nothing.
        party_id = session.scalar(
            insert(Party)
            .values(
                name=settings.name,
                default_song_limit=default_song_limit,
                time_window_minutes=default_time_window_minutes,
                started_at=now,
            )
            .on_conflict_do_nothing()
            .returning(Party.id)
        )
        if party_id is None:
            raise PartyAlreadyActiveError
        session.add(Participation(party_id=party_id, account_id=admin_id, standing="member"))
        announce(session)


def change_settings(sessions: Sessions, party_id: UUID, submitted: Mapping[str, object]) -> None:
    """Change the settings that were submitted, or none of them if any is invalid."""
    settings, problems = check_settings(submitted, name_required=False)
    if problems:
        raise InvalidSettingsError(problems)

    with sessions.begin() as session:
        party = _lock_party(session, party_id)
        if settings.name is not None:
            party.name = settings.name
        if settings.default_song_limit is not None:
            party.default_song_limit = settings.default_song_limit
        if settings.time_window_minutes is not None:
            party.time_window_minutes = settings.time_window_minutes
        announce(session)


def end_party(sessions: Sessions, party_id: UUID, now: datetime) -> None:
    """End the Party for good. Participations stay, but only the active Party's are ever used."""
    with sessions.begin() as session:
        _lock_party(session, party_id).ended_at = now
        announce(session)


# What users do for themselves


def ask_to_join(sessions: Sessions, party_id: UUID, account_id: UUID) -> None:
    _change_standing(sessions, party_id, account_id, standings.ask_to_join)


def join(sessions: Sessions, party_id: UUID, account_id: UUID) -> None:
    _change_standing(sessions, party_id, account_id, standings.join)


def leave(sessions: Sessions, party_id: UUID, account_id: UUID, *, is_admin: bool) -> None:
    action = partial(standings.leave, is_admin=is_admin)
    _change_standing(sessions, party_id, account_id, action)


# What the admin does for a user


def invite(sessions: Sessions, party_id: UUID, account_id: UUID) -> None:
    _change_standing(sessions, party_id, account_id, standings.invite)


def approve(sessions: Sessions, party_id: UUID, account_id: UUID) -> None:
    _change_standing(sessions, party_id, account_id, standings.approve)


def reject(sessions: Sessions, party_id: UUID, account_id: UUID) -> None:
    _change_standing(sessions, party_id, account_id, standings.reject)


def set_song_limit(
    sessions: Sessions, party_id: UUID, account_id: UUID, submitted: Mapping[str, object]
) -> None:
    limit, problems = check_song_limit(submitted)
    if problems:
        raise InvalidSettingsError(problems)
    _save_song_limit(sessions, party_id, account_id, limit)


def remove_song_limit(sessions: Sessions, party_id: UUID, account_id: UUID) -> None:
    _save_song_limit(sessions, party_id, account_id, None)


def _save_song_limit(
    sessions: Sessions, party_id: UUID, account_id: UUID, limit: int | None
) -> None:
    with sessions.begin() as session:
        _lock_party(session, party_id)
        participation = _find_participation(session, party_id, account_id)
        standings.check_limit_allowed(_standing(participation))
        assert participation is not None  # a user without one is never approved
        participation.individual_song_limit = limit
        announce(session)
