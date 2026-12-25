"""Secrets stay out of logs, errors and responses (SC-008, FR-028 to FR-030)."""

import logging
import traceback
from collections.abc import Callable

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from httpx2 import Response
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError

from app import cli
from app.config import Settings
from app.models import Account
from app.security import hash_password
from app.services import accounts
from tests.conftest import Clock, Database, new_device

ACCOUNTS = "/api/v1/accounts"
LOGIN = "/api/v1/login"
LOGOUT = "/api/v1/logout"
ME = "/api/v1/accounts/me"

PASSWORD = "secret-right-password"
WRONG_PASSWORD = "secret-wrong-password"
ADMIN_PASSWORD = "secret-admin-password"


@pytest.fixture(autouse=True)
def log_everything(caplog: pytest.LogCaptureFixture) -> None:
    """Must run before the app is built, because SQLAlchemy reads the log level only once."""
    caplog.set_level(logging.DEBUG)
    for name in ["sqlalchemy", "sqlalchemy.engine", "sqlalchemy.pool", "uvicorn", "fastapi"]:
        caplog.set_level(logging.DEBUG, logger=name)


def sign_up_body(token: str, username: str = "sam", **changes: object) -> dict[str, object]:
    return {
        "token": token,
        "username": username,
        "email": f"{username}@example.com",
        "display_name": "Sam",
        "password": PASSWORD,
    } | changes


def test_no_secret_is_logged_or_returned(
    log_everything: None,
    make_app: Callable[[Settings], FastAPI],
    settings: Settings,
    database: Database,
    clock: Clock,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
    capsys: pytest.CaptureFixture[str],
) -> None:
    app = make_app(settings)
    laptop, phone, stranger = new_device(app), new_device(app), new_device(app)
    responses: list[tuple[str, Response]] = []
    cookies: set[str] = set()

    def post(client: TestClient, path: str, body: object = None) -> int:
        response = client.post(path, json=body)
        responses.append((path, response))
        cookies.update(value for value in response.cookies.values() if value)
        return response.status_code

    def get_me(client: TestClient) -> int:
        response = client.get(ME)
        responses.append((ME, response))
        return response.status_code

    # Both commands
    monkeypatch.setenv("DATABASE_URL", settings.database_url)
    typed = iter(["dane", "dane@example.com", "Dane"])
    monkeypatch.setattr("builtins.input", lambda prompt="": next(typed))
    monkeypatch.setattr("app.cli.getpass", lambda prompt="": ADMIN_PASSWORD)
    assert cli.main(["create-token"]) == 0
    token = capsys.readouterr().out.strip()  # the one place a token is shown
    assert cli.main(["create-admin"]) == 0
    assert cli.main(["create-admin"]) == 1

    # Every kind of request
    assert post(laptop, ACCOUNTS, sign_up_body(token, email="not-an-email")) == 422
    assert post(laptop, ACCOUNTS, sign_up_body(token)) == 201
    assert post(stranger, ACCOUNTS, sign_up_body(token)) == 401
    assert post(phone, LOGIN, {"username": "SAM", "password": PASSWORD}) == 200
    assert post(stranger, LOGIN, {"password": PASSWORD}) == 422
    assert get_me(laptop) == 200
    assert get_me(stranger) == 401
    for _ in range(5):
        assert post(stranger, LOGIN, {"username": "sam", "password": WRONG_PASSWORD}) == 401
    assert post(stranger, LOGIN, {"username": "sam", "password": PASSWORD}) == 429
    clock.advance(minutes=15)
    assert post(laptop, LOGOUT) == 204
    assert get_me(laptop) == 401
    assert get_me(phone) == 200

    with database.sessions() as session:
        password_hashes = set(session.scalars(select(Account.password_hash)))
    assert len(cookies) == 2
    assert len(password_hashes) == 2
    secrets = {PASSWORD, WRONG_PASSWORD, ADMIN_PASSWORD, token} | cookies | password_hashes

    output = capsys.readouterr()
    logs = caplog.text
    assert "INSERT INTO accounts" in logs  # the database logs really were captured
    for secret in secrets:
        assert secret not in logs
        assert secret not in output.out + output.err
        for _, response in responses:
            assert secret not in response.text

    # Only these return an email address, and only to the person it belongs to.
    for path, response in responses:
        if "@example.com" in response.text:
            assert path in (ACCOUNTS, LOGIN, ME)
            assert response.status_code in (200, 201)
            assert response.json()["email"] == "sam@example.com"


def test_database_error_hides_submitted_values(
    log_everything: None,
    app: FastAPI,
    database: Database,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    token = database.add_token()
    password_hash = hash_password(PASSWORD)
    # Postgres cannot store this character, so saving the account fails.
    monkeypatch.setattr(accounts, "hash_password", lambda password: password_hash + "\x00")

    # What the person sees
    client = TestClient(app, base_url="https://testserver", raise_server_exceptions=False)
    response = client.post(ACCOUNTS, json=sign_up_body(token))
    assert response.status_code == 500
    assert response.text == "Internal Server Error"
    assert "set-cookie" not in response.headers

    # What the server would log
    with pytest.raises(SQLAlchemyError) as error:
        new_device(app).post(ACCOUNTS, json=sign_up_body(token))
    logs = caplog.text + "".join(traceback.format_exception(error.value))
    assert "INSERT INTO accounts" in logs
    for secret in [PASSWORD, password_hash, token]:
        assert secret not in logs
    assert database.count(Account) == 0
