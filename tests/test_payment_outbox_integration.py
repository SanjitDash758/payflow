import os
import pytest
from sqlalchemy import create_engine, delete, select, func
from sqlalchemy.orm import sessionmaker
from app.core.database import Base
from app.models.customer import Customer
from app.models.payment import Payment
from app.models.transaction import Transaction
from app.models.outbox_event import OutboxEvent
from app.services.payment_processor import PaymentProcessor
from app.workflows.payment_workflow import PaymentWorkflow


@pytest.fixture
def integration_database():
    database_url = os.getenv("PAYFLOW_TEST_DATABASE_URL")

    if not database_url:
        pytest.fail(
            "Set PAYFLOW_TEST_DATABASE_URL to a dedicated PostgreSQL test database."
        )

    if not database_url.startswith(
        ("postgresql://", "postgresql+psycopg://")
    ):
        pytest.fail("Integration tests require PostgreSQL.")

    engine = create_engine(database_url)

    # Importing the models above registers them with Base.metadata.
    Base.metadata.create_all(engine)

    SessionFactory = sessionmaker(
        bind=engine,
        expire_on_commit=False,
    )

    def clean_database():
        # Delete in foreign-key dependency order.
        with engine.begin() as connection:
            connection.execute(delete(OutboxEvent))
            connection.execute(delete(Transaction))
            connection.execute(delete(Payment))
            connection.execute(delete(Customer))

    clean_database()

    yield SessionFactory

    clean_database()
    engine.dispose()


def test_payment_workflow_creates_outbox_event_atomically(
    integration_database,
    monkeypatch,
):
    # Keep the test independent of processor behavior.
    monkeypatch.setattr(
        PaymentProcessor,
        "process",
        staticmethod(lambda payment: (True, None)),
    )

    with integration_database() as db:
        customer = Customer(
            name="Integration Test Customer",
            email="integration-test@example.com",
        )

        db.add(customer)
        db.flush()

        payment = Payment(
            customer_id=customer.id,
            amount="250.00",
            currency="USD",
            status="PENDING",
            idempotency_key="integration-payment-001",
        )

        db.add(payment)
        db.commit()

        payment_id = payment.id

        workflow = PaymentWorkflow(db)
        result = workflow.execute(payment_id)

        assert result["status"] == "SUCCEEDED"

    # Verify persisted results using a fresh database session.
    with integration_database() as db:
        persisted_payment = db.get(Payment, payment_id)

        assert persisted_payment is not None
        assert persisted_payment.status == "SUCCEEDED"

        transactions = db.scalars(
            select(Transaction).where(
                Transaction.payment_id == payment_id
            )
        ).all()

        assert len(transactions) == 1
        assert transactions[0].result == "SUCCEEDED"
        assert transactions[0].attempt_number == 1

        events = db.scalars(
            select(OutboxEvent).where(
                OutboxEvent.aggregate_id == payment_id
            )
        ).all()

        assert len(events) == 1

        event = events[0]

        assert event.event_type == "payment.processed"
        assert event.status == "PENDING"
        assert event.payload == {
            "payment_id": payment_id,
            "status": "SUCCEEDED",
        }
        assert event.event_id
