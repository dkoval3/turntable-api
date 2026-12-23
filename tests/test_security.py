import re

from app.security import (
    DUMMY_PASSWORD_HASH,
    hash_password,
    new_account_creation_token,
    new_login_token,
    sha256,
    verify_password,
)


def test_password_matches_only_its_own_hash() -> None:
    password_hash = hash_password("first-password")

    assert password_hash.startswith("$argon2id$")
    assert "first-password" not in password_hash
    assert verify_password(password_hash, "first-password")
    assert not verify_password(password_hash, "second-password")


def test_broken_unicode_is_a_wrong_password_not_an_error() -> None:
    assert not verify_password(DUMMY_PASSWORD_HASH, "\ud800")


def test_sha256_accepts_broken_unicode() -> None:
    assert len(sha256("\ud800")) == 32


def test_account_creation_tokens_are_random() -> None:
    tokens = {new_account_creation_token() for _ in range(100)}

    assert len(tokens) == 100
    assert all(re.fullmatch(r"[0-9a-f]{32}", token) for token in tokens)


def test_login_tokens_are_random() -> None:
    tokens = {new_login_token() for _ in range(100)}

    assert len(tokens) == 100
    assert all(len(token) >= 43 for token in tokens)
