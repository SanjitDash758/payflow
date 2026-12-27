from datetime import datetime, timezone,timedelta
from sqlalchemy import select, update, func
from sqlalchemy.orm import Session
from app.models.job import Job


class JobRepository:
    def __init__(self, db: Session):
        self.db = db

    def create(
        self,
        job_type: str,
        payload: dict,
        max_attempts: int = 3,
    ):
        job = Job(
            job_type=job_type,
            payload=payload,
            max_attempts=max_attempts,
        )

        self.db.add(job)
        self.db.flush()

        return job

    
    def claim_next_job(
        self,
        worker_id: str,
        lease_duration_seconds: int = 300,
    ):

        now = datetime.now(timezone.utc)

        statement = (
        select(Job)
        .where(
            Job.status == "PENDING",
            Job.available_at <= now,
        )
        .order_by(Job.created_at, Job.id)
        .limit(1)
        .with_for_update(skip_locked=True)
    )

        job = self.db.scalars(statement).first()

        if job is None:
            return None

        job.status = "PROCESSING"
        job.attempts += 1
        job.locked_at = now
        job.locked_by = worker_id

        job.lease_expires_at = (
         now + timedelta(seconds=lease_duration_seconds)
        )

        job.fencing_token += 1

        self.db.flush()

        return job

    def mark_completed(
    self,
    job_id: int,
    worker_id: str,
    fencing_token: int,
) -> bool:

        statement = (
        update(Job)
        .where(
            Job.id == job_id,
            Job.status == "PROCESSING",
            Job.locked_by == worker_id,
            Job.fencing_token == fencing_token,
            Job.lease_expires_at > func.now(),
        )
        .values(
            status="COMPLETED",
            locked_at=None,
            locked_by=None,
            lease_expires_at=None,
            last_error=None,
        )
        )

        result = self.db.execute(statement)

        return result.rowcount == 1

    def mark_failed(
        self,
        job_id: int,
        worker_id: str,
        fencing_token: int,
        error_message: str,
    ) -> bool:

        statement = (
            update(Job)
            .where(
                Job.id == job_id,
                Job.status == "PROCESSING",
                Job.locked_by == worker_id,
                Job.fencing_token == fencing_token,
                Job.lease_expires_at > func.now(),
            )
            .values(
                status="FAILED",
                locked_at=None,
                locked_by=None,
                lease_expires_at=None,
                last_error=error_message[:2000],
            )
        )

        result = self.db.execute(statement)

        return result.rowcount == 1
    def renew_lease(
    self,
    job_id: int,
    worker_id: str,
    fencing_token: int,
    lease_duration_seconds: int = 60,
) -> bool:

        statement = (
         update(Job)
            .where(
            Job.id == job_id,
            Job.status == "PROCESSING",
            Job.locked_by == worker_id,
            Job.fencing_token == fencing_token,
            Job.lease_expires_at > func.now(),
        )
        .values(
            lease_expires_at=(
                func.now() + timedelta(
                    seconds=lease_duration_seconds
                )
            )
        )
    )

        result = self.db.execute(statement)

        return result.rowcount == 1


    def recover_expired_job(
        self,
        worker_id: str,
        lease_duration_seconds: int = 60,
    ):
        if lease_duration_seconds <= 0:
            raise ValueError("Lease duration must be positive.")
            
        statement = (
            select(Job)
            .where(
                Job.status == "PROCESSING",
                Job.lease_expires_at <= func.now(),
                Job.attempts < Job.max_attempts,
            )
            .order_by(Job.lease_expires_at, Job.id)
            .limit(1)
            .with_for_update(skip_locked=True)
        )

        job = self.db.scalars(statement).first()

        if job is None:
            return None

        # Assign a new ownership generation.
        job.locked_by = worker_id
        job.locked_at = func.now()
        job.lease_expires_at = (
            func.now() + timedelta(seconds=lease_duration_seconds)
        )

        # Increment both counters.
        job.fencing_token += 1
        job.attempts += 1

        self.db.flush()

        return job

    def finalize_exhausted_jobs(
        self,
        batch_size: int = 100,
    ) -> int:

        if batch_size <= 0:
            raise ValueError("Batch size must be positive.")

        exhausted_jobs = (
            select(Job.id)
            .where(
                Job.status == "PROCESSING",
                Job.attempts >= Job.max_attempts,
                Job.lease_expires_at <= func.now(),
            )
            .order_by(Job.lease_expires_at, Job.id)
            .limit(batch_size)
            .with_for_update(skip_locked=True)
            .cte("exhausted_jobs")
        )

        statement = (
            update(Job)
            .where(
                Job.id.in_(
                    select(exhausted_jobs.c.id)
                )
            )
            .values(
                status="FAILED",
                locked_by=None,
                locked_at=None,
                lease_expires_at=None,
            )
            .returning(Job.id)
        )

        result = self.db.execute(statement)

        finalized_job_ids = result.scalars().all()

        return len(finalized_job_ids)
