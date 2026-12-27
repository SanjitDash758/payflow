import os
import pytest
from sqlalchemy import (
    Column,
    Integer,
    MetaData,
    String,
    Table,
    create_engine,
    delete,
    func,
    insert,
    select,
)
from datetime import datetime, timedelta, timezone
from sqlalchemy import update
from sqlalchemy.orm import sessionmaker
from app.core.database import Base
from app.models.customer import Customer
from app.models.payment import Payment
from app.models.transaction import Transaction
from app.models.outbox_event import OutboxEvent
from app.models.processed_event import ProcessedEvent
from app.services.payment_processor import PaymentProcessor
from app.workflows.payment_workflow import PaymentWorkflow
from app.workers.outbox_worker import OutboxWorker
from app.consumers.event_consumer import EventConsumer
from app.repositories.outbox_repository import OutboxRepository
from app.workers.outbox_maintenance_worker import OutboxMaintenanceWorker


# Test-only table representing a committed business effect.
effect_metadata = MetaData()

integration_effects = Table(
    "integration_event_effects",
    effect_metadata,
    Column("id", Integer, primary_key=True),
    Column("payment_id", Integer, nullable=False),
    Column("status", String(20), nullable=False),
)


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

    Base.metadata.create_all(engine)
    effect_metadata.create_all(engine)

    SessionFactory = sessionmaker(
        bind=engine,
        expire_on_commit=False,
    )

    def clean_database():

        with engine.begin() as connection:

            connection.execute(delete(integration_effects))
            connection.execute(delete(ProcessedEvent))
            connection.execute(delete(OutboxEvent))
            connection.execute(delete(Transaction))
            connection.execute(delete(Payment))
            connection.execute(delete(Customer))

    clean_database()

    yield SessionFactory

    clean_database()

    effect_metadata.drop_all(engine)
    engine.dispose()


def test_outbox_worker_delivers_event_to_consumer(
    integration_database,
    monkeypatch,
):

    # Keep payment processing deterministic.
    monkeypatch.setattr(
        PaymentProcessor,
        "process",
        staticmethod(lambda payment: (True, None)),
    )

    # PHASE 1: Create and finalize a payment.
    with integration_database() as db:

        customer = Customer(
            name="Outbox Integration Customer",
            email="outbox-integration@example.com",
        )

        db.add(customer)
        db.flush()

        payment = Payment(
            customer_id=customer.id,
            amount="250.00",
            currency="USD",
            status="PENDING",
            idempotency_key="outbox-integration-payment-001",
        )

        db.add(payment)
        db.commit()

        payment_id = payment.id

        workflow = PaymentWorkflow(db)
        result = workflow.execute(payment_id)

        assert result["status"] == "SUCCEEDED"

    # PHASE 2: Define the consumer's business effect.
    def handle_payment_processed(db, payload):

        db.execute(
            insert(integration_effects).values(
                payment_id=payload["payment_id"],
                status=payload["status"],
            )
        )

    consumer = EventConsumer(
        consumer_name="payment-notification-consumer",
        handlers={
            "payment.processed": handle_payment_processed,
        },
        session_factory=integration_database,
    )

    # PHASE 3: Simulate a publisher delivering to the consumer.
    class FakePublisher:

        def __init__(self, event_consumer):
            self.event_consumer = event_consumer
            self.deliveries = []

        def publish(self, event_id, event_type, payload):

            self.deliveries.append(
                {
                    "event_id": event_id,
                    "event_type": event_type,
                    "payload": payload,
                }
            )

            # Return only after the consumer commits successfully.
            self.event_consumer.consume(
                event_id=event_id,
                event_type=event_type,
                payload=payload,
            )

    publisher = FakePublisher(consumer)

    # PHASE 4: Let the Outbox Worker process the event.
    worker = OutboxWorker(
        publisher=publisher,
        session_factory=integration_database,
    )

    assert worker.process_one_event() is True

    assert len(publisher.deliveries) == 1

    delivered_event = publisher.deliveries[0]

    event_id = delivered_event["event_id"]
    event_type = delivered_event["event_type"]
    payload = delivered_event["payload"]

    # PHASE 5: Redeliver the same event deliberately.
    duplicate_result = consumer.consume(
        event_id=event_id,
        event_type=event_type,
        payload=payload,
    )

    assert duplicate_result is False

    # PHASE 6: Verify the complete persisted state.
    with integration_database() as db:

        outbox_event = db.scalar(
            select(OutboxEvent).where(
                OutboxEvent.event_id == event_id
            )
        )

        assert outbox_event is not None
        assert outbox_event.status == "PUBLISHED"
        assert outbox_event.attempts == 1
        assert outbox_event.published_at is not None

        processed_count = db.scalar(
            select(func.count())
            .select_from(ProcessedEvent)
            .where(
                ProcessedEvent.consumer_name
                == "payment-notification-consumer",
                ProcessedEvent.event_id == event_id,
            )
        )

        assert processed_count == 1

        effect_count = db.scalar(
            select(func.count()).select_from(integration_effects)
        )

        assert effect_count == 1

        effect = db.execute(
            select(integration_effects)
        ).mappings().one()

        assert effect["payment_id"] == payment_id
        assert effect["status"] == "SUCCEEDED"

        persisted_payment = db.get(Payment, payment_id)

        assert persisted_payment.status == "SUCCEEDED"

    print("Outbox-to-consumer integration test passed.")
    print("Outbox status: PUBLISHED")
    print("Consumer processed event once.")
    print("Duplicate delivery safely ignored.")
    print("Business effect created exactly once.")

