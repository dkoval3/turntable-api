"""POST /api/v1/login, and how long a login lasts (user story 2)."""

import json
from collections.abc import Callable

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from httpx2 import Response
from sqlalchemy import select

from app.config import Settings
from app.models import Login, LoginFailures
from app.security import sha256
from tests.conftest import PASSWORD, Clock, Database, new_device

LOGIN = "/api/v1/login"
ME = "/api/v1/accounts/me"


def log_in(client: TestClient, username: str = "sam", password: str = PASSWORD) -> Response:
    return client.post(LOGIN, json={"username": username, "password": password})


def fail(client: TestClient, times: int, username: str = "sam") -> None:
    for _ in range(times):
        assert log_in(client, username, "wrong-password").status_code == 401


# Success


def test_log_in(client: TestClient, database: Database) -> None:
    database.add_account("sam")

    response = log_in(client)

    assert response.status_code == 200
    assert response.json() == {
        "username": "sam",
        "email": "sam@example.com",
        "display_name": "Sam",
        "is_admin": False,
    }
    value, *attributes = response.headers["set-cookie"].split("; ")
    assert value.startswith("turntable_login=")
    assert {attribute.lower() for attribute in attributes} == {
        "httponly",
        "secure",
        "samesite=lax",
        "path=/",
        "max-age=2592000",
    }
    assert client.cookies["turntable_login"] not in response.text
    assert client.get(ME).json() == response.json()


def test_username_capitals_are_ignored(client: TestClient, database: Database) -> None:
    database.add_account("Sam")

    response = log_in(client, "sAM")

    assert response.status_code == 200
    assert response.json()["username"] == "Sam"


def test_two_devices_at_once(app: FastAPI, database: Database) -> None:
    database.add_account("sam")
    laptop, phone = new_device(app), new_device(app)

    log_in(laptop)
    log_in(phone)

    assert laptop.get(ME).status_code == phone.get(ME).status_code == 200
    assert laptop.cookies["turntable_login"] != phone.cookies["turntable_login"]


# Refused


def test_wrong_password_and_unknown_username_look_the_same(
    client: TestClient, database: Database
) -> None:
    database.add_account("sam")

    wrong_password = log_in(client, "sam", "wrong-password")
    unknown_username = log_in(client, "nobody", PASSWORD)

    assert wrong_password.status_code == unknown_username.status_code == 401
    assert wrong_password.text == unknown_username.text
    # Content-Length and Content-Type only, so no cookie and nothing that differs.
    assert wrong_password.headers == unknown_username.headers
    assert "set-cookie" not in wrong_password.headers


@pytest.mark.parametrize(
    ("body", "fields"),
    [
        ({}, ["username", "password"]),
        ({"password": "hunter2-secret"}, ["username"]),
        ({"username": "sam"}, ["password"]),
        ({"username": None, "password": "hunter2-secret"}, ["username"]),
        ({"username": "sam", "password": ["hunter2-secret"]}, ["password"]),
        ({"username": "sam", "password": 12345678}, ["password"]),
        (["hunter2-secret"], [None]),
    ],
)
def test_missing_or_non_text_fields(
    client: TestClient, database: Database, body: object, fields: list[str | None]
) -> None:
    response = client.post(LOGIN, json=body)

    assert response.status_code == 422
    assert [problem["field"] for problem in response.json()["detail"]] == fields
    assert "hunter2" not in response.text
    assert "12345678" not in response.text
    assert database.count(LoginFailures) == 0


def test_unreadable_json(client: TestClient, database: Database) -> None:
    response = client.post(
        LOGIN,
        content=b'{"password": "hunter2-secret"',
        headers={"Content-Type": "application/json"},
    )

    assert response.status_code == 422
    assert [problem["field"] for problem in response.json()["detail"]] == [None]
    assert "hunter2" not in response.text


@pytest.mark.parametrize(
    ("username", "password"),
    [
        ("sam", "broken-\ud800-unicode"),
        ("sam\ud800", PASSWORD),
        ("sam\x00", PASSWORD),
        ("sam", PASSWORD + "\x00"),
        ("", ""),
    ],
)
def test_unusual_text_is_a_wrong_username_or_password(
    client: TestClient, database: Database, username: str, password: str
) -> None:
    database.add_account("sam")

    # json.dumps escapes broken Unicode, which the client's own json option cannot send.
    response = client.post(
        LOGIN,
        content=json.dumps({"username": username, "password": password}),
        headers={"Content-Type": "application/json"},
    )

    assert response.status_code == 401
    assert response.json() == {"detail": "Wrong username or password"}
    assert database.count(LoginFailures) == 1


# How long a login lasts


def test_using_a_login_restarts_its_30_days(
    client: TestClient, database: Database, clock: Clock
) -> None:
    database.add_account("sam")
    log_in(client)

    for _ in range(3):
        clock.advance(days=29)
        assert client.get(ME).status_code == 200


