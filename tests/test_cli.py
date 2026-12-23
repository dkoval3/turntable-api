"""Server commands."""

import re

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.cli import main
from app.config import Settings
from app.models import AccountCreationToken
from app.security import sha256
from tests.conftest import Database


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
