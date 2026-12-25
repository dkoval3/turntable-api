"""Account rules that no endpoint reaches."""

from collections.abc import Callable

from app.models import Account
from app.services import accounts
from tests.conftest import PASSWORD, Database, all_at_once


def test_two_admins_at_once(database: Database) -> None:
    def create(username: str) -> Callable[[], str]:
        details = {
            "username": username,
            "email": f"{username}@example.com",
            "display_name": username,
            "password": PASSWORD,
        }

        def run() -> str:
            try:
                accounts.create_admin(database.sessions, details, database.clock.now)
            except accounts.AdminExistsError:
                return "refused"
            return "created"

        return run

    for _ in range(20):
        with database.sessions.begin() as session:
            session.query(Account).delete()

        results = all_at_once([create("dane"), create("alex")])

        assert sorted(results) == ["created", "refused"]
        assert database.count(Account) == 1
