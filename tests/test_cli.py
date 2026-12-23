"""Server commands."""

import re
from collections.abc import Callable

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.cli import main
from app.config import Settings
from app.models import Account, AccountCreationToken, Login
from app.security import sha256, verify_password
from tests.conftest import PASSWORD, Database


@pytest.fixture(autouse=True)
def use_test_database(
    monkeypatch: pytest.MonkeyPatch, settings: Settings, database: Database
) -> None:
    monkeypatch.setenv("DATABASE_URL", settings.database_url)


# create-token (user story 1)


def test_create_token_prints_only_the_token(capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["create-token"]) == 0

    output = capsys.readouterr()
    assert re.fullmatch(r"[0-9a-f]{32}\n", output.out)
    assert output.err == ""


def test_created_token_works_for_sign_up(
    capsys: pytest.CaptureFixture[str], client: TestClient
) -> None:
    main(["create-token"])
    body = {
        "token": capsys.readouterr().out,
        "username": "sam",
        "email": "sam@example.com",
        "display_name": "Sam",
        "password": "correct-horse-battery",
    }

    assert client.post("/api/v1/accounts", json=body).status_code == 201


def test_each_run_creates_a_different_token_and_stores_only_its_hash(
    capsys: pytest.CaptureFixture[str], database: Database
) -> None:
    main(["create-token"])
    main(["create-token"])

    tokens = capsys.readouterr().out.split()
    assert len(set(tokens)) == 2
    with database.sessions() as session:
        stored = set(session.scalars(select(AccountCreationToken.token_hash)))
    assert stored == {sha256(token) for token in tokens}


# create-admin (user story 4)

type Answer = Callable[..., None]


@pytest.fixture
def answer(monkeypatch: pytest.MonkeyPatch) -> Answer:
    """Sets what the owner types when asked."""

    def set_answers(
        username: str = "dane",
        email: str = "dane@example.com",
        display_name: str = "Dane K",
        password: str = PASSWORD,
        password_again: str | None = None,
    ) -> None:
        typed = iter([username, email, display_name])
        hidden = iter([password, password if password_again is None else password_again])
        monkeypatch.setattr("builtins.input", lambda prompt="": next(typed))
        monkeypatch.setattr("app.cli.getpass", lambda prompt="": next(hidden))

    return set_answers


def test_create_admin(
    answer: Answer, capsys: pytest.CaptureFixture[str], database: Database
) -> None:
    answer()

    assert main(["create-admin"]) == 0

    output = capsys.readouterr()
    assert output.out == 'Created admin account "dane"\n'
    assert output.err == ""
    with database.sessions() as session:
        account = session.scalars(select(Account)).one()
    assert account.is_admin
    assert (account.username, account.email) == ("dane", "dane@example.com")
    assert account.display_name == "Dane K"
    assert verify_password(account.password_hash, PASSWORD)
    assert database.count(Login) == 0


def test_admin_can_log_in_and_is_identified_as_admin(answer: Answer, client: TestClient) -> None:
    answer()
    main(["create-admin"])

    response = client.post("/api/v1/login", json={"username": "dane", "password": PASSWORD})

    assert response.status_code == 200
    assert client.get("/api/v1/accounts/me").json()["is_admin"] is True


def test_second_admin_is_refused_before_asking_anything(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], database: Database
) -> None:
    database.add_account("dane", is_admin=True)

    def fail_if_asked(prompt: str = "") -> str:
        raise AssertionError("asked a question")

    monkeypatch.setattr("builtins.input", fail_if_asked)
    monkeypatch.setattr("app.cli.getpass", fail_if_asked)

    assert main(["create-admin"]) == 1

    output = capsys.readouterr()
    assert output.out == ""
    assert "admin account already exists" in output.err
    assert database.count(Account) == 1


def test_create_admin_lists_every_invalid_detail(
    answer: Answer, capsys: pytest.CaptureFixture[str], database: Database
) -> None:
    answer(username="d", email="dane", display_name=" ", password="hunter2")

    assert main(["create-admin"]) == 1

    output = capsys.readouterr()
    assert output.out == ""
    for field in ["username", "email", "display_name", "password"]:
        assert f"{field}: " in output.err
    assert "hunter2" not in output.err
    assert database.count(Account) == 0


def test_create_admin_lists_taken_details(
    answer: Answer, capsys: pytest.CaptureFixture[str], database: Database
) -> None:
    database.add_account("sam")
    answer(username="SAM", email="Sam@example.com")

    assert main(["create-admin"]) == 1

    errors = capsys.readouterr().err
    assert "username: This username is already taken" in errors
    assert "email: This email is already taken" in errors
    assert database.count(Account) == 1


def test_create_admin_lists_different_passwords_with_other_problems(
    answer: Answer, capsys: pytest.CaptureFixture[str], database: Database
) -> None:
    answer(username="d", password_again="something-else")

    assert main(["create-admin"]) == 1

    output = capsys.readouterr()
    assert "username: " in output.err
    assert "password: The two passwords are different" in output.err
    assert PASSWORD not in output.out + output.err
    assert "something-else" not in output.out + output.err
    assert database.count(Account) == 0


def test_create_admin_refuses_different_passwords(
    answer: Answer, capsys: pytest.CaptureFixture[str], database: Database
) -> None:
    answer(password_again="something-else")

    assert main(["create-admin"]) == 1

    assert capsys.readouterr().err == "password: The two passwords are different\n"
    assert database.count(Account) == 0


def test_create_admin_accepts_no_details_as_arguments(database: Database) -> None:
    with pytest.raises(SystemExit):
        main(["create-admin", "--password", PASSWORD])

    assert database.count(Account) == 0
