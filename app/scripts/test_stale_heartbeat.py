from datetime import datetime, timedelta, timezone
from app.core.database import SessionLocal
from app.models.job import Job
from app.repositories.job_repository import JobRepository


def test_stale_heartbeat():
    db = SessionLocal()

    try:
        # Step 1: Create and claim a fresh job as Worker A.
        job_repo = JobRepository(db)

        job = job_repo.create(
            job_type="TEST_STALE_HEARTBEAT",
            payload={"purpose": "stale heartbeat testing"},
        )

        db.commit()

        job = job_repo.claim_next_job(
            worker_id="worker-A",
            lease_duration_seconds=60,
        )

        if job is None:
            raise RuntimeError("Worker A could not claim the job")

        job_id = job.id
        worker_a_token = job.fencing_token

        db.commit()

        print("Worker A claimed job:", job_id)
        print("Worker A token:", worker_a_token)

        # Step 2: Simulate Worker B taking ownership.
        job = db.get(Job, job_id)

        job.locked_by = "worker-B"
        job.fencing_token += 1
        job.lease_expires_at = (
            datetime.now(timezone.utc) + timedelta(seconds=60)
        )

        db.commit()

        print("Worker B now owns the job.")
        print("Current token:", job.fencing_token)

        # Step 3: Worker A tries its old heartbeat.
        renewed = job_repo.renew_lease(
            job_id=job_id,
            worker_id="worker-A",
            fencing_token=worker_a_token,
            lease_duration_seconds=60,
        )

        if renewed:
            db.commit()
            print("TEST FAILED: Stale heartbeat was accepted.")
        else:
            db.rollback()
            print("TEST PASSED: Stale heartbeat was rejected.")

        # Step 4: Inspect current ownership.
        current_job = db.get(Job, job_id)

        print("Current owner:", current_job.locked_by)
        print("Current fencing token:", current_job.fencing_token)

    except Exception:
        db.rollback()
        raise

    finally:
        db.close()


if __name__ == "__main__":
    test_stale_heartbeat()

