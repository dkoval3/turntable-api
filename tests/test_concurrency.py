"""Simultaneous requests, using real threads and real database locks."""

from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

import pytest
from fastapi import FastAPI
from httpx2 import Response

from app import accounts
from app.models import Account, Login
from tests.conftest import PASSWORD, Database, new_device


def all_at_once[T](requests: list[Callable[[], T]]) -> list[T]:
    """Runs every request in its own thread, released at the same moment."""
    barrier = Barrier(len(requests))

    def run(request: Callable[[], T]) -> T:
        barrier.wait()
        return request()

    with ThreadPoolExecutor(len(requests)) as pool:
        return list(pool.map(run, requests))


def sign_up(app: FastAPI, token: str, username: str, email: str) -> Callable[[], Response]:
    client = new_device(app)
    body = {
        "token": token,
        "username": username,
        "email": email,
        "display_name": "Sam",
        "password": PASSWORD,
    }
    return lambda: client.post("/api/v1/accounts", json=body)


def test_one_token_creates_one_account(app: FastAPI, database: Database) -> None:
    """SC-003: 100 rounds of 10 simultaneous sign-ups."""
    for round_number in range(1, 101):
        token = database.add_token()
        names = [f"user-{round_number}-{n}" for n in range(10)]

        responses = all_at_once(
            [sign_up(app, token, name, f"{name}@example.com") for name in names]
        )

        assert sorted(r.status_code for r in responses) == [201] + [401] * 9
        assert database.count(Account) == round_number
        assert database.count(Login) == round_number


@pytest.mark.parametrize("shared", ["username", "email"])
def test_same_name_with_different_tokens(app: FastAPI, database: Database, shared: str) -> None:
    for round_number in range(1, 21):
        tokens = [database.add_token(), database.add_token()]
        names = [f"a{round_number}", f"b{round_number}"]
        usernames = ["Same" + str(round_number), "same" + str(round_number)]
        emails = [f"{name}@example.com" for name in names]
        if shared == "email":
            emails = [f"{usernames[0]}@example.com"] * 2
            usernames = [f"user-{name}" for name in names]

        responses = all_at_once(
            [sign_up(app, *request) for request in zip(tokens, usernames, emails, strict=True)]
        )

        assert sorted(r.status_code for r in responses) == [201, 422]
        loser = 0 if responses[0].status_code == 422 else 1
        assert [p["field"] for p in responses[loser].json()["detail"]] == [shared]

        # The loser's token still works.
        name = f"retry-{round_number}"
        retry = sign_up(app, tokens[loser], name, f"{name}@example.com")()
        assert retry.status_code == 201


@pytest.mark.parametrize("username", ["sam", "nobody"])
def test_simultaneous_wrong_passwords_are_all_counted(
    app: FastAPI, database: Database, username: str
) -> None:
    """SC-007. "nobody" has no account, and neither username has a failure row yet."""
    database.add_account("sam")

    def attempt() -> Callable[[], Response]:
        client = new_device(app)
        body = {"username": username, "password": "wrong-password"}
        return lambda: client.post("/api/v1/login", json=body)

    responses = all_at_once([attempt() for _ in range(20)])

    assert sorted(r.status_code for r in responses) == [401] * 5 + [429] * 15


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
