"""Pydantic schemas for Task requests and responses."""

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.schemas.common import PaginationMeta
from common.constants.messaging import TaskStatus


class TaskCreate(BaseModel):
    """Payload for POST /api/tasks."""

    model_config = ConfigDict(str_strip_whitespace=True)

    title: str = Field(..., min_length=5, max_length=100, description="Task title (5-100 chars).")
    description: str | None = Field(
        default=None,
        max_length=500,
        description="Optional task description (max 500 chars).",
    )
    status: TaskStatus = Field(
        default=TaskStatus.PENDING,
        description="Task status: pending, in-progress, or completed.",
    )
    assigned_to: int = Field(..., ge=1, description="Existing user ID assigned to this task.")

    @field_validator("title")
    @classmethod
    def validate_title(cls, value: str) -> str:
        trimmed = value.strip()
        if len(trimmed) < 5 or len(trimmed) > 100:
            raise ValueError("Title must be between 5 and 100 characters.")
        return trimmed


class TaskUpdate(BaseModel):
    """Payload for PUT /api/tasks/{id}."""

    model_config = ConfigDict(str_strip_whitespace=True)

    title: str | None = Field(default=None, min_length=5, max_length=100)
    description: str | None = Field(default=None, max_length=500)
    status: TaskStatus | None = None

    @field_validator("title")
    @classmethod
    def validate_title(cls, value: str | None) -> str | None:
        if value is None:
            return None
        trimmed = value.strip()
        if len(trimmed) < 5 or len(trimmed) > 100:
            raise ValueError("Title must be between 5 and 100 characters.")
        return trimmed

    @model_validator(mode="after")
    def require_at_least_one_field(self) -> "TaskUpdate":
        if not self.model_fields_set:
            raise ValueError("At least one field (title, description, or status) must be provided.")
        if "title" in self.model_fields_set and self.title is None:
            raise ValueError("Title cannot be null when provided.")
        if "status" in self.model_fields_set and self.status is None:
            raise ValueError("Status cannot be null when provided.")
        return self


class TaskResponse(BaseModel):
    """Response representation of a Task."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    title: str
    description: str | None
    status: TaskStatus
    assigned_to_user_id: int
    created_at: datetime
    updated_at: datetime


class TaskListResponse(BaseModel):
    """Paginated response for GET /api/tasks."""

    items: list[TaskResponse]
    pagination: PaginationMeta