def test_outbox_retry_after_acknowledgment_loss(
    integration_database,
    monkeypatch,
):

    monkeypatch.setattr(
        PaymentProcessor,
        "process",
        staticmethod(lambda payment: (True, None)),
    )

    # PHASE 1: Create a successfully processed payment.
    with integration_database() as db:

        customer = Customer(
            name="Acknowledgment Loss Customer",
            email="ack-loss@example.com",
        )

        db.add(customer)
        db.flush()

        payment = Payment(
            customer_id=customer.id,
            amount="350.00",
            currency="USD",
            status="PENDING",
            idempotency_key="ack-loss-payment-001",
        )

        db.add(payment)
        db.commit()

        payment_id = payment.id

        workflow = PaymentWorkflow(db)
        result = workflow.execute(payment_id)

        assert result["status"] == "SUCCEEDED"

    # PHASE 2: Define the consumer's business effect.
    def handle_payment_processed(db, payload):

        db.execute(
            insert(integration_effects).values(
                payment_id=payload["payment_id"],
                status=payload["status"],
            )
        )

    consumer = EventConsumer(
        consumer_name="ack-loss-consumer",
        handlers={
            "payment.processed": handle_payment_processed,
        },
        session_factory=integration_database,
    )

    # PHASE 3: Simulate acknowledgment loss.
    class AcknowledgmentLossPublisher:

        def __init__(self, event_consumer):
            self.event_consumer = event_consumer
            self.delivery_count = 0

        def publish(self, event_id, event_type, payload):

            self.delivery_count += 1

            # Consumer commits the business effect.
            self.event_consumer.consume(
                event_id=event_id,
                event_type=event_type,
                payload=payload,
            )

            # First delivery: simulate lost acknowledgment.
            if self.delivery_count == 1:
                raise ConnectionError(
                    "Simulated acknowledgment loss after consumer commit."
                )

    publisher = AcknowledgmentLossPublisher(consumer)

    worker = OutboxWorker(
        publisher=publisher,
        session_factory=integration_database,
    )

    # First attempt: consumer commits, publisher reports failure.
    assert worker.process_one_event() is True

    # Verify the first attempt was scheduled for retry.
    with integration_database() as db:

        event = db.scalar(
            select(OutboxEvent).where(
                OutboxEvent.aggregate_id == payment_id
            )
        )

        assert event.status == "PENDING"
        assert event.attempts == 1

    # PHASE 4: Make the event eligible for retry immediately.
    with integration_database() as db:

        db.execute(
            update(OutboxEvent)
            .where(OutboxEvent.aggregate_id == payment_id)
            .values(
                available_at=(
                    datetime.now(timezone.utc) - timedelta(seconds=1)
                )
            )
        )

        db.commit()

    # Second attempt: consumer recognizes duplicate and ignores it.
    assert worker.process_one_event() is True

    # PHASE 5: Verify final state.
    with integration_database() as db:

        event = db.scalar(
            select(OutboxEvent).where(
                OutboxEvent.aggregate_id == payment_id
            )
        )

        assert event.status == "PUBLISHED"
        assert event.attempts == 2
        assert event.published_at is not None

        processed_count = db.scalar(
            select(func.count())
            .select_from(ProcessedEvent)
            .where(
                ProcessedEvent.consumer_name == "ack-loss-consumer",
                ProcessedEvent.event_id == event.event_id,
            )
        )

        assert processed_count == 1

        effect_count = db.scalar(
            select(func.count()).select_from(integration_effects)
        )

        assert effect_count == 1

    assert publisher.delivery_count == 2

    print("Acknowledgment-loss recovery test passed.")
    print("Publication attempts: 2")
    print("Consumer processed the event once.")
    print("Duplicate delivery safely ignored.")
    print("Final Outbox status: PUBLISHED")



