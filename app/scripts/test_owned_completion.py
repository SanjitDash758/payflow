from app.core.database import SessionLocal
from app.models.job import Job
from app.repositories.job_repository import JobRepository


def test_owned_completion():
    db = SessionLocal()

    try:
        job_repo = JobRepository(db)

        # Step 1: Create a fresh job.
        job = job_repo.create(
            job_type="TEST_OWNED_COMPLETION",
            payload={"purpose": "completion testing"},
        )

        db.commit()

        job_id = job.id
        print("Created job:", job_id)

        # Step 2: Worker A claims the job.
        job = job_repo.claim_next_job(
            worker_id="worker-A",
            lease_duration_seconds=60,
        )

        if job is None:
            raise RuntimeError("Worker A could not claim the job")

        fencing_token = job.fencing_token

        db.commit()

        print("Worker A claimed job:", job_id)
        print("Fencing token:", fencing_token)

        # Step 3: Worker A completes the job.
        completed = job_repo.mark_completed(
            job_id=job_id,
            worker_id="worker-A",
            fencing_token=fencing_token,
        )

        if completed:
            db.commit()
            print("TEST PASSED: Current owner completed the job.")
        else:
            db.rollback()
            print("TEST FAILED: Current owner could not complete the job.")

        # Step 4: Inspect the final database state.
        final_job = db.get(Job, job_id)

        print("Final status:", final_job.status)
        print("Locked by:", final_job.locked_by)
        print("Lease expires at:", final_job.lease_expires_at)
        print("Fencing token:", final_job.fencing_token)

    except Exception:
        db.rollback()
        raise

    finally:
        db.close()


if __name__ == "__main__":
    test_owned_completion()