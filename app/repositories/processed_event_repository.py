from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session
from app.models.processed_event import ProcessedEvent


class ProcessedEventRepository:
    def __init__(self, db: Session):
        self.db = db

    def mark_processed(
        self,
        consumer_name: str,
        event_id: str,
    ) -> bool:
        """
        Atomically register an event as processed.

        Returns:
            True: This consumer registered the event for the first time.
            False: This consumer has already registered this event.

        Does not commit. The caller controls the transaction.
        """

        statement = (
            insert(ProcessedEvent)
            .values(
                consumer_name=consumer_name,
                event_id=event_id,
            )
            .on_conflict_do_nothing(
                index_elements=[
                    "consumer_name",
                    "event_id",
                ]
            )
            .returning(ProcessedEvent.id)
        )

        inserted_id = self.db.execute(statement).scalar_one_or_none()

        return inserted_id is not None
