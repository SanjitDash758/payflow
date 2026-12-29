import pytest
from sqlalchemy import select
from sqlalchemy.orm import sessionmaker
from app.models.user import User
from app.repositories.user_repository import UserRepository


@pytest.fixture
def user_db(test_db_engine):
    SessionFactory = sessionmaker(
        bind=test_db_engine,
        expire_on_commit=False,
    )

    with SessionFactory() as db:
        try:
            yield db
        finally:
            db.rollback()


def test_create_user(user_db):
    repository = UserRepository(user_db)

    user = repository.create(
        email="alice@example.com",
        password_hash="test-password-hash",
    )

    assert user.id is not None
    assert user.email == "alice@example.com"
    assert user.password_hash == "test-password-hash"
    assert user.is_active is True


def test_get_user_by_id(user_db):
    repository = UserRepository(user_db)

    created_user = repository.create(
        email="bob@example.com",
        password_hash="test-password-hash",
    )

    user = repository.get_by_id(created_user.id)

    assert user is not None
    assert user.id == created_user.id


def test_get_user_by_email(user_db):
    repository = UserRepository(user_db)

    repository.create(
        email="charlie@example.com",
        password_hash="test-password-hash",
    )

    user = repository.get_by_email("charlie@example.com")

    assert user is not None
    assert user.email == "charlie@example.com"


def test_get_by_email_normalizes_input(user_db):
    repository = UserRepository(user_db)

    repository.create(
        email="alice@example.com",
        password_hash="test-password-hash",
    )

    user = repository.get_by_email("  ALICE@EXAMPLE.COM  ")

    assert user is not None
    assert user.email == "alice@example.com"


def test_get_nonexistent_user(user_db):
    repository = UserRepository(user_db)

    assert repository.get_by_id(999999) is None
    assert repository.get_by_email("missing@example.com") is None


def test_repository_does_not_commit(user_db):
    repository = UserRepository(user_db)

    repository.create(
        email="uncommitted@example.com",
        password_hash="test-password-hash",
    )

    assert user_db.in_transaction()

    user_db.rollback()

    statement = select(User).where(
        User.email == "uncommitted@example.com"
    )

    assert user_db.scalars(statement).first() is None
