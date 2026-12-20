"""Shared messaging topology constants and domain enumerations."""

from enum import Enum

DEFAULT_EXCHANGE_NAME = "task_events_exchange"
DEFAULT_QUEUE_NAME = "task_events_queue"
DEFAULT_DLX_NAME = "task_events_dlx"
DEFAULT_DLQ_NAME = "task_events_dlq"

ROUTING_KEY_TASK_CREATED = "task.created"
ROUTING_KEY_TASK_UPDATED = "task.updated"
ROUTING_KEY_TASK_ALL = "task.*"
ROUTING_KEY_TASK_DLQ = "task.dead"

EVENT_TYPE_TASK_CREATED = "TaskCreatedEvent"
EVENT_TYPE_TASK_UPDATED = "TaskUpdatedEvent"
EVENT_VERSION = "1.0"


class TaskStatus(str, Enum):
    """Allowed lifecycle states for a task."""

    PENDING = "pending"
    IN_PROGRESS = "in-progress"
    COMPLETED = "completed"
