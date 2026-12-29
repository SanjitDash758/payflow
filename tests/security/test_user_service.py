import pytest
from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import sessionmaker
from app.core.security import verify_password
from app.models.user import User
from app.repositories.user_repository import UserRepository
from app.services.user_service import (
    UserAlreadyExistsError,
    UserService,
)



@pytest.fixture
def user_db(test_db_engine):
    SessionFactory = sessionmaker(
        bind=test_db_engine,
        expire_on_commit=False,
    )

    with SessionFactory() as db:
        try:
            db.execute(delete(User))
            db.commit()

            yield db

        finally:
            db.rollback()
            db.execute(delete(User))
            db.commit()


def test_register_user(user_db):
    service = UserService(user_db)

    user = service.register_user(
        email="alice@example.com",
        password="StrongPassword123!",
    )

    assert user.id is not None
    assert user.email == "alice@example.com"
    assert user.is_active is True
    assert user.password_hash != "StrongPassword123!"
    assert verify_password(
        "StrongPassword123!",
        user.password_hash,
    )


def test_register_user_normalizes_email(user_db):
    service = UserService(user_db)

    user = service.register_user(
        email="  ALICE@EXAMPLE.COM  ",
        password="StrongPassword123!",
    )

    assert user.email == "alice@example.com"


def test_register_user_rejects_duplicate_email(user_db):
    repository = UserRepository(user_db)

    repository.create(
        email="alice@example.com",
        password_hash="existing-password-hash",
    )
    user_db.commit()

    service = UserService(user_db)

    with pytest.raises(UserAlreadyExistsError):
        service.register_user(
            email="alice@example.com",
            password="AnotherPassword123!",
        )


@pytest.mark.parametrize(
    "email,password",
    [
        ("", "StrongPassword123!"),
        ("   ", "StrongPassword123!"),
        ("alice@example.com", ""),
    ],
)
def test_register_user_rejects_empty_input(
    user_db,
    email,
    password,
):
    service = UserService(user_db)

    with pytest.raises(ValueError):
        service.register_user(
            email=email,
            password=password,
        )


def test_register_user_commits_transaction(user_db):
    service = UserService(user_db)

    user = service.register_user(
        email="committed@example.com",
        password="StrongPassword123!",
    )

    user_id = user.id

    # Verify persistence through a separate session.
    SessionFactory = sessionmaker(
        bind=user_db.get_bind(),
        expire_on_commit=False,
    )

    with SessionFactory() as verification_db:
        persisted_user = verification_db.get(User, user_id)

        assert persisted_user is not None
        assert persisted_user.email == "committed@example.com"


def test_register_user_rolls_back_on_unexpected_integrity_error(
    user_db,
    monkeypatch,
):
    service = UserService(user_db)

    class UnexpectedUniqueViolation(Exception):
        sqlstate = "23505"

    original_error = IntegrityError(
        "INSERT INTO users ...",
        {},
        UnexpectedUniqueViolation("unexpected unique violation"),
    )

    def raise_integrity_error(**kwargs):
        raise original_error

    monkeypatch.setattr(
        service.user_repository,
        "create",
        raise_integrity_error,
    )

    with pytest.raises(IntegrityError):
        service.register_user(
            email="unexpected@example.com",
            password="StrongPassword123!",
        )