def test_expired_outbox_lease_recovery_rejects_stale_worker(
    integration_database,
    monkeypatch,
):
    # Keep payment processing deterministic.
    monkeypatch.setattr(
        PaymentProcessor,
        "process",
        staticmethod(lambda payment: (True, None)),
    )

    # PHASE 1: Create a payment and its Outbox event.
    with integration_database() as db:
        customer = Customer(
            name="Stale Worker Test Customer",
            email="stale-worker@example.com",
        )

        db.add(customer)
        db.flush()

        payment = Payment(
            customer_id=customer.id,
            amount="450.00",
            currency="USD",
            status="PENDING",
            idempotency_key="stale-worker-payment-001",
        )

        db.add(payment)
        db.commit()

        payment_id = payment.id

        workflow = PaymentWorkflow(db)
        result = workflow.execute(payment_id)

        assert result["status"] == "SUCCEEDED"

    # Retrieve the generated event ID.
    with integration_database() as db:
        event = db.scalar(
            select(OutboxEvent).where(
                OutboxEvent.aggregate_id == payment_id
            )
        )

        assert event is not None
        event_id = event.event_id

    # PHASE 2: Worker A claims the event.
    with integration_database() as db:
        repo = OutboxRepository(db)

        claimed_events = repo.claim_events(
            worker_id="worker-A",
            batch_size=1,
            lease_seconds=60,
        )

        assert len(claimed_events) == 1

        worker_a_token = claimed_events[0].fencing_token

        assert worker_a_token == 1
        assert claimed_events[0].status == "PROCESSING"
        assert claimed_events[0].locked_by == "worker-A"

        db.commit()

    # PHASE 3: Simulate Worker A crashing and its lease expiring.
    with integration_database() as db:
        db.execute(
            update(OutboxEvent)
            .where(OutboxEvent.event_id == event_id)
            .values(
                lease_expires_at=(
                    datetime.now(timezone.utc)
                    - timedelta(seconds=10)
                )
            )
        )

        db.commit()

    # PHASE 4: Worker B recovers and claims the same event.
    with integration_database() as db:
        repo = OutboxRepository(db)

        claimed_events = repo.claim_events(
            worker_id="worker-B",
            batch_size=1,
            lease_seconds=60,
        )

        assert len(claimed_events) == 1

        worker_b_token = claimed_events[0].fencing_token

        assert worker_b_token == 2
        assert claimed_events[0].status == "PROCESSING"
        assert claimed_events[0].locked_by == "worker-B"

        db.commit()

    # PHASE 5: Worker A unexpectedly wakes up.
    # Its old ownership must be rejected.
    with integration_database() as db:
        repo = OutboxRepository(db)

        stale_update = repo.mark_published(
            event_id=event_id,
            worker_id="worker-A",
            fencing_token=worker_a_token,
        )

        assert stale_update is False

        db.rollback()

    # PHASE 6: Worker B finalizes successfully.
    with integration_database() as db:
        repo = OutboxRepository(db)

        successful_update = repo.mark_published(
            event_id=event_id,
            worker_id="worker-B",
            fencing_token=worker_b_token,
        )

        assert successful_update is True

        db.commit()

    # PHASE 7: Verify the final persisted state.
    with integration_database() as db:
        event = db.scalar(
            select(OutboxEvent).where(
                OutboxEvent.event_id == event_id
            )
        )

        assert event.status == "PUBLISHED"
        assert event.attempts == 2
        assert event.fencing_token == 2
        assert event.published_at is not None

        assert event.locked_by is None
        assert event.lease_expires_at is None

    print("Outbox stale-worker recovery test passed.")
    print("Worker A fencing token: 1")
    print("Worker B fencing token: 2")
    print("Worker A stale finalization rejected.")
    print("Worker B successfully published the event.")
    print("Final Outbox status: PUBLISHED")



