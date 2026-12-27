from app.core.database import SessionLocal
from app.repositories.job_repository import JobRepository


def test_heartbeat():
    db = SessionLocal()

    try:
        job_repo = JobRepository(db)

        # Step 1: Create a fresh test job.
        job = job_repo.create(
            job_type="TEST_HEARTBEAT",
            payload={"purpose": "heartbeat testing"},
        )

        db.commit()

        job_id = job.id
        print("Created job:", job_id)

        # Step 2: Claim the job.
        job = job_repo.claim_next_job(
            worker_id="heartbeat-worker",
            lease_duration_seconds=60,
        )

        if job is None:
            raise RuntimeError("Could not claim test job")

        fencing_token = job.fencing_token

        db.commit()

        print("Claimed job:", job_id)
        print("Fencing token:", fencing_token)

        # Step 3: Renew the lease.
        renewed = job_repo.renew_lease(
            job_id=job_id,
            worker_id="heartbeat-worker",
            fencing_token=fencing_token,
            lease_duration_seconds=60,
        )

        if renewed:
            db.commit()
            print("Heartbeat successful!")
        else:
            db.rollback()
            print("Heartbeat rejected!")

        # Step 4: Inspect the final database state.
        from app.models.job import Job

        refreshed_job = db.get(Job, job_id)

        print("Status:", refreshed_job.status)
        print("Locked by:", refreshed_job.locked_by)
        print("Fencing token:", refreshed_job.fencing_token)
        print("Lease expires at:", refreshed_job.lease_expires_at)

    except Exception:
        db.rollback()
        raise

    finally:
        db.close()


if __name__ == "__main__":
    test_heartbeat()