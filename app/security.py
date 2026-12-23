"""Password hashing, and the random values used as tokens and login cookies."""

import hashlib
import secrets

from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError

# OWASP's minimum settings. The library's defaults use over three times the memory per login.
_hasher = PasswordHasher(memory_cost=19456, time_cost=2, parallelism=1)

# Checked when a username does not exist, so that the response takes just as long.
DUMMY_PASSWORD_HASH = _hasher.hash(secrets.token_urlsafe(32))


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(password_hash: str, password: str) -> bool:
    try:
        # surrogatepass: broken Unicode is simply a wrong password, not an error.
        return _hasher.verify(password_hash, password.encode("utf-8", "surrogatepass"))
    except VerifyMismatchError:
        return False


def new_account_creation_token() -> str:
    return secrets.token_hex(16)


def new_login_token() -> str:
    return secrets.token_urlsafe(32)


def sha256(value: str) -> bytes:
    """Hash a random token or a username. Too fast to be safe for passwords."""
    return hashlib.sha256(value.encode("utf-8", "surrogatepass")).digest()