def test_outbox_event_becomes_failed_after_maximum_attempts(
    integration_database,
    monkeypatch,
):
    # Keep payment creation deterministic.
    monkeypatch.setattr(
        PaymentProcessor,
        "process",
        staticmethod(lambda payment: (True, None)),
    )

    # Simulate a broker that always fails.
    class AlwaysFailingPublisher:
        def publish(self, event_id, event_type, payload):
            raise ConnectionError(
                "Simulated broker publication failure."
            )

    # PHASE 1: Create a payment and its Outbox event.
    with integration_database() as db:
        customer = Customer(
            name="Max Retry Test Customer",
            email="max-retry@example.com",
        )
        db.add(customer)
        db.flush()

        payment = Payment(
            customer_id=customer.id,
            amount="450.00",
            currency="USD",
            status="PENDING",
            idempotency_key="max-retry-payment-001",
        )
        db.add(payment)
        db.commit()

        payment_id = payment.id

        workflow = PaymentWorkflow(db)
        result = workflow.execute(payment_id)

        assert result["status"] == "SUCCEEDED"

    # PHASE 2: Set the maximum attempts to 1.
    # This lets us test exhaustion without waiting through five retries.
    with integration_database() as db:
        event = db.scalar(
            select(OutboxEvent).where(
                OutboxEvent.aggregate_id == payment_id
            )
        )
        assert event is not None

        event_id = event.event_id

        db.execute(
            update(OutboxEvent)
            .where(OutboxEvent.event_id == event_id)
            .values(max_attempts=1)
        )
        db.commit()

    # PHASE 3: Run the worker.
    # It claims the event once, then publication fails.
    worker = OutboxWorker(
        publisher=AlwaysFailingPublisher(),
        session_factory=integration_database,
    )

    processed = worker.process_one_event()

    assert processed is True

    # PHASE 4: Verify the event reached FAILED.
    with integration_database() as db:
        event = db.scalar(
            select(OutboxEvent).where(
                OutboxEvent.event_id == event_id
            )
        )

        assert event is not None
        assert event.status == "FAILED"
        assert event.attempts == 1
        assert event.max_attempts == 1
        assert event.fencing_token == 1

        assert event.locked_by is None
        assert event.lease_expires_at is None

        assert event.last_error is not None
        assert (
            "Simulated broker publication failure."
            in event.last_error
        )

        assert event.published_at is None

    # PHASE 5: Verify another worker cannot claim this event.
    with integration_database() as db:
        repo = OutboxRepository(db)

        claimed_events = repo.claim_events(
            worker_id="worker-after-exhaustion",
            batch_size=1,
        )

        assert claimed_events == []

        db.rollback()

    print("Outbox maximum-retry exhaustion test passed.")
    print("Maximum attempts: 1")
    print("Actual attempts: 1")
    print("Final status: FAILED")
    print("Ownership and lease cleared.")
    print("Failure reason preserved.")
    print("Event cannot be claimed again.")


