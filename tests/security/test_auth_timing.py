from sqlalchemy import delete
from sqlalchemy.orm import sessionmaker
from app.models.user import User
from unittest.mock import patch
import pytest
from app.core import security
from app.services.user_service import UserService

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

@pytest.fixture
def registered_user(user_db):
    return UserService(user_db).register_user(
        email="alice@example.com",
        password="StrongPassword123!",
    )


def test_missing_user_executes_dummy_password_verification(user_db):
    with patch(
        "app.services.user_service.verify_dummy_password",
        wraps=security.verify_dummy_password,
    ) as dummy_spy:

        user = UserService(user_db).authenticate_user(
            email="unknown@example.com",
            password="SomePassword123!",
        )

    assert user is None
    dummy_spy.assert_called_once_with("SomePassword123!")


def test_wrong_password_executes_real_password_verification(
    user_db,
    registered_user,
):
    with patch(
        "app.services.user_service.verify_password",
        wraps=security.verify_password,
    ) as password_spy:

        user = UserService(user_db).authenticate_user(
            email="alice@example.com",
            password="WrongPassword123!",
        )

    assert user is None
    password_spy.assert_called_once()


def test_inactive_user_still_executes_password_verification(
    user_db,
    registered_user,
):
    registered_user.is_active = False
    user_db.commit()

    with patch(
        "app.services.user_service.verify_password",
        wraps=security.verify_password,
    ) as password_spy:

        user = UserService(user_db).authenticate_user(
            email="alice@example.com",
            password="StrongPassword123!",
        )

    assert user is None
    password_spy.assert_called_once()


def test_active_user_with_correct_password_executes_verification(
    user_db,
    registered_user,
):
    with patch(
        "app.services.user_service.verify_password",
        wraps=security.verify_password,
    ) as password_spy:

        user = UserService(user_db).authenticate_user(
            email="alice@example.com",
            password="StrongPassword123!",
        )

    assert user is not None
    assert user.id == registered_user.id
    password_spy.assert_called_once()
