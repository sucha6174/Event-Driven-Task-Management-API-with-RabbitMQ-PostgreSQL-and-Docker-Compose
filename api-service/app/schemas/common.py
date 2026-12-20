"""Shared API response schemas (pagination and standardized errors)."""

from math import ceil

from pydantic import BaseModel, Field


class ErrorResponse(BaseModel):
    """Standardized JSON error response schema for all 4xx/5xx responses."""

    error_code: str = Field(..., examples=["VALIDATION_ERROR"])
    message: str = Field(..., examples=["The provided input is invalid."])


class PaginationMeta(BaseModel):
    """Metadata describing a paginated list response."""

    page: int = Field(..., ge=1)
    limit: int = Field(..., ge=1, le=100)
    total_items: int = Field(..., ge=0)
    total_pages: int = Field(..., ge=0)
    has_next: bool
    has_previous: bool

    @classmethod
    def build(cls, *, page: int, limit: int, total_items: int) -> "PaginationMeta":
        total_pages = ceil(total_items / limit) if total_items > 0 else 0
        return cls(
            page=page,
            limit=limit,
            total_items=total_items,
            total_pages=total_pages,
            has_next=page < total_pages,
            has_previous=page > 1 and total_pages > 0,
        )
