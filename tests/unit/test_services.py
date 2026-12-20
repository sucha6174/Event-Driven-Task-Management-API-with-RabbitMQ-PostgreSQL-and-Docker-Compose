"""Unit tests for UserService and TaskService using mocked repositories and publisher."""

from datetime import datetime, timezone
from unittest.mock import MagicMock

import pytest

from app.exceptions import ConflictException, MessageQueueException, NotFoundException, ValidationException
from app.models.task import Task
from app.models.user import User
from app.schemas.task import TaskCreate, TaskUpdate
from app.schemas.user import UserCreate
from app.services.task_service import TaskService
from app.services.user_service import UserService
from common.constants.messaging import (
    EVENT_TYPE_TASK_CREATED,
    EVENT_TYPE_TASK_UPDATED,
    ROUTING_KEY_TASK_CREATED,
    ROUTING_KEY_TASK_UPDATED,
    TaskStatus,
)

pytestmark = pytest.mark.unit


def _make_user(user_id: int = 1, username: str = "alice_dev", email: str = "alice@example.com") -> User:
    return User(id=user_id, username=username, email=email, created_at=datetime.now(timezone.utc))


def _make_task(
    task_id: int = 10,
    title: str = "Build event pipeline",
    status: TaskStatus = TaskStatus.PENDING,
    assigned_to_user_id: int = 1,
) -> Task:
    now = datetime.now(timezone.utc)
    return Task(
        id=task_id,
        title=title,
        description="Task description",
        status=status,
        assigned_to_user_id=assigned_to_user_id,
        created_at=now,
        updated_at=now,
    )


class TestUserService:
    def test_create_user_commits_when_unique(self) -> None:
        session = MagicMock()
        repo = MagicMock()
        repo.get_by_username.return_value = None
        repo.get_by_email.return_value = None
        expected = _make_user()
        repo.create.return_value = expected

        service = UserService(session=session, user_repository=repo)
        result = service.create_user(UserCreate(username="alice_dev", email="alice@example.com"))

        assert result.id == expected.id
        session.commit.assert_called_once()

    def test_create_user_raises_conflict_on_duplicate_username(self) -> None:
        session = MagicMock()
        repo = MagicMock()
        repo.get_by_username.return_value = _make_user()

        service = UserService(session=session, user_repository=repo)
        with pytest.raises(ConflictException) as exc_info:
            service.create_user(UserCreate(username="alice_dev", email="new@example.com"))

        assert exc_info.value.error_code == "DUPLICATE_USERNAME"
        repo.create.assert_not_called()

    def test_create_user_raises_conflict_on_duplicate_email(self) -> None:
        session = MagicMock()
        repo = MagicMock()
        repo.get_by_username.return_value = None
        repo.get_by_email.return_value = _make_user()

        service = UserService(session=session, user_repository=repo)
        with pytest.raises(ConflictException) as exc_info:
            service.create_user(UserCreate(username="new_user", email="alice@example.com"))

        assert exc_info.value.error_code == "DUPLICATE_EMAIL"
        repo.create.assert_not_called()

    def test_get_user_not_found_raises(self) -> None:
        repo = MagicMock()
        repo.get_by_id.return_value = None
        service = UserService(session=MagicMock(), user_repository=repo)

        with pytest.raises(NotFoundException):
            service.get_user(42)


