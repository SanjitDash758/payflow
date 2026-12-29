
import pytest

from fastapi.testclient import TestClient
from sqlalchemy import delete
from sqlalchemy.orm import sessionmaker

from app.core.database import get_db
from app.main import app
from app.models.user import User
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
def client(user_db):
    def override_get_db():
        yield user_db

    previous_override = app.dependency_overrides.get(get_db)
    app.dependency_overrides[get_db] = override_get_db

    # Do not enter TestClient as a context manager:
    # that would start the application lifespan worker.
    test_client = TestClient(app)

    try:
        yield test_client
    finally:
        test_client.close()

        if previous_override is None:
            app.dependency_overrides.pop(get_db, None)
        else:
            app.dependency_overrides[get_db] = previous_override


@pytest.fixture
def active_user(user_db):
    return UserService(user_db).register_user(
        email="alice@example.com",
        password="StrongPassword123!",
    )


def test_login_successfully(client, active_user):
    response = client.post(
        "/auth/login",
        json={
            "email": "alice@example.com",
            "password": "StrongPassword123!",
        },
    )

    assert response.status_code == 200

    data = response.json()

    assert data["id"] == active_user.id
    assert data["email"] == "alice@example.com"
    assert data["is_active"] is True

    assert "password" not in data
    assert "password_hash" not in data


def test_login_normalizes_email(client, active_user):
    response = client.post(
        "/auth/login",
        json={
            "email": "  ALICE@EXAMPLE.COM  ",
            "password": "StrongPassword123!",
        },
    )

    assert response.status_code == 200
    assert response.json()["email"] == "alice@example.com"


def test_login_rejects_wrong_password(client, active_user):
    response = client.post(
        "/auth/login",
        json={
            "email": "alice@example.com",
            "password": "WrongPassword123!",
        },
    )

    assert response.status_code == 401
    assert response.json() == {
        "detail": "Invalid email or password"
    }


def test_login_rejects_unknown_email(client):
    response = client.post(
        "/auth/login",
        json={
            "email": "unknown@example.com",
            "password": "StrongPassword123!",
        },
    )

    assert response.status_code == 401
    assert response.json() == {
        "detail": "Invalid email or password"
    }


def test_login_rejects_inactive_user(client, user_db):
    user = UserService(user_db).register_user(
        email="inactive@example.com",
        password="StrongPassword123!",
    )

    user.is_active = False
    user_db.commit()

    response = client.post(
        "/auth/login",
        json={
            "email": "inactive@example.com",
            "password": "StrongPassword123!",
        },
    )

    assert response.status_code == 401
    assert response.json() == {
        "detail": "Invalid email or password"
    }


@pytest.mark.parametrize(
    "payload",
    [
        {
            "email": "invalid-email",
            "password": "StrongPassword123!",
        },
        {
            "email": "alice@example.com",
            "password": "",
        },
    ],
)
def test_login_rejects_invalid_input(client, payload):
    response = client.post(
        "/auth/login",
        json=payload,
    )

    assert response.status_code == 422


def test_login_rejects_missing_fields(client):
    response = client.post(
        "/auth/login",
        json={},
    )

    assert response.status_code == 422
