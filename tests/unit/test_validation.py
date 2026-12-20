"""Unit tests for User and Task Pydantic validation schemas."""

from pydantic import ValidationError
import pytest

from app.schemas.task import TaskCreate, TaskUpdate
from app.schemas.user import UserCreate
from common.constants.messaging import TaskStatus

pytestmark = pytest.mark.unit


class TestUserValidation:
    def test_valid_user_normalizes_email_and_trims_username(self) -> None:
        user = UserCreate(username="  dev_user  ", email="  Dev.User@Example.COM  ")
        assert user.username == "dev_user"
        assert user.email == "dev.user@example.com"

    @pytest.mark.parametrize("bad_username", ["", "ab", "  a  ", "u" * 51])
    def test_invalid_username_length_raises(self, bad_username: str) -> None:
        with pytest.raises(ValidationError):
            UserCreate(username=bad_username, email="valid@example.com")

    @pytest.mark.parametrize("bad_email", ["", "not-an-email", "user@", "@example.com", "a@b"])
    def test_invalid_email_format_raises(self, bad_email: str) -> None:
        with pytest.raises(ValidationError):
            UserCreate(username="valid_user", email=bad_email)


class TestTaskValidation:
    def test_valid_task_defaults_to_pending_status(self) -> None:
        task = TaskCreate(title="Implement caching", assigned_to=1)
        assert task.status == TaskStatus.PENDING
        assert task.description is None
        assert task.assigned_to == 1

    @pytest.mark.parametrize("bad_title", ["", "abcd", "  hi  ", "t" * 101])
    def test_invalid_title_length_raises(self, bad_title: str) -> None:
        with pytest.raises(ValidationError):
            TaskCreate(title=bad_title, assigned_to=1)

    def test_description_exceeding_max_length_raises(self) -> None:
        with pytest.raises(ValidationError):
            TaskCreate(title="Valid task title", description="d" * 501, assigned_to=1)

    def test_invalid_task_status_raises(self) -> None:
        with pytest.raises(ValidationError):
            TaskCreate(title="Valid task title", status="archived", assigned_to=1)  # type: ignore[arg-type]

    @pytest.mark.parametrize("bad_assignee", [0, -1])
    def test_invalid_assigned_to_raises(self, bad_assignee: int) -> None:
        with pytest.raises(ValidationError):
            TaskCreate(title="Valid task title", assigned_to=bad_assignee)

    def test_task_update_requires_at_least_one_field(self) -> None:
        with pytest.raises(ValidationError):
            TaskUpdate()

    def test_task_update_rejects_null_status(self) -> None:
        with pytest.raises(ValidationError):
            TaskUpdate(status=None)

    def test_task_update_allows_partial_status_update(self) -> None:
        update = TaskUpdate(status=TaskStatus.COMPLETED)
        assert update.status == TaskStatus.COMPLETED
        assert "title" not in update.model_fields_set
