from datetime import datetime, timezone, timedelta
from typing import Any
from sqlalchemy import select, update, and_, or_, case
from sqlalchemy.orm import Session
from app.models.outbox_event import OutboxEvent


class OutboxRepository:

    def __init__(self, db: Session):
        self.db = db

    def create_event(
        self,
        event_id: str,
        event_type: str,
        aggregate_id: int,
        payload: dict[str, Any],
    ) -> OutboxEvent:

        event = OutboxEvent(
            event_id=event_id,
            event_type=event_type,
            aggregate_id=aggregate_id,
            payload=payload,
        )

        self.db.add(event)
        self.db.flush()

        return event

    def claim_events(
        self,
        worker_id: str,
        batch_size: int = 10,
        lease_seconds: int = 60,
    ) -> list[OutboxEvent]:

        now = datetime.now(timezone.utc)

        eligible_events = or_(
            OutboxEvent.status == "PENDING",
            and_(
                OutboxEvent.status == "PROCESSING",
                OutboxEvent.lease_expires_at <= now,
            ),
        )

        statement = (
            select(OutboxEvent)
            .where(
                eligible_events,
                OutboxEvent.available_at <= now,
                OutboxEvent.attempts < OutboxEvent.max_attempts,
            )
            .order_by(
                OutboxEvent.created_at,
                OutboxEvent.id,
            )
            .limit(batch_size)
            .with_for_update(skip_locked=True)
        )

        events = list(self.db.scalars(statement).all())

        for event in events:
            event.status = "PROCESSING"
            event.locked_by = worker_id
            event.lease_expires_at = (
                now + timedelta(seconds=lease_seconds)
            )
            event.attempts += 1
            event.fencing_token += 1

        self.db.flush()

        return events

    def mark_published(
        self,
        event_id: str,
        worker_id: str,
        fencing_token: int,
    ) -> bool:

        now = datetime.now(timezone.utc)

        statement = (
            update(OutboxEvent)
            .where(
                OutboxEvent.event_id == event_id,
                OutboxEvent.status == "PROCESSING",
                OutboxEvent.locked_by == worker_id,
                OutboxEvent.fencing_token == fencing_token,
                OutboxEvent.lease_expires_at > now,
            )
            .values(
                status="PUBLISHED",
                published_at=now,
                locked_by=None,
                lease_expires_at=None,
                last_error=None,
                updated_at=now,
            )
            .execution_options(synchronize_session=False)
        )

        result = self.db.execute(statement)

        return result.rowcount == 1

    def schedule_retry(
        self,
        event_id: str,
        worker_id: str,
        fencing_token: int,
        error: str,
        retry_delay_seconds: int = 30,
    ) -> bool:

        now = datetime.now(timezone.utc)

        statement = (
            update(OutboxEvent)
            .where(
                OutboxEvent.event_id == event_id,
                OutboxEvent.status == "PROCESSING",
                OutboxEvent.locked_by == worker_id,
                OutboxEvent.fencing_token == fencing_token,
                OutboxEvent.lease_expires_at > now,
            )
            .values(
                status=case(
                (
                  OutboxEvent.attempts >= OutboxEvent.max_attempts,
                  "FAILED",
                 ),
                else_="PENDING",
                ),
                available_at=(
                    now + timedelta(seconds=retry_delay_seconds)
                ),
                locked_by=None,
                lease_expires_at=None,
                last_error=error,
                updated_at=now,
            )
            .execution_options(synchronize_session=False)
        )

        result = self.db.execute(statement)

        return result.rowcount == 1

    def mark_failed(
        self,
        event_id: str,
        worker_id: str,
        fencing_token: int,
        error: str,
    ) -> bool:

        now = datetime.now(timezone.utc)

        statement = (
            update(OutboxEvent)
            .where(
                OutboxEvent.event_id == event_id,
                OutboxEvent.status == "PROCESSING",
                OutboxEvent.locked_by == worker_id,
                OutboxEvent.fencing_token == fencing_token,
                OutboxEvent.lease_expires_at > now,
            )
            .values(
                status="FAILED",
                locked_by=None,
                lease_expires_at=None,
                last_error=error,
                updated_at=now,
            )
            .execution_options(synchronize_session=False)
        )

        result = self.db.execute(statement)

        return result.rowcount == 1

    def fail_exhausted_events(self) -> int:

        now = datetime.now(timezone.utc)

        statement = (
            update(OutboxEvent)
            .where(
                OutboxEvent.status == "PROCESSING",
                OutboxEvent.lease_expires_at <= now,
                OutboxEvent.attempts >= OutboxEvent.max_attempts,
            )
            .values(
                status="FAILED",
                locked_by=None,
                lease_expires_at=None,
                last_error="Maximum attempts exhausted after lease expiration.",
                updated_at=now,
            )
            .execution_options(synchronize_session=False)
        )

        result = self.db.execute(statement)

        return result.rowcount
