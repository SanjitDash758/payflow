from datetime import datetime, timezone, timedelta
from app.core.database import SessionLocal
from app.models.job import Job
from app.repositories.job_repository import JobRepository


def test_finalize_exhausted_jobs():

    db = SessionLocal()

    try:
        now = datetime.now(timezone.utc)

        # Job 1: Exhausted attempts + expired lease
        exhausted_job = Job(
            job_type="PAYMENT",
            payload={"test": "exhausted"},
            status="PROCESSING",
            attempts=3,
            max_attempts=3,
            locked_by="worker-A",
            locked_at=now - timedelta(minutes=10),
            lease_expires_at=now - timedelta(minutes=5),
            fencing_token=3,
            last_error="Payment processor unavailable",
        )

        # Job 2: Attempts remaining + expired lease
        retryable_job = Job(
            job_type="PAYMENT",
            payload={"test": "retryable"},
            status="PROCESSING",
            attempts=2,
            max_attempts=3,
            locked_by="worker-B",
            locked_at=now - timedelta(minutes=10),
            lease_expires_at=now - timedelta(minutes=5),
            fencing_token=2,
        )

        # Job 3: Exhausted attempts + active lease
        active_job = Job(
            job_type="PAYMENT",
            payload={"test": "active"},
            status="PROCESSING",
            attempts=3,
            max_attempts=3,
            locked_by="worker-C",
            locked_at=now,
            lease_expires_at=now + timedelta(minutes=5),
            fencing_token=3,
        )

        db.add_all([
            exhausted_job,
            retryable_job,
            active_job,
        ])

        db.commit()

        exhausted_id = exhausted_job.id
        retryable_id = retryable_job.id
        active_id = active_job.id

        repo = JobRepository(db)

        finalized_count = repo.finalize_exhausted_jobs(
            batch_size=100
        )

        db.commit()

        print("Finalized jobs:", finalized_count)

        db.refresh(exhausted_job)
        db.refresh(retryable_job)
        db.refresh(active_job)

        assert finalized_count == 1

        assert exhausted_job.status == "FAILED"
        assert exhausted_job.locked_by is None
        assert exhausted_job.locked_at is None
        assert exhausted_job.lease_expires_at is None
        assert exhausted_job.last_error == (
            "Payment processor unavailable"
        )

        assert retryable_job.status == "PROCESSING"
        assert active_job.status == "PROCESSING"

        print("TEST PASSED")

    except Exception:
        db.rollback()
        raise

    finally:
        db.close()


if __name__ == "__main__":
    test_finalize_exhausted_jobs()
