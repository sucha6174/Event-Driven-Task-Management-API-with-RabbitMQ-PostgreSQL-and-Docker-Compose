"""Pydantic schemas for User requests and responses."""

from datetime import datetime

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator

from app.schemas.common import PaginationMeta


class UserCreate(BaseModel):
    """Payload for POST /api/users."""

    model_config = ConfigDict(str_strip_whitespace=True)

    username: str = Field(..., min_length=3, max_length=50, description="Unique username (3-50 chars).")
    email: EmailStr = Field(..., description="Unique valid email address.")

    @field_validator("username")
    @classmethod
    def validate_username_length(cls, value: str) -> str:
        trimmed = value.strip()
        if len(trimmed) < 3 or len(trimmed) > 50:
            raise ValueError("Username must be between 3 and 50 characters.")
        return trimmed

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value: EmailStr) -> str:
        return str(value).strip().lower()


class UserResponse(BaseModel):
    """Response representation of a User."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    username: str
    email: str
    created_at: datetime


class UserListResponse(BaseModel):
    """Paginated response for GET /api/users."""

    items: list[UserResponse]
    pagination: PaginationMeta
