from sqlalchemy.orm import Session
from app.repositories.job_repository import JobRepository
from app.services.payment_service import PaymentService
from app.schemas.payment import PaymentCreate


class PaymentIntakeWorkflow:
    def __init__(self, db: Session):
        self.db = db

        self.payment_service = PaymentService(db)
        self.job_repository = JobRepository(db)

    def execute(
        self,
        payload: PaymentCreate,
        idempotency_key: str,
    ):
        try:
            payment, created = (
                self.payment_service.create_payment(
                    payload=payload,
                    idempotency_key=idempotency_key,
                )
            )

            if created:
                self.job_repository.create(
                    job_type="PROCESS_PAYMENT",
                    payload={
                        "payment_id": payment.id,
                    },
                )

            # Payment and job are committed together.
            self.db.commit()

            self.db.refresh(payment)

            return payment

        except Exception:
            self.db.rollback()
            raise