def test_exhausted_outbox_lease_is_finalized_as_failed(
    integration_database,
    monkeypatch,
):
    # Keep payment creation deterministic.
    monkeypatch.setattr(
        PaymentProcessor,
        "process",
        staticmethod(lambda payment: (True, None)),
    )

    # PHASE 1: Create a payment and its Outbox event.
    with integration_database() as db:
        customer = Customer(
            name="Expired Outbox Test Customer",
            email="expired-outbox@example.com",
        )
        db.add(customer)
        db.flush()

        payment = Payment(
            customer_id=customer.id,
            amount="450.00",
            currency="USD",
            status="PENDING",
            idempotency_key="expired-outbox-payment-001",
        )
        db.add(payment)
        db.commit()

        payment_id = payment.id

        workflow = PaymentWorkflow(db)
        result = workflow.execute(payment_id)

        assert result["status"] == "SUCCEEDED"

    # PHASE 2: Set max_attempts to 1.
    with integration_database() as db:
        event = db.scalar(
            select(OutboxEvent).where(
                OutboxEvent.aggregate_id == payment_id
            )
        )
        assert event is not None

        event_id = event.event_id

        db.execute(
            update(OutboxEvent)
            .where(OutboxEvent.event_id == event_id)
            .values(max_attempts=1)
        )
        db.commit()

    # PHASE 3: Worker A claims its final permitted attempt.
    with integration_database() as db:
        repo = OutboxRepository(db)

        claimed_events = repo.claim_events(
            worker_id="worker-A",
            batch_size=1,
            lease_seconds=60,
        )

        assert len(claimed_events) == 1

        event = claimed_events[0]

        assert event.status == "PROCESSING"
        assert event.attempts == 1
        assert event.max_attempts == 1
        assert event.locked_by == "worker-A"
        assert event.fencing_token == 1

        db.commit()

    # PHASE 4: Simulate Worker A crashing.
    # Its lease expires, but no worker finalizes the event.
    with integration_database() as db:
        db.execute(
            update(OutboxEvent)
            .where(OutboxEvent.event_id == event_id)
            .values(
                lease_expires_at=(
                    datetime.now(timezone.utc)
                    - timedelta(seconds=10)
                )
            )
        )
        db.commit()

    # PHASE 5: Maintenance finalizes exhausted events.
    with integration_database() as db:
        repo = OutboxRepository(db)

        finalized_count = repo.fail_exhausted_events()

        assert finalized_count == 1

        db.commit()

    # PHASE 6: Verify persisted state.
    with integration_database() as db:
        event = db.scalar(
            select(OutboxEvent).where(
                OutboxEvent.event_id == event_id
            )
        )

        assert event is not None
        assert event.status == "FAILED"
        assert event.attempts == 1
        assert event.max_attempts == 1
        assert event.fencing_token == 1

        assert event.locked_by is None
        assert event.lease_expires_at is None

        assert (
            event.last_error
            == "Maximum attempts exhausted after lease expiration."
        )

        assert event.published_at is None

    # PHASE 7: Verify another worker cannot reclaim the event.
    with integration_database() as db:
        repo = OutboxRepository(db)

        claimed_events = repo.claim_events(
            worker_id="worker-B",
            batch_size=1,
        )

        assert claimed_events == []

        db.rollback()

    print("Exhausted Outbox lease recovery test passed.")
    print("Worker A crashed after its final permitted claim.")
    print("Expired lease detected by maintenance.")
    print("Final status: FAILED")
    print("Ownership and lease cleared.")
    print("Another worker cannot reclaim the event.")



def test_outbox_maintenance_worker_finalizes_exhausted_event(
    integration_database,
    monkeypatch,
):
    # Keep payment processing deterministic.
    monkeypatch.setattr(
        PaymentProcessor,
        "process",
        staticmethod(lambda payment: (True, None)),
    )

    # PHASE 1: Create a payment and its Outbox event.
    with integration_database() as db:
        customer = Customer(
            name="Maintenance Worker Test Customer",
            email="maintenance-worker@example.com",
        )
        db.add(customer)
        db.flush()

        payment = Payment(
            customer_id=customer.id,
            amount="450.00",
            currency="USD",
            status="PENDING",
            idempotency_key="maintenance-worker-payment-001",
        )
        db.add(payment)
        db.commit()

        payment_id = payment.id

        workflow = PaymentWorkflow(db)
        result = workflow.execute(payment_id)

        assert result["status"] == "SUCCEEDED"

    # PHASE 2: Set maximum attempts to 1.
    with integration_database() as db:
        event = db.scalar(
            select(OutboxEvent).where(
                OutboxEvent.aggregate_id == payment_id
            )
        )
        assert event is not None

        event_id = event.event_id

        db.execute(
            update(OutboxEvent)
            .where(OutboxEvent.event_id == event_id)
            .values(max_attempts=1)
        )
        db.commit()

    # PHASE 3: Simulate Worker A claiming its final attempt.
    with integration_database() as db:
        repo = OutboxRepository(db)

        claimed_events = repo.claim_events(
            worker_id="maintenance-test-worker-A",
            batch_size=1,
            lease_seconds=60,
        )

        assert len(claimed_events) == 1
        assert claimed_events[0].attempts == 1
        assert claimed_events[0].status == "PROCESSING"

        db.commit()

    # PHASE 4: Simulate the worker crashing and its lease expiring.
    with integration_database() as db:
        db.execute(
            update(OutboxEvent)
            .where(OutboxEvent.event_id == event_id)
            .values(
                lease_expires_at=(
                    datetime.now(timezone.utc)
                    - timedelta(seconds=10)
                )
            )
        )
        db.commit()

    # PHASE 5: Execute the maintenance worker.
    maintenance_worker = OutboxMaintenanceWorker(
        session_factory=integration_database,
    )

    finalized_count = maintenance_worker.process_once()

    assert finalized_count == 1

    # PHASE 6: Verify committed database state.
    with integration_database() as db:
        event = db.scalar(
            select(OutboxEvent).where(
                OutboxEvent.event_id == event_id
            )
        )

        assert event.status == "FAILED"
        assert event.attempts == 1
        assert event.max_attempts == 1

        assert event.locked_by is None
        assert event.lease_expires_at is None

        assert event.last_error is not None
        assert event.published_at is None

    print("Outbox maintenance worker test passed.")
    print("Finalized events: 1")
    print("Final status: FAILED")
    print("Database transaction committed successfully.")



