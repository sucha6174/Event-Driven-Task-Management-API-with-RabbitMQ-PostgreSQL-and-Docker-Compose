"""Data access layer for transactional outbox events."""

from datetime import datetime, timezone
from typing import Any

from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.exceptions import DatabaseException
from app.models.outbox_event import OutboxEvent


class OutboxRepository:
    """Persists and tracks domain events inside the PostgreSQL transactional outbox."""

    def __init__(self, session: Session) -> None:
        self.session = session

    def add_event(
        self,
        *,
        event_id: str,
        event_type: str,
        routing_key: str,
        payload: dict[str, Any],
    ) -> OutboxEvent:
        """Stage an outbox record within the caller's active database transaction."""
        record = OutboxEvent(
            event_id=event_id,
            event_type=event_type,
            routing_key=routing_key,
            payload=payload,
            status="pending",
            attempts=0,
        )
        try:
            self.session.add(record)
            self.session.flush()
            return record
        except SQLAlchemyError as exc:
            self.session.rollback()
            raise DatabaseException("Failed to persist outbox event.") from exc

    def get_pending_events(self, *, limit: int = 50, max_attempts: int = 10) -> list[OutboxEvent]:
        """Fetch unpublished outbox events ordered chronologically for relay."""
        try:
            stmt = (
                select(OutboxEvent)
                .where(OutboxEvent.status == "pending", OutboxEvent.attempts < max_attempts)
                .order_by(OutboxEvent.id.asc())
                .limit(limit)
            )
            return list(self.session.execute(stmt).scalars().all())
        except SQLAlchemyError as exc:
            raise DatabaseException("Failed to query pending outbox events.") from exc

    def mark_published(self, event_id: str) -> None:
        """Mark an outbox event as successfully confirmed by RabbitMQ."""
        try:
            stmt = select(OutboxEvent).where(OutboxEvent.event_id == event_id)
            record = self.session.execute(stmt).scalar_one_or_none()
            if record is not None:
                record.status = "published"
                record.attempts += 1
                record.last_error = None
                record.published_at = datetime.now(timezone.utc)
                self.session.flush()
        except SQLAlchemyError as exc:
            raise DatabaseException("Failed to mark outbox event as published.") from exc

    def record_failure(self, event_id: str, error_message: str, *, max_attempts: int = 10) -> None:
        """Increment retry attempts and store a safe error summary."""
        try:
            stmt = select(OutboxEvent).where(OutboxEvent.event_id == event_id)
            record = self.session.execute(stmt).scalar_one_or_none()
            if record is not None:
                record.attempts += 1
                record.last_error = error_message[:500]
                if record.attempts >= max_attempts:
                    record.status = "failed"
                self.session.flush()
        except SQLAlchemyError as exc:
            raise DatabaseException("Failed to update outbox event failure state.") from exc
