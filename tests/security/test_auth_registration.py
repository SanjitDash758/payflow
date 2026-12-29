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

    try:
        # Do not use TestClient as a context manager here.
        # That would start the application's lifespan worker.
        with TestClient(app) as test_client:
            yield test_client
    finally:
        if previous_override is None:
            app.dependency_overrides.pop(get_db, None)
        else:
            app.dependency_overrides[get_db] = previous_override


def test_register_user_successfully(client):
    response = client.post(
        "/auth/register",
        json={
            "email": "alice@example.com",
            "password": "StrongPassword123!",
        },
    )

    assert response.status_code == 201

    data = response.json()

    assert data["id"] is not None
    assert data["email"] == "alice@example.com"
    assert data["is_active"] is True
    assert "created_at" in data

    assert "password" not in data
    assert "password_hash" not in data


def test_register_user_rejects_duplicate_email(
    client,
    user_db,
):
    service = UserService(user_db)

    service.register_user(
        email="alice@example.com",
        password="StrongPassword123!",
    )

    response = client.post(
        "/auth/register",
        json={
            "email": "alice@example.com",
            "password": "AnotherPassword123!",
        },
    )

    assert response.status_code == 409
    assert response.json()["detail"] == (
        "An account with this email already exists."
    )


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
def test_register_user_rejects_invalid_input(
    client,
    payload,
):
    response = client.post(
        "/auth/register",
        json=payload,
    )

    assert response.status_code == 422


def test_register_user_rejects_missing_fields(client):
    response = client.post(
        "/auth/register",
        json={},
    )

    assert response.status_code == 422


def test_register_user_normalizes_email(client):
    response = client.post(
        "/auth/register",
        json={
            "email": "ALICE@example.com",
            "password": "StrongPassword123!",
        },
    )

    assert response.status_code == 201
    assert response.json()["email"] == "alice@example.com"
