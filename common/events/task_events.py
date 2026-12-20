"""Factory helpers for constructing standardized task domain events."""

from datetime import datetime, timezone
from uuid import uuid4

from common.constants.messaging import (
    EVENT_TYPE_TASK_CREATED,
    EVENT_TYPE_TASK_UPDATED,
    EVENT_VERSION,
    TaskStatus,
)
from common.schemas.events import TaskCreatedEvent, TaskUpdatedEvent


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def build_task_created_event(
    *,
    task_id: int,
    title: str,
    assigned_to_user_id: int,
    status: TaskStatus | str = TaskStatus.PENDING,
    event_id: str | None = None,
    timestamp: datetime | None = None,
    source: str = "api-service",
) -> TaskCreatedEvent:
    """Build a validated TaskCreatedEvent payload."""
    return TaskCreatedEvent(
        event_id=event_id or str(uuid4()),
        event_type=EVENT_TYPE_TASK_CREATED,
        event_version=EVENT_VERSION,
        timestamp=timestamp or _utc_now(),
        source=source,
        task_id=task_id,
        title=title,
        assigned_to_user_id=assigned_to_user_id,
        status=TaskStatus(status),
    )


def build_task_updated_event(
    *,
    task_id: int,
    new_status: TaskStatus | str,
    title: str | None = None,
    assigned_to_user_id: int | None = None,
    event_id: str | None = None,
    timestamp: datetime | None = None,
    source: str = "api-service",
) -> TaskUpdatedEvent:
    """Build a validated TaskUpdatedEvent payload."""
    return TaskUpdatedEvent(
        event_id=event_id or str(uuid4()),
        event_type=EVENT_TYPE_TASK_UPDATED,
        event_version=EVENT_VERSION,
        timestamp=timestamp or _utc_now(),
        source=source,
        task_id=task_id,
        new_status=TaskStatus(new_status),
        title=title,
        assigned_to_user_id=assigned_to_user_id,
    )
