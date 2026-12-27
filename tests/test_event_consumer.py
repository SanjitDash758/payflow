import os
import pytest
from sqlalchemy import (
    Column,
    Integer,
    MetaData,
    String,
    Table,
    func,
    insert,
    select,
    create_engine,
)
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from sqlalchemy.orm import sessionmaker
from app.consumers.event_consumer import EventConsumer
from app.models.processed_event import ProcessedEvent


TEST_METADATA = MetaData()

TEST_RECORDS = Table(
    "consumer_test_records",
    TEST_METADATA,
    Column("id", Integer, primary_key=True),
    Column("event_id", String(100), nullable=False),
)


@pytest.fixture
def test_database():
    database_url = os.getenv("PAYFLOW_TEST_DATABASE_URL")

    if not database_url:
        pytest.fail(
            "Set PAYFLOW_TEST_DATABASE_URL to a dedicated PostgreSQL test database."
        )

    if not database_url.startswith(
        ("postgresql://", "postgresql+psycopg://")
    ):
        pytest.fail("Consumer tests require PostgreSQL.")

    engine = create_engine(database_url)

    # Create only the two tables needed by these tests.
    ProcessedEvent.__table__.create(engine, checkfirst=True)
    TEST_RECORDS.create(engine, checkfirst=True)

    SessionFactory = sessionmaker(
        bind=engine,
        expire_on_commit=False,
    )

    with engine.begin() as connection:
        connection.execute(TEST_RECORDS.delete())
        connection.execute(ProcessedEvent.__table__.delete())

    yield SessionFactory

    with engine.begin() as connection:
        connection.execute(TEST_RECORDS.delete())
        connection.execute(ProcessedEvent.__table__.delete())

    TEST_RECORDS.drop(engine, checkfirst=True)
    ProcessedEvent.__table__.drop(engine, checkfirst=True)

    engine.dispose()


def count_rows(session_factory, table):
    with session_factory() as db:
        return db.scalar(
            select(func.count()).select_from(table)
        )


def successful_handler(db, payload):
    db.execute(
        insert(TEST_RECORDS).values(
            event_id=payload["event_id"]
        )
    )


def test_normal_event_processing(test_database):
    consumer = EventConsumer(
        consumer_name="test-consumer",
        handlers={
            "payment.completed": successful_handler,
        },
        session_factory=test_database,
    )

    result = consumer.consume(
        event_id="evt_normal_001",
        event_type="payment.completed",
        payload={"event_id": "evt_normal_001"},
    )

    assert result is True
    assert count_rows(test_database, TEST_RECORDS) == 1
    assert count_rows(
        test_database,
        ProcessedEvent.__table__,
    ) == 1


def test_duplicate_event_is_not_processed_twice(test_database):
    consumer = EventConsumer(
        consumer_name="test-consumer",
        handlers={
            "payment.completed": successful_handler,
        },
        session_factory=test_database,
    )

    first_result = consumer.consume(
        event_id="evt_duplicate_001",
        event_type="payment.completed",
        payload={"event_id": "evt_duplicate_001"},
    )

    second_result = consumer.consume(
        event_id="evt_duplicate_001",
        event_type="payment.completed",
        payload={"event_id": "evt_duplicate_001"},
    )

    assert first_result is True
    assert second_result is False

    assert count_rows(test_database, TEST_RECORDS) == 1
    assert count_rows(
        test_database,
        ProcessedEvent.__table__,
    ) == 1


def test_failed_event_can_be_retried(test_database):
    handler_attempts = {"count": 0}

    def failing_then_successful_handler(db, payload):
        handler_attempts["count"] += 1

        if handler_attempts["count"] == 1:
            raise RuntimeError("Simulated business failure")

        db.execute(
            insert(TEST_RECORDS).values(
                event_id=payload["event_id"]
            )
        )

    consumer = EventConsumer(
        consumer_name="test-consumer",
        handlers={
            "payment.completed": failing_then_successful_handler,
        },
        session_factory=test_database,
    )

    event_id = "evt_retry_001"
    payload = {"event_id": event_id}

    # First attempt must fail and roll back everything.
    with pytest.raises(RuntimeError):
        consumer.consume(
            event_id=event_id,
            event_type="payment.completed",
            payload=payload,
        )

    assert count_rows(test_database, TEST_RECORDS) == 0
    assert count_rows(
        test_database,
        ProcessedEvent.__table__,
    ) == 0

    # Redelivery must succeed.
    retry_result = consumer.consume(
        event_id=event_id,
        event_type="payment.completed",
        payload=payload,
    )

    assert retry_result is True
    assert handler_attempts["count"] == 2
    assert count_rows(test_database, TEST_RECORDS) == 1
    assert count_rows(
        test_database,
        ProcessedEvent.__table__,
    ) == 1

