
import logging
import threading
import time
from typing import Callable

from sqlalchemy.orm import Session

from app.core.database import SessionLocal
from app.repositories.outbox_repository import OutboxRepository


logger = logging.getLogger(__name__)

SessionFactory = Callable[[], Session]

DEFAULT_POLL_INTERVAL_SECONDS = 30


class OutboxMaintenanceWorker:

    def __init__(
        self,
        session_factory: SessionFactory | None = None,
        poll_interval_seconds: int = DEFAULT_POLL_INTERVAL_SECONDS,
    ):
        if poll_interval_seconds <= 0:
            raise ValueError(
                "poll_interval_seconds must be greater than zero."
            )

        self.session_factory = session_factory or SessionLocal
        self.poll_interval_seconds = poll_interval_seconds
        self._stop_event = threading.Event()

    def process_once(self) -> int:
        with self.session_factory() as db:
            try:
                repo = OutboxRepository(db)

                finalized_count = repo.fail_exhausted_events()

                db.commit()

                if finalized_count > 0:
                    logger.warning(
                        "Finalized exhausted Outbox events. count=%s",
                        finalized_count,
                    )

                return finalized_count

            except Exception:
                db.rollback()
                logger.exception(
                    "Outbox maintenance operation failed."
                )
                raise

    def stop(self) -> None:
        """Request graceful shutdown."""
        self._stop_event.set()

    def run_forever(
        self,
        poll_interval_seconds: int | None = None,
    ) -> None:
        interval = (
            poll_interval_seconds
            if poll_interval_seconds is not None
            else self.poll_interval_seconds
        )

        if interval <= 0:
            raise ValueError(
                "poll_interval_seconds must be greater than zero."
            )

        self._stop_event.clear()

        logger.info("Outbox maintenance worker started.")

        try:
            while not self._stop_event.is_set():
                try:
                    self.process_once()
                except Exception:
                    logger.exception(
                        "Unexpected Outbox maintenance worker error."
                    )

                self._stop_event.wait(interval)

        finally:
            logger.info("Outbox maintenance worker stopped.")