class TestTaskService:
    def test_create_task_stages_outbox_and_publishes_event(self) -> None:
        session = MagicMock()
        publisher = MagicMock()
        user_repo = MagicMock()
        task_repo = MagicMock()
        outbox_repo = MagicMock()

        user_repo.get_by_id.return_value = _make_user(1)
        created_task = _make_task(task_id=7, title="Deploy RabbitMQ", assigned_to_user_id=1)
        task_repo.create.return_value = created_task

        service = TaskService(
            session=session,
            publisher=publisher,
            task_repository=task_repo,
            user_repository=user_repo,
            outbox_repository=outbox_repo,
        )

        result = service.create_task(
            TaskCreate(title="Deploy RabbitMQ", assigned_to=1),
            requesting_user_id=1,
        )

        assert result.id == 7
        outbox_repo.add_event.assert_called_once()
        staged_kwargs = outbox_repo.add_event.call_args.kwargs
        assert staged_kwargs["event_type"] == EVENT_TYPE_TASK_CREATED
        assert staged_kwargs["routing_key"] == ROUTING_KEY_TASK_CREATED
        assert staged_kwargs["payload"]["task_id"] == 7
        assert staged_kwargs["payload"]["title"] == "Deploy RabbitMQ"
        assert staged_kwargs["payload"]["assigned_to_user_id"] == 1

        publisher.publish.assert_called_once()
        outbox_repo.mark_published.assert_called_once_with(staged_kwargs["event_id"])

    def test_create_task_rejects_missing_assignee(self) -> None:
        user_repo = MagicMock()
        user_repo.get_by_id.return_value = None
        task_repo = MagicMock()
        publisher = MagicMock()

        service = TaskService(
            session=MagicMock(),
            publisher=publisher,
            task_repository=task_repo,
            user_repository=user_repo,
            outbox_repository=MagicMock(),
        )

        with pytest.raises(ValidationException) as exc_info:
            service.create_task(TaskCreate(title="Invalid assignee", assigned_to=999), requesting_user_id=1)

        assert exc_info.value.error_code == "INVALID_ASSIGNED_USER"
        task_repo.create.assert_not_called()
        publisher.publish.assert_not_called()

    def test_create_task_retains_event_in_outbox_when_mq_down(self) -> None:
        session = MagicMock()
        publisher = MagicMock()
        publisher.publish.side_effect = MessageQueueException("broker offline")
        user_repo = MagicMock()
        user_repo.get_by_id.return_value = _make_user(1)
        task_repo = MagicMock()
        task_repo.create.return_value = _make_task(task_id=12)
        outbox_repo = MagicMock()

        service = TaskService(
            session=session,
            publisher=publisher,
            task_repository=task_repo,
            user_repository=user_repo,
            outbox_repository=outbox_repo,
        )

        result = service.create_task(
            TaskCreate(title="Broker outage test", assigned_to=1),
            requesting_user_id=1,
        )

        assert result.id == 12
        outbox_repo.add_event.assert_called_once()
        outbox_repo.mark_published.assert_not_called()
        outbox_repo.record_failure.assert_called_once()

    def test_update_task_stages_and_publishes_task_updated_event(self) -> None:
        session = MagicMock()
        publisher = MagicMock()
        task_repo = MagicMock()
        outbox_repo = MagicMock()

        existing = _make_task(task_id=5, status=TaskStatus.PENDING)
        updated = _make_task(task_id=5, status=TaskStatus.COMPLETED)
        task_repo.get_by_id.return_value = existing
        task_repo.update.return_value = updated

        service = TaskService(
            session=session,
            publisher=publisher,
            task_repository=task_repo,
            user_repository=MagicMock(),
            outbox_repository=outbox_repo,
        )

        result = service.update_task(
            5,
            TaskUpdate(status=TaskStatus.COMPLETED),
            requesting_user_id=1,
        )

        assert result.status == TaskStatus.COMPLETED
        staged = outbox_repo.add_event.call_args.kwargs
        assert staged["event_type"] == EVENT_TYPE_TASK_UPDATED
        assert staged["routing_key"] == ROUTING_KEY_TASK_UPDATED
        assert staged["payload"]["task_id"] == 5
        assert staged["payload"]["new_status"] == "completed"
        publisher.publish.assert_called_once()

    def test_delete_task_not_found_raises(self) -> None:
        task_repo = MagicMock()
        task_repo.get_by_id.return_value = None
        service = TaskService(
            session=MagicMock(),
            publisher=MagicMock(),
            task_repository=task_repo,
            user_repository=MagicMock(),
            outbox_repository=MagicMock(),
        )

        with pytest.raises(NotFoundException):
            service.delete_task(99, requesting_user_id=1)
