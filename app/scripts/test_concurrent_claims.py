from app.core.database import SessionLocal
from app.repositories.job_repository import JobRepository


def test_concurrent_claims():
    worker_a_db = SessionLocal()
    worker_b_db = SessionLocal()

    try:
        # Worker A claims the job but does NOT commit yet.
        worker_a_repo = JobRepository(worker_a_db)

        job_a = worker_a_repo.claim_next_job(
            worker_id="worker-A",
            lease_duration_seconds=60,
        )

        if job_a is None:
            print("Worker A could not claim a job.")
            worker_a_db.rollback()
            return

        print("Worker A claimed job:", job_a.id)

        # Worker A still holds the row lock.
        # Worker B now attempts to claim a job.
        worker_b_repo = JobRepository(worker_b_db)

        job_b = worker_b_repo.claim_next_job(
            worker_id="worker-B",
            lease_duration_seconds=60,
        )

        if job_b is None:
            print("Worker B could not claim the locked job.")
        else:
            print("Worker B claimed job:", job_b.id)

        # Release Worker B's transaction.
        worker_b_db.rollback()

        # Worker A commits its claim.
        worker_a_db.commit()

        print("\nWorker A committed successfully.")

        if job_b is None:
            print("TEST PASSED: Both workers did not claim the same job.")
        else:
            print("TEST FAILED: Worker B unexpectedly claimed a job.")

    except Exception:
        worker_a_db.rollback()
        worker_b_db.rollback()
        raise

    finally:
        worker_a_db.close()
        worker_b_db.close()


if __name__ == "__main__":
    test_concurrent_claims()