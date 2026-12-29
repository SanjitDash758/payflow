import pytest
from app.core.security import hash_password, verify_password
from app.core import security


def test_password_is_hashed():
    password = "Strong-PayFlow-Password-2026"

    password_hash = hash_password(password)

    assert password_hash != password
    assert password_hash.startswith("$argon2id$")


def test_correct_password_is_verified():
    password = "Strong-PayFlow-Password-2026"

    password_hash = hash_password(password)

    assert verify_password(password, password_hash) is True


def test_incorrect_password_is_rejected():
    password_hash = hash_password("Correct-Password-2026")

    assert verify_password("Wrong-Password-2026", password_hash) is False


def test_same_password_produces_different_hashes():
    password = "Strong-PayFlow-Password-2026"

    first_hash = hash_password(password)
    second_hash = hash_password(password)

    assert first_hash != second_hash


@pytest.mark.parametrize("password", ["", None])
def test_empty_password_is_rejected(password):
    with pytest.raises(ValueError):
        hash_password(password)


def test_invalid_hash_is_rejected():
    assert verify_password("Some-Password-2026", "invalid-hash") is False


def test_empty_verification_inputs_are_rejected():
    assert verify_password("", "some-hash") is False
    assert verify_password("some-password", "") is False

def test_verify_dummy_password_invokes_password_verification(monkeypatch):
    verification_calls = []

    def fake_verify_password(password, password_hash):
        verification_calls.append((password, password_hash))
        return False

    monkeypatch.setattr(
        security,
        "verify_password",
        fake_verify_password,
    )

    security.verify_dummy_password("UnknownAccountPassword123!")

    assert len(verification_calls) == 1

    password, password_hash = verification_calls[0]

    assert password == "UnknownAccountPassword123!"
    assert password_hash.startswith("$argon2id$")


def test_verify_dummy_password_does_not_accept_unknown_password():
    result = security.verify_password(
        "ArbitraryPassword123!",
        security._DUMMY_PASSWORD_HASH,
    )

    assert result is False
