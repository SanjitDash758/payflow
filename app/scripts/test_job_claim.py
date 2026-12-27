from app.core.database import SessionLocal
from app.repositories.job_repository import JobRepository


def test_claim_job():
    db = SessionLocal()

    try:
        job_repo = JobRepository(db)

        job = job_repo.claim_next_job(
            worker_id="lease-test-worker",
            lease_duration_seconds=60,
        )

        if job is None:
            print("No eligible pending job found.")
            db.rollback()
            return

        print("Before commit:")
        print("Job ID:", job.id)
        print("Status:", job.status)
        print("Attempts:", job.attempts)
        print("Locked by:", job.locked_by)
        print("Lease expires at:", job.lease_expires_at)
        print("Fencing token:", job.fencing_token)

        db.commit()

        print("\nJob claim committed successfully!")

    except Exception:
        db.rollback()
        raise

    finally:
        db.close()


if __name__ == "__main__":
    test_claim_job()