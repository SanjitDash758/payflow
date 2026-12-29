import secrets
from argon2 import PasswordHasher
from argon2.exceptions import (
    InvalidHashError,
    VerificationError,
    VerifyMismatchError,
)

_password_hasher = PasswordHasher()

# Generated once per application process using the same Argon2 parameters.
_DUMMY_PASSWORD_HASH = _password_hasher.hash(
    secrets.token_urlsafe(32)
)


def verify_dummy_password(password: str) -> None:
    """Perform Argon2 verification when an account does not exist."""
    verify_password(password, _DUMMY_PASSWORD_HASH)


def hash_password(password: str) -> str:
    if not password:
        raise ValueError("Password cannot be empty.")

    return _password_hasher.hash(password)


def verify_password(
    plain_password: str,
    password_hash: str,
) -> bool:
    if not plain_password or not password_hash:
        return False

    try:
        return _password_hasher.verify(
            password_hash,
            plain_password,
        )
    except (
        VerifyMismatchError,
        VerificationError,
        InvalidHashError,
    ):
        return False
