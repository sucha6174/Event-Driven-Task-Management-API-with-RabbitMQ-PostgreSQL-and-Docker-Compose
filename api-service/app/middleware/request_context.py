"""Request correlation ID middleware and structured HTTP access logging."""

import time
from uuid import uuid4

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import Response

from app.logging.json_logger import get_logger, request_id_ctx, user_id_ctx

logger = get_logger("api.access")


class RequestContextMiddleware(BaseHTTPMiddleware):
    """Attaches a unique X-Request-ID and emits structured JSON request logs."""

    async def dispatch(self, request: Request, call_next) -> Response:
        req_id = request.headers.get("X-Request-ID") or str(uuid4())
        request.state.request_id = req_id
        token_req = request_id_ctx.set(req_id)
        token_user = user_id_ctx.set(None)
        start = time.perf_counter()

        try:
            response = await call_next(request)
            duration_ms = round((time.perf_counter() - start) * 1000, 2)
            response.headers["X-Request-ID"] = req_id
            logger.info(
                "HTTP request completed",
                extra={
                    "method": request.method,
                    "path": request.url.path,
                    "status_code": response.status_code,
                    "duration_ms": duration_ms,
                },
            )
            return response
        finally:
            request_id_ctx.reset(token_req)
            user_id_ctx.reset(token_user)
