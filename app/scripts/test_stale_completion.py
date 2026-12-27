from datetime import datetime, timedelta, timezone

from app.core.database import SessionLocal
from app.models.job import Job
from app.repositories.job_repository import JobRepository


def test_stale_completion():
    db = SessionLocal()

    try:
        job_repo = JobRepository(db)

        # Step 1: Create a fresh job.
        job = job_repo.create(
            job_type="TEST_STALE_COMPLETION",
            payload={"purpose": "stale completion testing"},
        )

        db.commit()

        job_id = job.id

        # Step 2: Worker A claims the job.
        job = job_repo.claim_next_job(
            worker_id="worker-A",
            lease_duration_seconds=60,
        )

        if job is None:
            raise RuntimeError("Worker A could not claim the job")

        worker_a_token = job.fencing_token

        db.commit()

        print("Worker A claimed job:", job_id)
        print("Worker A token:", worker_a_token)

        # Step 3: Simulate Worker B taking ownership.
        job = db.get(Job, job_id)

        job.locked_by = "worker-B"
        job.fencing_token += 1
        job.lease_expires_at = (
            datetime.now(timezone.utc) + timedelta(seconds=60)
        )

        db.commit()

        print("Worker B took ownership.")
        print("Current token:", job.fencing_token)

        # Step 4: Worker A tries to complete the job.
        completed = job_repo.mark_completed(
            job_id=job_id,
            worker_id="worker-A",
            fencing_token=worker_a_token,
        )

        if completed:
            db.commit()
            print("TEST FAILED: Stale worker completed the job.")
        else:
            db.rollback()
            print("TEST PASSED: Stale completion was rejected.")

        # Step 5: Inspect final state.
        final_job = db.get(Job, job_id)

        print("Final status:", final_job.status)
        print("Current owner:", final_job.locked_by)
        print("Current token:", final_job.fencing_token)

    except Exception:
        db.rollback()
        raise

    finally:
        db.close()


if __name__ == "__main__":
    test_stale_completion()