def test_outbox_maintenance_worker_returns_zero_when_no_events_need_finalization(
    integration_database,
):
    maintenance_worker = OutboxMaintenanceWorker(
        session_factory=integration_database,
    )

    finalized_count = maintenance_worker.process_once()

    assert finalized_count == 0

    print("Outbox maintenance idle test passed.")
    print("Finalized events: 0")
    print("No exception raised.")




def test_outbox_maintenance_worker_rolls_back_on_database_failure(
    integration_database,
    monkeypatch,
):
    from sqlalchemy.orm import Session
    from app.repositories.outbox_repository import OutboxRepository

    rollback_calls = []

    original_rollback = Session.rollback

    def tracking_rollback(self):
        rollback_calls.append(True)
        return original_rollback(self)

    def simulate_database_failure(self):
        raise RuntimeError("Simulated database failure.")

    monkeypatch.setattr(Session, "rollback", tracking_rollback)
    monkeypatch.setattr(
        OutboxRepository,
        "fail_exhausted_events",
        simulate_database_failure,
    )

    maintenance_worker = OutboxMaintenanceWorker(
        session_factory=integration_database,
    )

    with pytest.raises(
        RuntimeError,
        match="Simulated database failure.",
    ):
        maintenance_worker.process_once()

    assert len(rollback_calls) == 1

    print("Outbox maintenance rollback verification passed.")
    print("Database exception propagated.")
    print("Rollback explicitly verified.")



def test_outbox_maintenance_worker_stops_after_active_cycle(
    integration_database,
):
    import threading

    maintenance_worker = OutboxMaintenanceWorker(
        session_factory=integration_database,
        poll_interval_seconds=30,
    )

    cycle_started = threading.Event()
    allow_cycle_to_finish = threading.Event()
    completed_cycles = []

    def controlled_process_once():
        completed_cycles.append(1)
        cycle_started.set()

        # Simulate an active maintenance operation.
        allow_cycle_to_finish.wait(timeout=5)

        return 0

    maintenance_worker.process_once = controlled_process_once

    worker_thread = threading.Thread(
        target=maintenance_worker.run_forever,
        daemon=True,
    )

    worker_thread.start()

    # Wait until the first cycle begins.
    assert cycle_started.wait(timeout=5)

    # Request shutdown while the cycle is active.
    maintenance_worker.stop()

    # Allow the active cycle to finish.
    allow_cycle_to_finish.set()

    worker_thread.join(timeout=5)

    assert not worker_thread.is_alive()
    assert len(completed_cycles) == 1

    print("Outbox maintenance graceful shutdown test passed.")
    print("Active cycle completed.")
    print("Shutdown request respected.")
    print("No additional cycle started.")


