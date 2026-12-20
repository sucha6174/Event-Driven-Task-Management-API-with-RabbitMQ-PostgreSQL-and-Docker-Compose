"""Health check endpoint actively probing PostgreSQL and RabbitMQ."""

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse

from app.database.session import check_database_health

router = APIRouter(tags=["Health"])


@router.get("/health", summary="Check API, database, and message queue health")
def health_check(request: Request) -> JSONResponse:
    db_healthy = check_database_health()
    publisher = request.app.state.publisher
    mq_healthy = publisher.check_health() if publisher is not None else False

    overall_healthy = db_healthy and mq_healthy
    status_code = 200 if overall_healthy else 503

    return JSONResponse(
        status_code=status_code,
        content={
            "status": "healthy" if overall_healthy else "degraded",
            "service": "api-service",
            "dependencies": {
                "database": "healthy" if db_healthy else "unhealthy",
                "message_queue": "healthy" if mq_healthy else "unhealthy",
            },
        },
    )
