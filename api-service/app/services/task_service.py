"""Business logic layer for task management with Transactional Outbox event publishing."""

from sqlalchemy.orm import Session

from app.exceptions import NotFoundException, ValidationException
from app.logging.json_logger import get_logger
from app.messaging.rabbitmq_publisher import RabbitMQPublisher
from app.models.task import Task
from app.repositories.outbox_repository import OutboxRepository
from app.repositories.task_repository import TaskRepository
from app.repositories.user_repository import UserRepository
from app.schemas.common import PaginationMeta
from app.schemas.task import TaskCreate, TaskUpdate
from common.constants.messaging import (
    ROUTING_KEY_TASK_CREATED,
    ROUTING_KEY_TASK_UPDATED,
    TaskStatus,
)
from common.events.task_events import build_task_created_event, build_task_updated_event

logger = get_logger(__name__)


class TaskService:
    """Orchestrates task CRUD operations, atomic outbox staging, and RabbitMQ publishing."""

    def __init__(
        self,
        session: Session,
        *,
        publisher: RabbitMQPublisher,
        task_repository: TaskRepository | None = None,
        user_repository: UserRepository | None = None,
        outbox_repository: OutboxRepository | None = None,
    ) -> None:
        self.session = session
        self.publisher = publisher
        self.task_repository = task_repository or TaskRepository(session)
        self.user_repository = user_repository or UserRepository(session)
        self.outbox_repository = outbox_repository or OutboxRepository(session)

    def _dispatch_outbox_event(self, *, event_id: str, event_type: str, routing_key: str, payload: dict) -> None:
        """Attempt immediate confirmed publication; leave event pending for OutboxRelay on failure."""
        try:
            self.publisher.publish(routing_key=routing_key, payload=payload)
            self.outbox_repository.mark_published(event_id)
            self.session.commit()
        except Exception as exc:
            self.session.rollback()
            try:
                self.outbox_repository.record_failure(event_id, type(exc).__name__)
                self.session.commit()
            except Exception:
                self.session.rollback()
            logger.error(
                "Immediate event publish failed; event retained in outbox for retry",
                extra={
                    "event_id": event_id,
                    "event_type": event_type,
                    "task_id": payload.get("task_id"),
                    "error_code": type(exc).__name__,
                },
            )

    def create_task(self, payload: TaskCreate, *, requesting_user_id: int) -> Task:
        """Validate assignee, persist task + outbox event atomically, and publish TaskCreatedEvent."""
        assignee = self.user_repository.get_by_id(payload.assigned_to)
        if assignee is None:
            raise ValidationException(
                f"Assigned user with ID {payload.assigned_to} does not exist.",
                error_code="INVALID_ASSIGNED_USER",
            )

        # Single atomic DB transaction covering task insertion and outbox event staging
        task = self.task_repository.create(
            title=payload.title,
            description=payload.description,
            status=payload.status,
            assigned_to_user_id=payload.assigned_to,
        )

        event = build_task_created_event(
            task_id=task.id,
            title=task.title,
            assigned_to_user_id=task.assigned_to_user_id,
            status=task.status,
        )
        event_payload = event.model_dump(mode="json")

        self.outbox_repository.add_event(
            event_id=event.event_id,
            event_type=event.event_type,
            routing_key=ROUTING_KEY_TASK_CREATED,
            payload=event_payload,
        )
        self.session.commit()

        logger.info(
            "Created task and staged TaskCreatedEvent in outbox",
            extra={
                "task_id": task.id,
                "user_id": requesting_user_id,
                "assigned_to_user_id": task.assigned_to_user_id,
                "event_id": event.event_id,
            },
        )

        # Immediate publish attempt without waiting for background worker processing
        self._dispatch_outbox_event(
            event_id=event.event_id,
            event_type=event.event_type,
            routing_key=ROUTING_KEY_TASK_CREATED,
            payload=event_payload,
        )
        return task

    def get_task(self, task_id: int) -> Task:
        """Retrieve a task by ID or raise NotFoundException."""
        task = self.task_repository.get_by_id(task_id)
        if task is None:
            raise NotFoundException(
                f"Task with ID {task_id} was not found.",
                error_code="TASK_NOT_FOUND",
            )
        return task

    def list_tasks(
        self,
        *,
        page: int = 1,
        limit: int = 10,
        status: TaskStatus | None = None,
        assigned_to: int | None = None,
    ) -> tuple[list[Task], PaginationMeta]:
        """Return dynamically filtered, paginated tasks with pagination metadata."""
        items, total = self.task_repository.list_tasks(
            page=page,
            limit=limit,
            status=status,
            assigned_to=assigned_to,
        )
        pagination = PaginationMeta.build(page=page, limit=limit, total_items=total)
        return items, pagination

    def update_task(self, task_id: int, payload: TaskUpdate, *, requesting_user_id: int) -> Task:
        """Update task fields + stage TaskUpdatedEvent atomically, then publish to RabbitMQ."""
        task = self.get_task(task_id)

        fields_to_update: dict[str, object] = {}
        if "title" in payload.model_fields_set and payload.title is not None:
            fields_to_update["title"] = payload.title
        if "description" in payload.model_fields_set:
            fields_to_update["description"] = payload.description
        if "status" in payload.model_fields_set and payload.status is not None:
            fields_to_update["status"] = payload.status

        if not fields_to_update:
            raise ValidationException(
                "At least one field (title, description, or status) must be provided.",
                error_code="VALIDATION_ERROR",
            )

        updated_task = self.task_repository.update(task, fields_to_update=fields_to_update)

        event = build_task_updated_event(
            task_id=updated_task.id,
            new_status=updated_task.status,
            title=updated_task.title,
            assigned_to_user_id=updated_task.assigned_to_user_id,
        )
        event_payload = event.model_dump(mode="json")

        self.outbox_repository.add_event(
            event_id=event.event_id,
            event_type=event.event_type,
            routing_key=ROUTING_KEY_TASK_UPDATED,
            payload=event_payload,
        )
        self.session.commit()

        logger.info(
            "Updated task and staged TaskUpdatedEvent in outbox",
            extra={
                "task_id": updated_task.id,
                "user_id": requesting_user_id,
                "new_status": updated_task.status.value,
                "event_id": event.event_id,
            },
        )

        self._dispatch_outbox_event(
            event_id=event.event_id,
            event_type=event.event_type,
            routing_key=ROUTING_KEY_TASK_UPDATED,
            payload=event_payload,
        )
        return updated_task

    def delete_task(self, task_id: int, *, requesting_user_id: int) -> None:
        """Delete an existing task permanently."""
        task = self.get_task(task_id)
        self.task_repository.delete(task)
        self.session.commit()
        logger.info(
            "Deleted task",
            extra={"task_id": task_id, "user_id": requesting_user_id},
        )
