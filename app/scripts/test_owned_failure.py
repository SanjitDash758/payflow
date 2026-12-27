from app.core.database import SessionLocal
from app.repositories.job_repository import JobRepository


db = SessionLocal()

try:
    repo = JobRepository(db)

    job = repo.create(
        job_type="PROCESS_PAYMENT",
        payload={"payment_id": 999},
    )

    db.commit()

    job = repo.claim_next_job(
        worker_id="failure-test-worker",
        lease_duration_seconds=60,
    )

    db.commit()

    job_id = job.id
    token = job.fencing_token

    success = repo.mark_failed(
        job_id=job_id,
        worker_id="failure-test-worker",
        fencing_token=token,
        error_message="Simulated processing failure",
    )

    db.commit()

    print("Failure update successful:", success)

    db.refresh(job)

    print("Final status:", job.status)
    print("Locked by:", job.locked_by)
    print("Lease:", job.lease_expires_at)
    print("Error:", job.last_error)

finally:
    db.close()