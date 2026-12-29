import pytest
from app.core.security import hash_password, verify_password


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
