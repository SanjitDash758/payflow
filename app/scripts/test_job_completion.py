from app.core.database import SessionLocal
from app.models.job import Job
from app.repositories.job_repository import JobRepository


def test_job_completion():
    db = SessionLocal()

    try:
        job = db.query(Job).filter(
            Job.status == "PROCESSING",
            Job.locked_by == "lease-test-worker",
        ).first()

        if job is None:
            print("No test job found.")
            return

        job_repo = JobRepository(db)
        job_repo.mark_completed(job)

        db.commit()

        print("Job completed successfully!")
        print("Status:", job.status)
        print("Locked by:", job.locked_by)
        print("Lease expires at:", job.lease_expires_at)

    except Exception:
        db.rollback()
        raise

    finally:
        db.close()


if __name__ == "__main__":
    test_job_completion()