from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from app.core.security import hash_password
from app.models.user import User
from app.repositories.user_repository import UserRepository
from app.core.security import (
    hash_password,
    verify_password,
    verify_dummy_password,
)


class UserAlreadyExistsError(Exception):
    """Raised when a user attempts to register with an existing email."""


class UserService:

    def __init__(self, db: Session):
        self.db = db
        self.user_repository = UserRepository(db)

    def register_user(
        self,
        email: str,
        password: str,
    ) -> User:

        normalized_email = email.strip().lower()

        if not normalized_email:
            raise ValueError("Email cannot be empty.")

        if not password:
            raise ValueError("Password cannot be empty.")

        existing_user = self.user_repository.get_by_email(
            normalized_email
        )

        if existing_user is not None:
            raise UserAlreadyExistsError(
                "An account with this email already exists."
            )

        password_hash = hash_password(password)

        try:
            with self.db.begin_nested():
                user = self.user_repository.create(
                    email=normalized_email,
                    password_hash=password_hash,
                )

            self.db.commit()
            return user

        except IntegrityError as exc:
            self.db.rollback()

            sqlstate = getattr(exc.orig, "sqlstate", None)

            if sqlstate == "23505":
                existing_user = self.user_repository.get_by_email(
                    normalized_email
                )

                if existing_user is not None:
                    raise UserAlreadyExistsError(
                        "An account with this email already exists."
                    ) from exc

            raise
    def authenticate_user(self, email: str, password: str) -> User | None:
        normalized_email = email.strip().lower()

        user = self.user_repository.get_by_email(normalized_email)

        if user is None:
            verify_dummy_password(password)
            return None

        password_is_valid = verify_password(
            password,
            user.password_hash,
        )

        if not password_is_valid or not user.is_active:
            return None

        return user