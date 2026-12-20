"""Event parsing, validation, idempotency checking, and structured logging handlers."""

import json
from typing import Any

from pydantic import ValidationError

from app.database.idempotency_store import IdempotencyStore, InMemoryIdempotencyStore
from app.logging.json_logger import get_logger
from common.schemas.events import TaskCreatedEvent, TaskUpdatedEvent, parse_task_event

logger = get_logger(__name__)


class NonRetryableEventError(Exception):
    """Raised for malformed or unsupported event payloads that must go straight to the DLQ."""


class TaskEventHandler:
    """Processes TaskCreatedEvent and TaskUpdatedEvent messages safely and idempotently."""

    def __init__(self, idempotency_store: IdempotencyStore | None = None) -> None:
        self.idempotency_store = idempotency_store or InMemoryIdempotencyStore()

    def handle_raw_message(self, raw_body: bytes) -> dict[str, Any]:
        """Decode, validate, deduplicate, and process a raw RabbitMQ message body."""
        try:
            decoded_text = raw_body.decode("utf-8")
            raw_payload = json.loads(decoded_text)
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            logger.error(
                "Received malformed JSON event payload",
                extra={"error_code": "INVALID_EVENT_JSON"},
            )
            raise NonRetryableEventError("Event body is not valid UTF-8 JSON.") from exc

        try:
            event = parse_task_event(raw_payload)
        except (ValueError, ValidationError) as exc:
            logger.error(
                "Received invalid or unsupported event schema",
                extra={
                    "error_code": "INVALID_EVENT_SCHEMA",
                    "event_type": raw_payload.get("event_type") if isinstance(raw_payload, dict) else None,
                },
            )
            raise NonRetryableEventError("Event payload failed schema validation.") from exc

        newly_claimed = self.idempotency_store.claim_event(
            event_id=event.event_id,
            event_type=event.event_type,
            task_id=event.task_id,
        )
        if not newly_claimed:
            logger.info(
                "Skipping duplicate event delivery",
                extra={
                    "event_id": event.event_id,
                    "event_type": event.event_type,
                    "task_id": event.task_id,
                },
            )
            return {"status": "duplicate", "event_id": event.event_id, "event_type": event.event_type}

        if isinstance(event, TaskCreatedEvent):
            logger.info(
                "Processed TaskCreatedEvent",
                extra={
                    "event_id": event.event_id,
                    "event_type": event.event_type,
                    "task_id": event.task_id,
                    "title": event.title,
                    "assigned_to_user_id": event.assigned_to_user_id,
                    "user_id": event.assigned_to_user_id,
                    "task_status": event.status.value,
                    "event_timestamp": event.timestamp.isoformat(),
                },
            )
            return {
                "status": "processed",
                "event_id": event.event_id,
                "event_type": event.event_type,
                "task_id": event.task_id,
            }

        if isinstance(event, TaskUpdatedEvent):
            logger.info(
                "Processed TaskUpdatedEvent",
                extra={
                    "event_id": event.event_id,
                    "event_type": event.event_type,
                    "task_id": event.task_id,
                    "new_status": event.new_status.value,
                    "assigned_to_user_id": event.assigned_to_user_id,
                    "event_timestamp": event.timestamp.isoformat(),
                },
            )
            return {
                "status": "processed",
                "event_id": event.event_id,
                "event_type": event.event_type,
                "task_id": event.task_id,
            }

        raise NonRetryableEventError(f"Unhandled event class: {type(event).__name__}")
