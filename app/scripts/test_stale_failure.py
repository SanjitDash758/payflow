from datetime import datetime, timedelta, timezone

from app.core.database import SessionLocal
from app.models.job import Job
from app.repositories.job_repository import JobRepository


db = SessionLocal()

try:
    repo = JobRepository(db)

    # 1. Create a fresh job.
    job = repo.create(
        job_type="PROCESS_PAYMENT",
        payload={"payment_id": 1000},
    )
    db.commit()

    # 2. Worker A claims the job.
    job = repo.claim_next_job(
        worker_id="worker-A",
        lease_duration_seconds=60,
    )
    db.commit()

    job_id = job.id
    worker_a_token = job.fencing_token

    print("Worker A claimed job:", job_id)
    print("Worker A token:", worker_a_token)

    # 3. Simulate Worker B taking ownership.
    job = db.get(Job, job_id)
    job.locked_by = "worker-B"
    job.fencing_token += 1
    job.lease_expires_at = datetime.now(timezone.utc) + timedelta(seconds=60)
    db.commit()

    worker_b_token = job.fencing_token

    print("Worker B took ownership.")
    print("Worker B token:", worker_b_token)

    # 4. Worker A attempts to mark the job FAILED.
    result = repo.mark_failed(
        job_id=job_id,
        worker_id="worker-A",
        fencing_token=worker_a_token,
        error_message="Worker A encountered an error",
    )

    db.commit()

    # 5. Verify the result.
    job = db.get(Job, job_id)

    print("Worker A failure update:", result)
    print("Final status:", job.status)
    print("Current owner:", job.locked_by)
    print("Current token:", job.fencing_token)

    assert result is False
    assert job.status == "PROCESSING"
    assert job.locked_by == "worker-B"
    assert job.fencing_token == worker_b_token

    print("TEST PASSED: Stale worker failure was rejected.")

finally:
    db.close()