import threading
import logging
import socket
import time
from sqlalchemy import func, select 
from app.core.database import SessionLocal
from app.repositories.job_repository import JobRepository
from app.workflows.payment_workflow import PaymentWorkflow

LEASE_DURATION_SECONDS = 60
HEARTBEAT_INTERVAL_SECONDS = 20

class JobOwnershipLostError(Exception):
    pass

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(message)s",
)

logger = logging.getLogger(__name__)

WORKER_ID = socket.gethostname()

def heartbeat(
    job_id: int,
    worker_id: str,
    fencing_token: int,
    stop_event: threading.Event,
    ownership_lost_event: threading.Event,
):
    while not stop_event.wait(HEARTBEAT_INTERVAL_SECONDS):
        db = SessionLocal()

        try:
            repo = JobRepository(db)

            renewed = repo.renew_lease(
                job_id=job_id,
                worker_id=worker_id,
                fencing_token=fencing_token,
                lease_duration_seconds=LEASE_DURATION_SECONDS,
            )

            if not renewed:
                db.rollback()

                logger.warning(
                    "Worker %s lost ownership of job %s",
                    worker_id,
                    job_id,
                )

                ownership_lost_event.set()
                return

            db.commit()

            logger.info(
                "Heartbeat renewed lease for job %s",
                job_id,
            )

        except Exception:
            db.rollback()

            logger.exception(
                "Heartbeat failed for job %s",
                job_id,
            )

            ownership_lost_event.set()
            return

        finally:
            db.close()

def process_job(job_id: int, worker_id: str, fencing_token: int,):
    db = SessionLocal()
    ownership_lost_event = threading.Event()

    try:
        job_repo = JobRepository(db)

        # Reload the job in this execution session.
        from app.models.job import Job

        job = db.get(Job, job_id)
        if job is None:
            raise RuntimeError(f"Job {job_id} does not exist")

        ownership_statement = select(Job.id).where(
        Job.id == job_id,
        Job.status == "PROCESSING",
        Job.locked_by == worker_id,
        Job.fencing_token == fencing_token,
        Job.lease_expires_at > func.now(),
        )

        valid_ownership = db.scalar(ownership_statement)

        if valid_ownership is None:
             raise JobOwnershipLostError(
                f"Worker {worker_id} no longer owns job {job_id}"
            )

        if job.job_type != "PROCESS_PAYMENT":
            raise ValueError(
                f"Unsupported job type: {job.job_type}"
            )
        stop_event = threading.Event()
        

        heartbeat_thread = threading.Thread(
                target=heartbeat,
                args=(
                    job_id,
                    worker_id,
                    fencing_token,
                    stop_event,
                    ownership_lost_event,
                ),
                daemon=True,
        )

        heartbeat_thread.start()

        try:
            payment_id = job.payload["payment_id"]

            workflow = PaymentWorkflow(db)
            workflow.execute(payment_id)
            import time 
            time.sleep(75)

        finally:
            stop_event.set()
            heartbeat_thread.join()

        if ownership_lost_event.is_set():
            raise JobOwnershipLostError(
                f"Worker {worker_id} lost ownership of job {job_id}"
            )

        completed = job_repo.mark_completed(
            job_id=job_id,
            worker_id=worker_id,
            fencing_token=fencing_token,
        )
        db.commit()

        if not completed:
            logger.warning(
            "Worker %s lost ownership of job %s before completion",
            worker_id,
            job_id,
        )
            return

        logger.info("Job %s completed", job_id)

    except JobOwnershipLostError:
        db.rollback()
        logger.warning(
            "Worker %s stopped processing job %s because ownership was lost",
            worker_id,
            job_id,
        )

    except Exception as error:
        db.rollback()

        if ownership_lost_event.is_set():
            logger.warning(
                "Worker %s will not update job %s because ownership is uncertain",
                worker_id,
                job_id,
            )
            return

        logger.exception("Job %s failed", job_id)

        try:
            failed = JobRepository(db).mark_failed(
                job_id=job_id,
                worker_id=worker_id,
                fencing_token=fencing_token,
                error_message=str(error),
            )

            db.commit()
            
            if not failed:
                logger.warning(
                "Worker %s lost ownership of job %s before failure update",
                worker_id,
                job_id,
                )

        except Exception:
            db.rollback()
            logger.exception(
                "Could not record failure for job %s",
                job_id,
            )

    finally:
        db.close()

def run_worker():
    logger.info("Worker started: %s", WORKER_ID)

    while True:
        db = SessionLocal()

        try:
            job_repo = JobRepository(db)

            job = job_repo.claim_next_job(
               worker_id=WORKER_ID,
               lease_duration_seconds=LEASE_DURATION_SECONDS,
            )

            if job is None:
                db.rollback()
                time.sleep(2)
                continue

            job_id = job.id
            fencing_token = job.fencing_token
            worker_id = WORKER_ID

            db.commit()

            logger.info(
                "Claimed job %s with fencing token %s",
                job_id,
                fencing_token,
            )

        except Exception:
            db.rollback()
            logger.exception("Job claiming failed")
            time.sleep(2)
            continue

        finally:
            db.close()

        process_job(
            job_id=job_id,
            worker_id=worker_id,
            fencing_token=fencing_token,
        )


if __name__ == "__main__":
    run_worker()




       

        

