"""POST /api/v1/accounts and GET /api/v1/accounts/me (user story 1)."""

import json

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.models import Account, AccountCreationToken, Login
from tests.conftest import PASSWORD, Clock, Database, new_device

ACCOUNTS = "/api/v1/accounts"
ME = "/api/v1/accounts/me"


def details(token: object, **changes: object) -> dict[str, object]:
    """A valid sign-up, apart from any changes."""
    return {
        "token": token,
        "username": "Sam_1",
        "email": "sam@example.com",
        "display_name": "Sam K",
        "password": PASSWORD,
    } | changes


# Success


def test_sign_up_creates_an_ordinary_account(client: TestClient, database: Database) -> None:
    response = client.post(ACCOUNTS, json=details(database.add_token()))

    assert response.status_code == 201
    assert response.json() == {
        "username": "Sam_1",
        "email": "sam@example.com",
        "display_name": "Sam K",
        "is_admin": False,
    }
    with database.sessions() as session:
        account = session.scalars(select(Account)).one()
        token = session.scalars(select(AccountCreationToken)).one()
    assert account.created_at == database.clock.now
    assert account.password_hash.startswith("$argon2id$")
    assert token.used_by_account_id == account.id


def test_sign_up_logs_in(client: TestClient, database: Database) -> None:
    created = client.post(ACCOUNTS, json=details(database.add_token()))

    me = client.get(ME)

    assert me.status_code == 200
    assert me.json() == created.json()


def test_login_cookie(client: TestClient, database: Database) -> None:
    response = client.post(ACCOUNTS, json=details(database.add_token()))

    value, *attributes = response.headers["set-cookie"].split("; ")
    assert value.startswith("turntable_login=")
    assert {attribute.lower() for attribute in attributes} == {
        "httponly",
        "secure",
        "samesite=lax",
        "path=/",
        "max-age=2592000",
    }
    cookie = client.cookies["turntable_login"]
    assert cookie not in response.text
    with database.sessions() as session:
        assert session.scalars(select(Login)).one().token_hash != cookie.encode()


def test_year_old_token_works(client: TestClient, database: Database, clock: Clock) -> None:
    token = database.add_token()
    clock.advance(days=365)

    assert client.post(ACCOUNTS, json=details(token)).status_code == 201


def test_spaces_around_token_are_ignored(client: TestClient, database: Database) -> None:
    token = f"  {database.add_token()}\n"

    assert client.post(ACCOUNTS, json=details(token)).status_code == 201


def test_cannot_sign_up_as_admin(client: TestClient, database: Database) -> None:
    response = client.post(ACCOUNTS, json=details(database.add_token(), is_admin=True))

    assert response.status_code == 201
    assert response.json()["is_admin"] is False
    assert client.get(ME).json()["is_admin"] is False


# The token is checked before anything else


@pytest.mark.parametrize("token", ["0" * 32, "", None, 42, ["x"], {"a": 1}, "\x00"])
def test_invalid_token(client: TestClient, database: Database, token: object) -> None:
    database.add_token()

    response = client.post(ACCOUNTS, json=details(token))

    assert response.status_code == 401
    assert "set-cookie" not in response.headers
    assert database.count(Account) == 0


def test_used_token(app: FastAPI, client: TestClient, database: Database) -> None:
    token = database.add_token()
    client.post(ACCOUNTS, json=details(token))

    response = new_device(app).post(
        ACCOUNTS, json=details(token, username="alex", email="alex@example.com")
    )

    assert response.status_code == 401
    assert database.count(Account) == 1


def test_every_token_problem_gets_the_same_response(
    app: FastAPI, client: TestClient, database: Database
) -> None:
    used = database.add_token()
    client.post(ACCOUNTS, json=details(used))
    stranger = new_device(app)

    missing = details(None)
    del missing["token"]
    responses = [
        stranger.post(ACCOUNTS, json=missing),
        stranger.post(ACCOUNTS, json=details("unknown")),
        stranger.post(ACCOUNTS, json=details(used)),
        stranger.post(ACCOUNTS, json=[]),
        stranger.post(ACCOUNTS, json="text"),
        stranger.post(ACCOUNTS),
        stranger.post(ACCOUNTS, content=b"{not json"),
        stranger.post(ACCOUNTS, content=b"\xff\xfe\xfd"),
        stranger.post(ACCOUNTS, content=b"[" * 200_000),
    ]

    assert {response.status_code for response in responses} == {401}
    assert len({response.text for response in responses}) == 1


