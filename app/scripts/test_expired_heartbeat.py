from datetime import datetime, timedelta, timezone

from app.core.database import SessionLocal
from app.models.job import Job
from app.repositories.job_repository import JobRepository


def test_expired_heartbeat():
    db = SessionLocal()

    try:
        job_repo = JobRepository(db)

        # Step 1: Create a fresh job.
        job = job_repo.create(
            job_type="TEST_EXPIRED_HEARTBEAT",
            payload={"purpose": "expired lease testing"},
        )

        db.commit()

        # Step 2: Worker A claims it.
        job = job_repo.claim_next_job(
            worker_id="worker-A",
            lease_duration_seconds=60,
        )

        if job is None:
            raise RuntimeError("Worker A could not claim the job")

        job_id = job.id
        token = job.fencing_token

        db.commit()

        print("Worker A claimed job:", job_id)
        print("Fencing token:", token)

        # Step 3: Simulate lease expiration.
        job = db.get(Job, job_id)

        job.lease_expires_at = (
            datetime.now(timezone.utc) - timedelta(seconds=10)
        )

        db.commit()

        print("Lease manually expired.")

        # Step 4: Worker A tries to renew.
        renewed = job_repo.renew_lease(
            job_id=job_id,
            worker_id="worker-A",
            fencing_token=token,
            lease_duration_seconds=60,
        )

        if renewed:
            db.commit()
            print("TEST FAILED: Expired lease was renewed.")
        else:
            db.rollback()
            print("TEST PASSED: Expired lease renewal was rejected.")

        # Step 5: Inspect final state.
        job = db.get(Job, job_id)

        print("Current owner:", job.locked_by)
        print("Current token:", job.fencing_token)
        print("Lease expires at:", job.lease_expires_at)

    except Exception:
        db.rollback()
        raise

    finally:
        db.close()


if __name__ == "__main__":
    test_expired_heartbeat()