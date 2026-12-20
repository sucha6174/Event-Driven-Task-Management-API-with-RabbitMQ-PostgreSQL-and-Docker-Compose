"""Custom X-User-ID authorization middleware and dependency for task mutations."""

import re

from fastapi import Header, Request
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.responses import JSONResponse, Response

from app.exceptions import UnauthorizedException
from app.logging.json_logger import get_logger, user_id_ctx

logger = get_logger(__name__)

_PROTECTED_METHODS = frozenset({"POST", "PUT", "DELETE"})
_PROTECTED_TASK_PATH = re.compile(r"^/api/tasks(?:/[^/]+)?/?$")
_POSITIVE_INT_PATTERN = re.compile(r"^[1-9][0-9]*$")


def validate_user_id_header(raw_header: str | None) -> int:
    """Validate that X-User-ID is present, non-empty, and a positive integer."""
    if raw_header is None:
        raise UnauthorizedException(
            "Missing required 'X-User-ID' header.",
            error_code="UNAUTHORIZED",
        )

    cleaned = raw_header.strip()
    if not cleaned:
        raise UnauthorizedException(
            "The 'X-User-ID' header cannot be empty.",
            error_code="UNAUTHORIZED",
        )

    if not _POSITIVE_INT_PATTERN.match(cleaned):
        raise UnauthorizedException(
            "The 'X-User-ID' header must be a valid positive integer.",
            error_code="UNAUTHORIZED",
        )

    return int(cleaned)


class XUserIDAuthMiddleware(BaseHTTPMiddleware):
    """Immediately rejects unauthenticated task mutation requests with HTTP 401."""

    async def dispatch(self, request: Request, call_next) -> Response:
        if request.method in _PROTECTED_METHODS and _PROTECTED_TASK_PATH.match(request.url.path):
            raw_user_id = request.headers.get("X-User-ID")
            try:
                user_id = validate_user_id_header(raw_user_id)
                request.state.user_id = user_id
                user_id_ctx.set(user_id)
            except UnauthorizedException as exc:
                logger.warning(
                    "Rejected unauthorized task mutation request",
                    extra={
                        "method": request.method,
                        "path": request.url.path,
                        "error_code": exc.error_code,
                    },
                )
                return JSONResponse(
                    status_code=exc.status_code,
                    content={
                        "error_code": exc.error_code,
                        "message": exc.message,
                    },
                )

        return await call_next(request)


def require_user_id(
    request: Request,
    x_user_id: str | None = Header(default=None, alias="X-User-ID", description="Authenticated user ID"),
) -> int:
    """FastAPI dependency returning the validated integer X-User-ID header value."""
    state_user_id = getattr(request.state, "user_id", None)
    if isinstance(state_user_id, int):
        return state_user_id
    user_id = validate_user_id_header(x_user_id)
    request.state.user_id = user_id
    user_id_ctx.set(user_id)
    return user_id
