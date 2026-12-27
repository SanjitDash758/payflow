
from typing import Any, Callable

from app.core.payment_states import PaymentStatus
from app.models.transaction import Transaction
from app.repositories.payment_repository import PaymentRepository
from app.repositories.transaction_repository import TransactionRepository
from app.services.payment_processor import PaymentProcessor
from app.services.payment_state_service import PaymentStateService


class PaymentNotFoundError(Exception):
    pass


FinalizationHook = Callable[[Any], None]


class PaymentExecutionService:

    def __init__(self, db):
        self.db = db
        self.payment_repo = PaymentRepository(db)
        self.transaction_repo = TransactionRepository(db)

    def process_payment(
        self,
        payment_id: int,
        finalization_hook: FinalizationHook | None = None,
    ):

        try:
            # PHASE 1: Claim the payment for processing.
            payment = self.payment_repo.get_by_id_for_update(
                payment_id
            )

            if payment is None:
                raise PaymentNotFoundError(
                    "Payment does not exist."
                )

            new_status = PaymentStateService.transition(
                payment.status,
                PaymentStatus.PROCESSING
            )

            self.payment_repo.update_status(
                payment,
                new_status.value
            )

            # Commit PROCESSING before external processor work.
            self.db.commit()

            # PHASE 2: Process outside the DB transaction.
            success, error_message = PaymentProcessor.process(
                payment
            )

            final_status = (
                PaymentStatus.SUCCEEDED
                if success
                else PaymentStatus.FAILED
            )

            # PHASE 3: Record the result.
            payment = self.payment_repo.get_by_id_for_update(
                payment_id
            )

            if payment is None:
                raise PaymentNotFoundError(
                    "Payment disappeared during processing."
                )

            new_status = PaymentStateService.transition(
                payment.status,
                final_status
            )

            attempt_number = (
                self.transaction_repo.get_next_attempt_number(
                    payment_id
                )
            )

            transaction = Transaction(
                payment_id=payment_id,
                attempt_number=attempt_number,
                result=final_status.value,
                error_message=error_message,
            )

            self.transaction_repo.create(transaction)

            self.payment_repo.update_status(
                payment,
                new_status.value
            )

            # Insert related Outbox event before the final commit.
            if finalization_hook is not None:
                finalization_hook(payment)

            # Payment result, transaction, and Outbox event
            # commit atomically.
            self.db.commit()
            self.db.refresh(payment)

            return payment

        except Exception:
            self.db.rollback()
            raise
