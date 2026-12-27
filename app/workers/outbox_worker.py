
import copy
import logging
import socket
import time
from typing import Callable
from uuid import uuid4

from sqlalchemy.orm import Session

from app.core.database import SessionLocal
from app.repositories.outbox_repository import OutboxRepository


logger = logging.getLogger(__name__)

WORKER_ID = f"{socket.gethostname()}-outbox-{uuid4().hex[:8]}"

LEASE_DURATION_SECONDS = 60
MAX_RETRY_DELAY_SECONDS = 300

SessionFactory = Callable[[], Session]


class OutboxWorker:

    def __init__(
        self,
        publisher,
        session_factory: SessionFactory | None = None,
    ):
        self.publisher = publisher
        self.session_factory = session_factory or SessionLocal

    def process_one_event(self) -> bool:

        event_data = None

        # PHASE 1: Claim an event and commit ownership.
        with self.session_factory() as db:
            try:
                repo = OutboxRepository(db)

                events = repo.claim_events(
                    worker_id=WORKER_ID,
                    batch_size=1,
                    lease_seconds=LEASE_DURATION_SECONDS,
                )

                if not events:
                    db.rollback()
                    return False

                event = events[0]

                event_data = {
                    "event_id": event.event_id,
                    "event_type": event.event_type,
                    "payload": copy.deepcopy(event.payload),
                    "fencing_token": event.fencing_token,
                    "attempts": event.attempts,
                }

                db.commit()

            except Exception:
                db.rollback()
                raise

        # PHASE 2: Publish outside the database transaction.
        try:
            self.publisher.publish(
                event_id=event_data["event_id"],
                event_type=event_data["event_type"],
                payload=event_data["payload"],
            )

        except Exception as exc:

            logger.exception(
                "Outbox publication failed. event_id=%s",
                event_data["event_id"],
            )

            self._schedule_retry(event_data, exc)

            return True

        # PHASE 3: Finalize publication in a new transaction.
        with self.session_factory() as db:
            try:
                repo = OutboxRepository(db)

                updated = repo.mark_published(
                    event_id=event_data["event_id"],
                    worker_id=WORKER_ID,
                    fencing_token=event_data["fencing_token"],
                )

                if not updated:
                    db.rollback()

                    logger.warning(
                        "Outbox ownership lost before finalization. "
                        "event_id=%s",
                        event_data["event_id"],
                    )

                    return True

                db.commit()

                logger.info(
                    "Outbox event published successfully. event_id=%s",
                    event_data["event_id"],
                )

            except Exception:
                db.rollback()
                raise

        return True

    def _schedule_retry(self, event_data: dict, error: Exception):

        attempts = event_data["attempts"]

        retry_delay = min(
            5 * (2 ** (attempts - 1)),
            MAX_RETRY_DELAY_SECONDS,
        )

        with self.session_factory() as db:
            try:
                repo = OutboxRepository(db)

                updated = repo.schedule_retry(
                    event_id=event_data["event_id"],
                    worker_id=WORKER_ID,
                    fencing_token=event_data["fencing_token"],
                    error=str(error)[:4000],
                    retry_delay_seconds=retry_delay,
                )

                if not updated:
                    db.rollback()

                    logger.warning(
                        "Could not schedule retry because ownership "
                        "was lost. event_id=%s",
                        event_data["event_id"],
                    )

                    return

                db.commit()

                logger.warning(
                    "Outbox retry scheduled. event_id=%s attempt=%s "
                    "delay=%s seconds",
                    event_data["event_id"],
                    attempts,
                    retry_delay,
                )

            except Exception:
                db.rollback()
                raise

    def run_forever(self, poll_interval_seconds: int = 2):

        logger.info(
            "Outbox worker started. worker_id=%s",
            WORKER_ID,
        )

        while True:
            try:
                processed = self.process_one_event()

                if not processed:
                    time.sleep(poll_interval_seconds)

            except Exception:
                logger.exception("Unexpected outbox worker error.")
                time.sleep(poll_interval_seconds)
