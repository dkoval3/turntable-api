"""POST /api/v1/logout (user story 3)."""

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.models import Login
from tests.conftest import Clock, Database, new_device

LOGOUT = "/api/v1/logout"
ME = "/api/v1/accounts/me"


@pytest.fixture
def cookie(client: TestClient, database: Database) -> str:
    """Logs the client in, and returns its cookie value."""
    cookie = database.add_login(database.add_account("sam"))
    client.cookies.set("turntable_login", cookie, domain="testserver.local", path="/")
    return cookie


def test_log_out_clears_the_cookie(client: TestClient, cookie: str) -> None:
    response = client.post(LOGOUT)

    assert response.status_code == 204
    assert response.content == b""
    value, *attributes = response.headers["set-cookie"].split("; ")
    assert value in ("turntable_login=", 'turntable_login=""')
    # The same attributes it was set with, or browsers may keep it.
    assert {"httponly", "secure", "samesite=lax", "path=/", "max-age=0"} <= {
        attribute.lower() for attribute in attributes
    }
    assert "turntable_login" not in client.cookies
    assert client.get(ME).status_code == 401


def test_kept_copy_of_the_cookie_stops_working(
    app: FastAPI, client: TestClient, cookie: str
) -> None:
    thief = new_device(app)
    thief.cookies.set("turntable_login", cookie)
    assert thief.get(ME).status_code == 200

    client.post(LOGOUT)

    assert thief.get(ME).status_code == 401


def test_other_devices_stay_logged_in(app: FastAPI, database: Database) -> None:
    account = database.add_account("sam")
    laptop, phone = new_device(app), new_device(app)
    laptop.cookies.set("turntable_login", database.add_login(account))
    phone.cookies.set("turntable_login", database.add_login(account))

    laptop.post(LOGOUT)

    assert laptop.get(ME).status_code == 401
    assert phone.get(ME).status_code == 200


def test_logging_out_twice(client: TestClient, database: Database, cookie: str) -> None:
    kept_cookie = {"Cookie": f"turntable_login={cookie}"}

    assert client.post(LOGOUT, headers=kept_cookie).status_code == 204
    assert client.post(LOGOUT, headers=kept_cookie).status_code == 204
    assert database.count(Login) == 0


@pytest.mark.parametrize("headers", [{}, {"Cookie": "turntable_login=made-up"}])
def test_logging_out_without_a_login(client: TestClient, headers: dict[str, str]) -> None:
    assert client.post(LOGOUT, headers=headers).status_code == 204


def test_logging_out_after_the_login_lapsed(
    client: TestClient, clock: Clock, cookie: str
) -> None:
    clock.advance(days=31)

    response = client.post(LOGOUT, headers={"Cookie": f"turntable_login={cookie}"})

    assert response.status_code == 204
    assert "max-age=0" in response.headers["set-cookie"].lower()
