from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.exceptions import (
    CustomerNotFoundError,
    IdempotencyConflictError,
)
from app.models.payment import Payment
from app.repositories.customer_repository import CustomerRepository
from app.repositories.payment_repository import PaymentRepository
from app.schemas.payment import PaymentCreate


class PaymentService:
    def __init__(self, db: Session):
        self.db = db
        self.customer_repo = CustomerRepository(db)
        self.payment_repo = PaymentRepository(db)

    def create_payment(
        self,
        payload: PaymentCreate,
        idempotency_key: str,
    ) -> tuple[Payment, bool]:

        customer = self.customer_repo.get_by_id(
            payload.customer_id
        )

        if customer is None:
            raise CustomerNotFoundError(
                "Customer does not exist."
            )

        existing = self.payment_repo.get_by_idempotency_key(
            idempotency_key
        )

        if existing:
            same_request = (
                existing.customer_id == payload.customer_id
                and existing.amount == payload.amount
                and existing.currency == payload.currency
            )

            if same_request:
                return existing, False

            raise IdempotencyConflictError(
                "This idempotency key was used for "
                "a different payment request."
            )

        payment = Payment(
            customer_id=payload.customer_id,
            amount=payload.amount,
            currency=payload.currency,
            status="PENDING",
            idempotency_key=idempotency_key,
        )

        try:
            # Use a savepoint to handle a concurrent unique-key
            # conflict without rolling back the outer transaction.
            with self.db.begin_nested():
                self.payment_repo.create(payment)

        except IntegrityError:
            existing = self.payment_repo.get_by_idempotency_key(
                idempotency_key
            )

            if existing:
                same_request = (
                    existing.customer_id == payload.customer_id
                    and existing.amount == payload.amount
                    and existing.currency == payload.currency
                )

                if same_request:
                    return existing, False

                raise IdempotencyConflictError(
                    "This idempotency key conflicts with "
                    "an existing payment."
                )

            # It wasn't an idempotency conflict.
            raise

        return payment, True
