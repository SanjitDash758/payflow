from sqlalchemy import func, select
from sqlalchemy.orm import Session
from app.models.transaction import Transaction


class TransactionRepository:

    def __init__(self, db: Session):
        self.db = db

    def get_next_attempt_number(self, payment_id: int) -> int:
        statement = select(
            func.max(Transaction.attempt_number)
        ).where(
            Transaction.payment_id == payment_id
        )

        last_attempt = self.db.scalar(statement)

        return (last_attempt or 0) + 1

    def create(self, transaction: Transaction):
        self.db.add(transaction)
        self.db.flush()
        return transaction