@pytest.mark.parametrize("days", [30, 31, 365])
def test_unused_login_ends_after_30_days(
    client: TestClient, database: Database, clock: Clock, days: int
) -> None:
    cookie = database.add_login(database.add_account("sam"))
    clock.advance(days=days)

    # Sent directly, because a real browser would also have dropped the cookie by now.
    response = client.get(ME, headers={"Cookie": f"turntable_login={cookie}"})

    assert response.status_code == 401
    assert "set-cookie" not in response.headers


def test_login_works_until_just_before_30_days(
    client: TestClient, database: Database, clock: Clock
) -> None:
    client.cookies.set("turntable_login", database.add_login(database.add_account("sam")))
    clock.advance(days=30, seconds=-1)

    assert client.get(ME).status_code == 200


def test_changed_login_lifetime(
    make_app: Callable[[Settings], FastAPI], settings: Settings, database: Database, clock: Clock
) -> None:
    database.add_account("sam")
    client = new_device(make_app(settings.model_copy(update={"login_lifetime_days": 2})))

    assert "Max-Age=172800" in log_in(client).headers["set-cookie"]
    cookie = client.cookies["turntable_login"]
    clock.advance(days=1)
    assert client.get(ME).status_code == 200
    clock.advance(days=2)
    response = client.get(ME, headers={"Cookie": f"turntable_login={cookie}"})
    assert response.status_code == 401


def test_logging_in_deletes_only_that_accounts_lapsed_logins(
    client: TestClient, database: Database, clock: Clock
) -> None:
    sam, alex = database.add_account("sam"), database.add_account("alex")
    database.add_login(sam)
    alex_lapsed = database.add_login(alex)
    clock.advance(days=1)
    sam_current = database.add_login(sam)
    clock.advance(days=29)

    log_in(client)

    with database.sessions() as session:
        remaining = set(session.scalars(select(Login.token_hash)))
    kept = [alex_lapsed, sam_current, client.cookies["turntable_login"]]
    assert remaining == {sha256(cookie) for cookie in kept}


# The limit on failed logins


def test_blocked_after_5_failures(client: TestClient, database: Database, clock: Clock) -> None:
    database.add_account("sam")
    fail(client, 5)

    clock.advance(seconds=30.5)
    response = log_in(client)

    assert response.status_code == 429
    assert "try again later" in response.json()["detail"].lower()
    # 869.5 seconds are left. Rounding down would send people back too early.
    assert response.headers["retry-after"] == "870"
    assert "set-cookie" not in response.headers


def test_block_ends_after_15_minutes(
    client: TestClient, database: Database, clock: Clock
) -> None:
    database.add_account("sam")
    fail(client, 5)

    clock.advance(minutes=15, seconds=-1)
    assert log_in(client).status_code == 429
    clock.advance(seconds=1)
    assert log_in(client).status_code == 200


def test_counting_starts_again_after_a_block(
    client: TestClient, database: Database, clock: Clock
) -> None:
    database.add_account("sam")
    fail(client, 5)
    clock.advance(minutes=15)

    fail(client, 5)
    assert log_in(client).status_code == 429


def test_attempts_during_a_block_do_not_extend_it(
    client: TestClient, database: Database, clock: Clock
) -> None:
    database.add_account("sam")
    fail(client, 5)
    clock.advance(minutes=14)
    for _ in range(10):
        assert log_in(client, "sam", "wrong-password").status_code == 429

    clock.advance(minutes=1)
    fail(client, 4)
    assert log_in(client).status_code == 200


def test_success_resets_the_count(client: TestClient, database: Database) -> None:
    database.add_account("sam")

    for _ in range(3):
        fail(client, 4)
        assert log_in(client).status_code == 200


def test_unknown_username_is_blocked_in_the_same_way(
    client: TestClient, database: Database
) -> None:
    database.add_account("sam")
    fail(client, 5, "sam")
    fail(client, 5, "nobody")

    known, unknown = log_in(client, "sam"), log_in(client, "nobody")

    assert known.status_code == unknown.status_code == 429
    assert known.text == unknown.text
    assert known.headers == unknown.headers


def test_capitals_do_not_avoid_the_limit(client: TestClient, database: Database) -> None:
    database.add_account("sam")
    for username in ["sam", "Sam", "sAm", "saM", "SAM"]:
        fail(client, 1, username)

    assert log_in(client, "SaM").status_code == 429


def test_block_affects_only_new_logins_for_that_username(
    app: FastAPI, client: TestClient, database: Database
) -> None:
    client.cookies.set("turntable_login", database.add_login(database.add_account("sam")))
    database.add_account("alex")
    stranger = new_device(app)
    fail(stranger, 5)

    assert log_in(stranger).status_code == 429
    assert client.get(ME).status_code == 200
    assert log_in(stranger, "alex").status_code == 200


def test_changed_limit_and_block_length(
    make_app: Callable[[Settings], FastAPI], settings: Settings, database: Database, clock: Clock
) -> None:
    database.add_account("sam")
    changes = {"login_failure_limit": 2, "login_block_minutes": 1}
    client = new_device(make_app(settings.model_copy(update=changes)))
    fail(client, 2)

    response = log_in(client)
    assert response.status_code == 429
    assert response.headers["retry-after"] == "60"
    clock.advance(minutes=1)
    assert log_in(client).status_code == 200
