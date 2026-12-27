
from uuid import uuid4

from sqlalchemy.orm import Session

from app.repositories.outbox_repository import OutboxRepository
from app.services.payment_execution_service import (
    PaymentExecutionService,
)


class PaymentWorkflow:

    def __init__(self, db: Session):
        self.db = db

        self.payment_execution_service = (
            PaymentExecutionService(db)
        )

        self.outbox_repo = OutboxRepository(db)

    def execute(self, payment_id: int):
        """
        Coordinates payment execution and event creation.
        """

        def create_payment_event(payment):
            self.outbox_repo.create_event(
                event_id=str(uuid4()),
                event_type="payment.processed",
                aggregate_id=payment.id,
                payload={
                    "payment_id": payment.id,
                    "status": payment.status,
                },
            )

        result = self.payment_execution_service.process_payment(
            payment_id,
            finalization_hook=create_payment_event,
        )

        return {
            "payment_id": result.id,
            "status": result.status,
            "message": "Payment workflow completed.",
        }