def test_concurrent_duplicate_event_is_processed_once(test_database):
    consumer = EventConsumer(
        consumer_name="test-consumer",
        handlers={"payment.completed": successful_handler},
        session_factory=test_database,
    )

    event_id = "evt_concurrent_001"
    payload = {"event_id": event_id}

    # Release both consumers at approximately the same time.
    start_barrier = Barrier(2)

    def deliver_event():
        start_barrier.wait(timeout=10)

        return consumer.consume(
            event_id=event_id,
            event_type="payment.completed",
            payload=payload,
        )

    with ThreadPoolExecutor(max_workers=2) as executor:
        future_a = executor.submit(deliver_event)
        future_b = executor.submit(deliver_event)

        result_a = future_a.result(timeout=30)
        result_b = future_b.result(timeout=30)

    # Exactly one consumer must process the event.
    assert sorted([result_a, result_b]) == [False, True]

    # Only one business operation must be committed.
    assert count_rows(test_database, TEST_RECORDS) == 1

    # Only one deduplication record must exist.
    assert count_rows(test_database, ProcessedEvent.__table__) == 1


# Stress-Test 
def test_50_concurrent_deliveries_process_event_once(test_database):
    consumer = EventConsumer(
        consumer_name="test-consumer",
        handlers={"payment.completed": successful_handler},
        session_factory=test_database,
    )

    event_id = "evt_stress_001"
    payload = {"event_id": event_id}

    total_deliveries = 50
    start_barrier = Barrier(total_deliveries)

    def deliver_event():
        start_barrier.wait(timeout=30)

        return consumer.consume(
            event_id=event_id,
            event_type="payment.completed",
            payload=payload,
        )

    with ThreadPoolExecutor(max_workers=total_deliveries) as executor:
        futures = [
            executor.submit(deliver_event)
            for _ in range(total_deliveries)
        ]

        results = [
            future.result(timeout=60)
            for future in futures
        ]

    successful_count = results.count(True)
    duplicate_count = results.count(False)

    assert successful_count == 1
    assert duplicate_count == 49

    assert count_rows(test_database, TEST_RECORDS) == 1
    assert count_rows(test_database, ProcessedEvent.__table__) == 1


def test_crash_after_commit_before_ack_is_safe(test_database):
    consumer = EventConsumer(
        consumer_name="test-consumer",
        handlers={"payment.completed": successful_handler},
        session_factory=test_database,
    )

    event_id = "evt_crash_001"
    payload = {"event_id": event_id}

    acknowledged = {"value": False}

    def deliver_and_ack(simulate_crash=False):
        result = consumer.consume(
            event_id=event_id,
            event_type="payment.completed",
            payload=payload,
        )

        # Simulate a crash after DB commit but before broker ACK.
        if simulate_crash:
            raise RuntimeError("Simulated crash before broker acknowledgment")

        # A real broker adapter would acknowledge here.
        acknowledged["value"] = True
        return result

    # First delivery: database commits, then the consumer crashes.
    with pytest.raises(RuntimeError, match="Simulated crash"):
        deliver_and_ack(simulate_crash=True)

    # The database transaction was committed before the crash.
    assert count_rows(test_database, TEST_RECORDS) == 1
    assert count_rows(test_database, ProcessedEvent.__table__) == 1
    assert acknowledged["value"] is False

    # Broker redelivers the same event.
    retry_result = deliver_and_ack()

    # Duplicate is ignored, and the message can now be acknowledged.
    assert retry_result is False
    assert acknowledged["value"] is True

    # Business effects must still exist exactly once.
    assert count_rows(test_database, TEST_RECORDS) == 1
    assert count_rows(test_database, ProcessedEvent.__table__) == 1
