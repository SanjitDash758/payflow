import os
from datetime import datetime, timedelta, timezone
import pytest
from sqlalchemy import delete, create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.engine import make_url
from app.core.database import Base
from app.models.job import Job
from app.repositories.job_repository import JobRepository


@pytest.fixture
def recovery_db():
    database_url = os.getenv("PAYFLOW_TEST_DATABASE_URL")

    if not database_url:
        pytest.skip("PAYFLOW_TEST_DATABASE_URL is not configured.")

    if make_url(database_url).get_backend_name() != "postgresql":
        pytest.fail("Job recovery integration tests require PostgreSQL.")

    engine = create_engine(database_url)

    Base.metadata.create_all(engine)

    SessionFactory = sessionmaker(
        bind=engine,
        expire_on_commit=False,
    )

    with SessionFactory() as db:
        try:
            # This test requires an isolated job table so that
            # recovery cannot select a stale job from an earlier run.
            db.execute(delete(Job))
            db.commit()

            yield db

        finally:
            db.rollback()
            db.execute(delete(Job))
            db.commit()
            db.close()
            engine.dispose()


def test_job_recovery(recovery_db):
    db = recovery_db

    job = Job(
        job_type="PROCESS_PAYMENT",
        payload={"payment_id": 999},
        status="PROCESSING",
        attempts=1,
        max_attempts=3,
        locked_by="worker-A",
        locked_at=datetime.now(timezone.utc) - timedelta(minutes=2),
        lease_expires_at=datetime.now(timezone.utc) - timedelta(minutes=1),
        fencing_token=1,
    )
    db.add(job)
    db.commit()
    db.refresh(job)

    repo = JobRepository(db)
    recovered_job = repo.recover_expired_job(
        worker_id="worker-B",
        lease_duration_seconds=60,
    )

    assert recovered_job is not None
    db.commit()
    db.refresh(recovered_job)

    assert recovered_job.id == job.id
    assert recovered_job.status == "PROCESSING"
    assert recovered_job.locked_by == "worker-B"
    assert recovered_job.attempts == 2
    assert recovered_job.fencing_token == 2
    assert recovered_job.lease_expires_at > datetime.now(timezone.utc)

def test_job_recovery_succeeds_for_expired_lease(recovery_db):
    db = recovery_db

    job = Job(
        job_type="PROCESS_PAYMENT",
        payload={"payment_id": 999},
        status="PROCESSING",
        attempts=1,
        max_attempts=3,
        locked_by="worker-A",
        locked_at=datetime.now(timezone.utc) - timedelta(minutes=2),
        lease_expires_at=datetime.now(timezone.utc) - timedelta(minutes=1),
        fencing_token=1,
    )
    db.add(job)
    db.commit()
    db.refresh(job)

    repo = JobRepository(db)
    recovered_job = repo.recover_expired_job(
        worker_id="worker-B",
        lease_duration_seconds=60,
    )

    assert recovered_job is not None
    db.commit()
    db.refresh(recovered_job)

    assert recovered_job.id == job.id
    assert recovered_job.status == "PROCESSING"
    assert recovered_job.locked_by == "worker-B"
    assert recovered_job.attempts == 2
    assert recovered_job.fencing_token == 2
    assert recovered_job.lease_expires_at > datetime.now(timezone.utc)


def test_job_recovery_ignores_active_lease(recovery_db):
    db = recovery_db

    original_expiry = datetime.now(timezone.utc) + timedelta(minutes=2)
    job = Job(
        job_type="PROCESS_PAYMENT",
        payload={"payment_id": 1000},
        status="PROCESSING",
        attempts=1,
        max_attempts=3,
        locked_by="worker-A",
        locked_at=datetime.now(timezone.utc),
        lease_expires_at=original_expiry,
        fencing_token=1,
    )
    db.add(job)
    db.commit()
    db.refresh(job)

    repo = JobRepository(db)
    recovered_job = repo.recover_expired_job(
        worker_id="worker-B",
        lease_duration_seconds=60,
    )

    assert recovered_job is None

    db.refresh(job)
    assert job.locked_by == "worker-A"
    assert job.attempts == 1
    assert job.fencing_token == 1


def test_job_recovery_ignores_max_attempts_reached(recovery_db):
    db = recovery_db

    job = Job(
        job_type="PROCESS_PAYMENT",
        payload={"payment_id": 1001},
        status="PROCESSING",
        attempts=3,
        max_attempts=3,
        locked_by="worker-A",
        locked_at=datetime.now(timezone.utc) - timedelta(minutes=2),
        lease_expires_at=datetime.now(timezone.utc) - timedelta(minutes=1),
        fencing_token=3,
    )
    db.add(job)
    db.commit()
    db.refresh(job)

    repo = JobRepository(db)
    recovered_job = repo.recover_expired_job(
        worker_id="worker-B",
        lease_duration_seconds=60,
    )

    assert recovered_job is None

    db.refresh(job)
    assert job.locked_by == "worker-A"
    assert job.attempts == 3
    assert job.fencing_token == 3


def test_job_recovery_ignores_completed_job_with_past_lease(recovery_db):
    db = recovery_db

    job = Job(
        job_type="PROCESS_PAYMENT",
        payload={"payment_id": 1002},
        status="COMPLETED",
        attempts=1,
        max_attempts=3,
        locked_by="worker-A",
        locked_at=datetime.now(timezone.utc) - timedelta(minutes=2),
        lease_expires_at=datetime.now(timezone.utc) - timedelta(minutes=1),
        fencing_token=1,
    )
    db.add(job)
    db.commit()
    db.refresh(job)

    repo = JobRepository(db)
    recovered_job = repo.recover_expired_job(
        worker_id="worker-B",
        lease_duration_seconds=60,
    )

    assert recovered_job is None

    db.refresh(job)
    assert job.status == "COMPLETED"
    assert job.attempts == 1
    assert job.fencing_token == 1