def test_outbox_maintenance_worker_rejects_invalid_poll_intervals(
    integration_database,
):
    # Constructor validation.
    with pytest.raises(
        ValueError,
        match="poll_interval_seconds must be greater than zero.",
    ):
        OutboxMaintenanceWorker(
            session_factory=integration_database,
            poll_interval_seconds=0,
        )

    with pytest.raises(
        ValueError,
        match="poll_interval_seconds must be greater than zero.",
    ):
        OutboxMaintenanceWorker(
            session_factory=integration_database,
            poll_interval_seconds=-5,
        )

    # Runtime override validation.
    worker = OutboxMaintenanceWorker(
        session_factory=integration_database,
        poll_interval_seconds=30,
    )

    with pytest.raises(
        ValueError,
        match="poll_interval_seconds must be greater than zero.",
    ):
        worker.run_forever(poll_interval_seconds=0)

    print("Outbox maintenance interval validation test passed.")
    print("Zero interval rejected.")
    print("Negative interval rejected.")
    print("Invalid runtime override rejected.")


def test_concurrent_maintenance_workers_finalize_event_once(
    integration_database,
    monkeypatch,
):
    import threading
    from concurrent.futures import ThreadPoolExecutor

    # Keep payment processing deterministic.
    monkeypatch.setattr(
        PaymentProcessor,
        "process",
        staticmethod(lambda payment: (True, None)),
    )

    # PHASE 1: Create a payment and its Outbox event.
    with integration_database() as db:
        customer = Customer(
            name="Concurrent Maintenance Test Customer",
            email="concurrent-maintenance@example.com",
        )
        db.add(customer)
        db.flush()

        payment = Payment(
            customer_id=customer.id,
            amount="450.00",
            currency="USD",
            status="PENDING",
            idempotency_key="concurrent-maintenance-payment-001",
        )
        db.add(payment)
        db.commit()

        payment_id = payment.id

        result = PaymentWorkflow(db).execute(payment_id)
        assert result["status"] == "SUCCEEDED"

    # PHASE 2: Allow exactly one processing attempt.
    with integration_database() as db:
        event = db.scalar(
            select(OutboxEvent).where(
                OutboxEvent.aggregate_id == payment_id
            )
        )
        assert event is not None

        event_id = event.event_id

        db.execute(
            update(OutboxEvent)
            .where(OutboxEvent.event_id == event_id)
            .values(max_attempts=1)
        )
        db.commit()

    # PHASE 3: Claim the final attempt.
    with integration_database() as db:
        repo = OutboxRepository(db)

        claimed_events = repo.claim_events(
            worker_id="concurrent-test-worker",
            batch_size=1,
            lease_seconds=60,
        )

        assert len(claimed_events) == 1
        assert claimed_events[0].attempts == 1

        db.commit()

    # PHASE 4: Simulate worker crash and lease expiration.
    with integration_database() as db:
        db.execute(
            update(OutboxEvent)
            .where(OutboxEvent.event_id == event_id)
            .values(
                lease_expires_at=(
                    datetime.now(timezone.utc)
                    - timedelta(seconds=10)
                )
            )
        )
        db.commit()

    # PHASE 5: Start two independent maintenance workers together.
    start_barrier = threading.Barrier(2)

    worker_a = OutboxMaintenanceWorker(
        session_factory=integration_database,
    )
    worker_b = OutboxMaintenanceWorker(
        session_factory=integration_database,
    )

    def run_maintenance(worker):
        start_barrier.wait(timeout=10)
        return worker.process_once()

    with ThreadPoolExecutor(max_workers=2) as executor:
        future_a = executor.submit(run_maintenance, worker_a)
        future_b = executor.submit(run_maintenance, worker_b)

        finalized_counts = [
            future_a.result(timeout=15),
            future_b.result(timeout=15),
        ]

    # Exactly one worker must finalize the event.
    assert sorted(finalized_counts) == [0, 1]
    assert sum(finalized_counts) == 1

    # PHASE 6: Verify the committed database state.
    with integration_database() as db:
        event = db.scalar(
            select(OutboxEvent).where(
                OutboxEvent.event_id == event_id
            )
        )

        assert event is not None
        assert event.status == "FAILED"
        assert event.attempts == 1
        assert event.max_attempts == 1

        assert event.locked_by is None
        assert event.lease_expires_at is None

        assert (
            event.last_error
            == "Maximum attempts exhausted after lease expiration."
        )

    print("Concurrent maintenance test passed.")
    print(f"Worker results: {finalized_counts}")
    print("Exactly one worker finalized the event.")
    print("Final status: FAILED")
