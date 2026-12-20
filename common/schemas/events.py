"""Pydantic event schemas shared by the API producer and worker consumer."""

from datetime import datetime
from typing import Any, Literal, Union

from pydantic import BaseModel, ConfigDict, Field

from common.constants.messaging import (
    EVENT_TYPE_TASK_CREATED,
    EVENT_TYPE_TASK_UPDATED,
    EVENT_VERSION,
    TaskStatus,
)


class BaseEvent(BaseModel):
    """Standard event envelope shared across all domain events."""

    model_config = ConfigDict(extra="ignore")

    event_id: str = Field(..., min_length=1, max_length=36)
    event_type: str = Field(..., min_length=1, max_length=100)
    event_version: str = Field(default=EVENT_VERSION)
    timestamp: datetime
    source: str = Field(default="api-service")


class TaskCreatedEvent(BaseEvent):
    """Published when a new task is created and committed to PostgreSQL."""

    event_type: Literal[EVENT_TYPE_TASK_CREATED] = EVENT_TYPE_TASK_CREATED
    task_id: int = Field(..., ge=1)
    title: str = Field(..., min_length=5, max_length=100)
    assigned_to_user_id: int = Field(..., ge=1)
    status: TaskStatus = TaskStatus.PENDING


class TaskUpdatedEvent(BaseEvent):
    """Published when an existing task is updated and committed to PostgreSQL."""

    event_type: Literal[EVENT_TYPE_TASK_UPDATED] = EVENT_TYPE_TASK_UPDATED
    task_id: int = Field(..., ge=1)
    new_status: TaskStatus
    title: str | None = Field(default=None, min_length=5, max_length=100)
    assigned_to_user_id: int | None = Field(default=None, ge=1)


TaskEvent = Union[TaskCreatedEvent, TaskUpdatedEvent]


def parse_task_event(raw_payload: dict[str, Any]) -> TaskEvent:
    """Validate and deserialize a raw dictionary into a typed task event."""
    if not isinstance(raw_payload, dict):
        raise ValueError("Event payload must be a JSON object.")

    event_type = raw_payload.get("event_type")
    if event_type == EVENT_TYPE_TASK_CREATED:
        return TaskCreatedEvent.model_validate(raw_payload)
    if event_type == EVENT_TYPE_TASK_UPDATED:
        return TaskUpdatedEvent.model_validate(raw_payload)

    raise ValueError(f"Unsupported event_type: {event_type!r}")
