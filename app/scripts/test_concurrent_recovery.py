from datetime import datetime, timezone, timedelta
from sqlalchemy import update, func
from app.core.database import SessionLocal
from app.models.job import Job
from app.repositories.job_repository import JobRepository


# Create an expired job.
setup_db = SessionLocal()

try:

    setup_db.execute(
      update(Job)
      .where(
        Job.status == "PROCESSING",
        Job.lease_expires_at <= func.now(),
      )
      .values(
        status="FAILED",
        locked_by=None,
        locked_at=None,
        lease_expires_at=None,
      )
    )

    setup_db.commit()

    job = Job(
        job_type="PROCESS_PAYMENT",
        payload={"payment_id": 1000},
        status="PROCESSING",
        attempts=1,
        max_attempts=3,
        locked_by="worker-A",
        locked_at=datetime.now(timezone.utc) - timedelta(minutes=2),
        lease_expires_at=datetime.now(timezone.utc) - timedelta(minutes=1),
        fencing_token=1,
    )

    setup_db.add(job)
    setup_db.commit()

    job_id = job.id
    print("Created expired job:", job_id)

finally:
    setup_db.close()


# Worker B and Worker C use separate sessions.
worker_b_db = SessionLocal()
worker_c_db = SessionLocal()

try:
    repo_b = JobRepository(worker_b_db)
    repo_c = JobRepository(worker_c_db)

    # Worker B recovers the job but does not commit yet.
    recovered_b = repo_b.recover_expired_job(
        worker_id="worker-B",
        lease_duration_seconds=60,
    )

    assert recovered_b is not None

    print("Worker B recovered job:", recovered_b.id)

    # Worker B still holds the row lock.
    # Worker C must skip the locked row.
    recovered_c = repo_c.recover_expired_job(
        worker_id="worker-C",
        lease_duration_seconds=60,
    )

    assert recovered_c is None

    print("Worker C could not recover the locked job.")

    worker_b_db.commit()

    print("Worker B committed successfully.")

    # Verify final ownership.
    final_job = worker_c_db.get(Job, job_id)
    worker_c_db.refresh(final_job)

    assert final_job.locked_by == "worker-B"
    assert final_job.fencing_token == 2
    assert final_job.attempts == 2

    print("\nTEST PASSED")
    print("Final owner:", final_job.locked_by)
    print("Final fencing token:", final_job.fencing_token)
    print("Final attempts:", final_job.attempts)

except Exception:
    worker_b_db.rollback()
    worker_c_db.rollback()
    raise

finally:
    worker_b_db.close()
    worker_c_db.close()
