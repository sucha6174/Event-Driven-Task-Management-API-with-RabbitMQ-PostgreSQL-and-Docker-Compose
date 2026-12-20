"""Data access layer for Task entities."""

from datetime import datetime, timezone

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session

from app.exceptions import ConflictException, DatabaseException, ValidationException
from app.models.task import Task
from common.constants.messaging import TaskStatus


def _extract_pgcode(exc: IntegrityError) -> str | None:
    orig = getattr(exc, "orig", None)
    return getattr(orig, "pgcode", None)


class TaskRepository:
    """Repository encapsulating all SQLAlchemy operations for tasks."""

    def __init__(self, session: Session) -> None:
        self.session = session

    def get_by_id(self, task_id: int) -> Task | None:
        """Return a task by primary key, or None if not found."""
        try:
            stmt = select(Task).where(Task.id == task_id)
            return self.session.execute(stmt).scalar_one_or_none()
        except SQLAlchemyError as exc:
            raise DatabaseException("Failed to retrieve task.") from exc

    def list_tasks(
        self,
        *,
        page: int,
        limit: int,
        status: TaskStatus | None = None,
        assigned_to: int | None = None,
    ) -> tuple[list[Task], int]:
        """Return dynamically filtered, paginated tasks and total matching count."""
        try:
            filters = []
            if status is not None:
                filters.append(Task.status == status)
            if assigned_to is not None:
                filters.append(Task.assigned_to_user_id == assigned_to)

            count_stmt = select(func.count(Task.id))
            query_stmt = select(Task)
            if filters:
                count_stmt = count_stmt.where(*filters)
                query_stmt = query_stmt.where(*filters)

            total = self.session.execute(count_stmt).scalar_one()
            offset = (page - 1) * limit
            query_stmt = query_stmt.order_by(Task.id.asc()).offset(offset).limit(limit)
            items = list(self.session.execute(query_stmt).scalars().all())
            return items, int(total)
        except SQLAlchemyError as exc:
            raise DatabaseException("Failed to list tasks.") from exc

    def create(
        self,
        *,
        title: str,
        description: str | None,
        status: TaskStatus,
        assigned_to_user_id: int,
    ) -> Task:
        """Persist a new task within the active transaction and flush to assign an ID."""
        task = Task(
            title=title,
            description=description,
            status=status,
            assigned_to_user_id=assigned_to_user_id,
        )
        try:
            self.session.add(task)
            self.session.flush()
            self.session.refresh(task)
            return task
        except IntegrityError as exc:
            self.session.rollback()
            pgcode = _extract_pgcode(exc)
            message = str(getattr(exc, "orig", exc)).lower()
            if pgcode == "23503" or "foreign key" in message:
                raise ValidationException(
                    f"Assigned user with ID {assigned_to_user_id} does not exist.",
                    error_code="INVALID_ASSIGNED_USER",
                ) from exc
            if pgcode == "23505" or "unique" in message:
                raise ConflictException("A conflicting task record already exists.") from exc
            raise ValidationException("Task data violates database constraints.") from exc
        except SQLAlchemyError as exc:
            self.session.rollback()
            raise DatabaseException("Failed to create task.") from exc

    def update(
        self,
        task: Task,
        *,
        fields_to_update: dict[str, object],
    ) -> Task:
        """Apply partial updates to an attached Task entity and flush."""
        try:
            for field_name, value in fields_to_update.items():
                setattr(task, field_name, value)
            task.updated_at = datetime.now(timezone.utc)
            self.session.flush()
            self.session.refresh(task)
            return task
        except IntegrityError as exc:
            self.session.rollback()
            raise ValidationException("Updated task data violates database constraints.") from exc
        except SQLAlchemyError as exc:
            self.session.rollback()
            raise DatabaseException("Failed to update task.") from exc

    def delete(self, task: Task) -> None:
        """Delete an attached Task entity within the active transaction."""
        try:
            self.session.delete(task)
            self.session.flush()
        except SQLAlchemyError as exc:
            self.session.rollback()
            raise DatabaseException("Failed to delete task.") from exc
