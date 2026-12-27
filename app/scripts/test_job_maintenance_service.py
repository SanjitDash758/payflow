
from datetime import datetime, timezone, timedelta

from app.core.database import SessionLocal
from app.models.job import Job
from app.services.job_maintenance_service import (
    JobMaintenanceService,
)


def test_batch_finalization():

    setup_db = SessionLocal()

    try:
        now = datetime.now(timezone.utc)

        jobs = [
            Job(
                job_type="PAYMENT",
                payload={"test": "maintenance"},
                status="PROCESSING",
                attempts=3,
                max_attempts=3,
                locked_by=f"worker-{i}",
                locked_at=now - timedelta(minutes=10),
                lease_expires_at=now - timedelta(minutes=5),
                fencing_token=3,
                last_error="Payment processor unavailable",
            )
            for i in range(250)
        ]

        setup_db.add_all(jobs)
        setup_db.commit()

        job_ids = [job.id for job in jobs]

        print("Created jobs:", len(job_ids))

    finally:
        setup_db.close()

    # Use a fresh, dedicated session.
    maintenance_db = SessionLocal()

    try:
        service = JobMaintenanceService(maintenance_db)

        total_finalized = service.finalize_exhausted_jobs(
            batch_size=100
        )

        print("Total finalized:", total_finalized)

        assert total_finalized >= 250

    finally:
        maintenance_db.close()

    # Verify the committed database state.
    verify_db = SessionLocal()

    try:
        failed_count = (
            verify_db.query(Job)
            .filter(
                Job.id.in_(job_ids),
                Job.status == "FAILED",
            )
            .count()
        )

        assert failed_count == 250

      
        print("Additional jobs finalized:", total_finalized - len(job_ids))
        print("Verified FAILED jobs:", failed_count)
        print("TEST PASSED")

    finally:
        verify_db.close()


if __name__ == "__main__":
    test_batch_finalization()