def test_invalid_token_hides_every_other_problem(
    app: FastAPI, client: TestClient, database: Database
) -> None:
    client.post(ACCOUNTS, json=details(database.add_token()))
    stranger = new_device(app)

    taken = stranger.post(ACCOUNTS, json=details("unknown"))
    invalid = stranger.post(ACCOUNTS, json=details("unknown", username="", password=1))

    assert taken.status_code == invalid.status_code == 401
    assert taken.text == invalid.text


# Invalid details


def problem_fields(client: TestClient, body: dict[str, object]) -> list[str]:
    """The fields reported as invalid, or an empty list if the sign-up worked."""
    # json.dumps escapes broken Unicode, which the client's own json option cannot send.
    response = client.post(ACCOUNTS, content=json.dumps(body))
    if response.status_code == 201:
        return []
    assert response.status_code == 422
    assert all(set(problem) == {"field", "message"} for problem in response.json()["detail"])
    return [problem["field"] for problem in response.json()["detail"]]


def test_all_problems_are_listed_and_token_stays_usable(
    client: TestClient, database: Database
) -> None:
    token = database.add_token()

    assert problem_fields(client, {"token": token}) == [
        "username",
        "email",
        "display_name",
        "password",
    ]
    assert database.count(Account) == 0
    assert problem_fields(client, details(token)) == []


def test_taken_username_and_email_ignore_capitals(
    app: FastAPI, client: TestClient, database: Database
) -> None:
    client.post(ACCOUNTS, json=details(database.add_token()))
    token = database.add_token()
    other = new_device(app)

    taken = details(token, username="sAM_1", email="SAM@Example.com")
    assert problem_fields(other, taken) == ["username", "email"]
    assert problem_fields(other, taken | {"password": "short"}) == ["username", "email", "password"]
    # The display name is the same as the first account's, which is allowed.
    assert problem_fields(other, details(token, username="alex", email="a@example.com")) == []


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("username", "abc"),
        ("username", "a" * 30),
        ("username", "A-z_9"),
        ("email", "first.last+tag@sub.example.com"),
        ("display_name", "S"),
        ("display_name", "S" * 50),
        ("display_name", "  " + "S" * 50 + "  "),
        ("display_name", "Zoë 👩‍💻"),
        ("password", "12345678"),
        ("password", "x" * 128),
        ("password", "        "),
        ("password", "pässwörd🔑"),
    ],
)
def test_allowed_values(client: TestClient, database: Database, field: str, value: str) -> None:
    assert problem_fields(client, details(database.add_token(), **{field: value})) == []


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("username", "ab"),
        ("username", "a" * 31),
        ("username", "sam k"),
        ("username", "sam\n"),
        ("username", "säm"),
        ("username", "sam١"),
        ("username", " sam"),
        ("email", "sam"),
        ("email", "sam@"),
        ("email", "sam@localhost"),
        ("email", "säm@example.com"),
        ("email", "\ud800@example.com"),
        ("display_name", ""),
        ("display_name", "   "),
        ("display_name", "S" * 51),
        ("display_name", "Sam\x00K"),
        ("display_name", "Sam\nK"),
        ("display_name", "Sam\ud800"),
        ("password", "1234567"),
        ("password", "x" * 129),
        ("password", "broken-\ud800-unicode"),
        ("username", None),
        ("email", 1),
        ("display_name", ["Sam"]),
        ("password", {"a": 1}),
    ],
)
def test_refused_values(
    client: TestClient, database: Database, field: str, value: object
) -> None:
    assert problem_fields(client, details(database.add_token(), **{field: value})) == [field]
    assert database.count(Account) == 0


def test_display_name_is_trimmed_and_password_is_not(
    client: TestClient, database: Database
) -> None:
    body = details(database.add_token(), display_name="  Sam  ", password="  1234  ")

    assert client.post(ACCOUNTS, json=body).json()["display_name"] == "Sam"


def test_problems_do_not_repeat_the_password(client: TestClient, database: Database) -> None:
    response = client.post(ACCOUNTS, json=details(database.add_token(), password="hunter2"))

    assert response.status_code == 422
    assert "hunter2" not in response.text


# Checking who is logged in


def test_me_requires_a_login(client: TestClient) -> None:
    assert client.get(ME).status_code == 401


def test_me_refuses_an_unknown_cookie(client: TestClient) -> None:
    client.cookies.set("turntable_login", "made-up")

    response = client.get(ME)

    assert response.status_code == 401
    assert "set-cookie" not in response.headers


def test_using_a_login_renews_the_cookie(client: TestClient, database: Database) -> None:
    client.post(ACCOUNTS, json=details(database.add_token()))
    cookie = client.cookies["turntable_login"]

    response = client.get(ME)

    assert response.headers["set-cookie"].startswith(f"turntable_login={cookie}; ")
    assert "Max-Age=2592000" in response.headers["set-cookie"]
