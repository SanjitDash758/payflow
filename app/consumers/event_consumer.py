
import logging
from typing import Any, Callable

from sqlalchemy.orm import Session

from app.core.database import SessionLocal
from app.repositories.processed_event_repository import (
    ProcessedEventRepository,
)


logger = logging.getLogger(__name__)

EventHandler = Callable[[Session, dict[str, Any]], None]
SessionFactory = Callable[[], Session]


class EventConsumer:
    def __init__(
        self,
        consumer_name: str,
        handlers: dict[str, EventHandler],
        session_factory: SessionFactory | None = None,
    ):
        self.consumer_name = consumer_name
        self.handlers = handlers
        self.session_factory = session_factory or SessionLocal

    def consume(
        self,
        event_id: str,
        event_type: str,
        payload: dict[str, Any],
    ) -> bool:

        handler = self.handlers.get(event_type)

        if handler is None:
            raise ValueError(
                f"No handler registered for event type: {event_type}"
            )

        with self.session_factory() as db:
            try:
                processed_repo = ProcessedEventRepository(db)

                is_new_event = processed_repo.mark_processed(
                    consumer_name=self.consumer_name,
                    event_id=event_id,
                )

                if not is_new_event:
                    db.rollback()

                    logger.info(
                        "Duplicate event ignored. consumer=%s event_id=%s",
                        self.consumer_name,
                        event_id,
                    )
                    return False

                # Business changes must use this same session.
                handler(db, payload)

                # Commit deduplication and business changes together.
                db.commit()

                logger.info(
                    "Event processed successfully. consumer=%s event_id=%s",
                    self.consumer_name,
                    event_id,
                )
                return True

            except Exception:
                db.rollback()

                logger.exception(
                    "Event processing failed. consumer=%s event_id=%s",
                    self.consumer_name,
                    event_id,
                )
                raise
