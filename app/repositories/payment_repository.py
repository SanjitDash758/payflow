from sqlalchemy.orm import Session
from sqlalchemy import select
from app.models.payment import Payment


class PaymentRepository:

    def __init__(self, db: Session):
        self.db = db

    def create(self, payment: Payment):

        self.db.add(payment)

        self.db.flush()

        return payment

    def get_by_id(self, payment_id: int):

        return (
            self.db.query(Payment)
            .filter(Payment.id == payment_id)
            .first()
        )

    def get_by_idempotency_key(self, key: str):

        return (
            self.db.query(Payment)
            .filter(
                Payment.idempotency_key == key
            )
            .first()
        )

    def update_status(
        self,
        payment: Payment,
        new_status: str
    ):

        payment.status = new_status

        self.db.flush()

        return payment
    def get_by_id_for_update(self, payment_id: int):
        statement = (
        select(Payment)
        .where(Payment.id == payment_id)
        .with_for_update()
    )
        return self.db.scalars(statement).first()