"""Task REST API endpoints."""

from fastapi import APIRouter, Depends, Path, Query, Request, Response, status
from sqlalchemy.orm import Session

from app.database.session import get_db
from app.middleware.auth import require_user_id
from app.schemas.common import ErrorResponse
from app.schemas.task import TaskCreate, TaskListResponse, TaskResponse, TaskUpdate
from app.services.task_service import TaskService
from common.constants.messaging import TaskStatus

router = APIRouter(prefix="/api/tasks", tags=["Tasks"])


def get_task_service(request: Request, db: Session = Depends(get_db)) -> TaskService:
    return TaskService(session=db, publisher=request.app.state.publisher)


@router.post(
    "",
    response_model=TaskResponse,
    status_code=status.HTTP_201_CREATED,
    responses={
        400: {"model": ErrorResponse, "description": "Validation error or invalid assignee"},
        401: {"model": ErrorResponse, "description": "Missing or invalid X-User-ID header"},
    },
    summary="Create a new task and publish TaskCreatedEvent",
)
def create_task(
    payload: TaskCreate,
    requesting_user_id: int = Depends(require_user_id),
    service: TaskService = Depends(get_task_service),
) -> TaskResponse:
    task = service.create_task(payload, requesting_user_id=requesting_user_id)
    return TaskResponse.model_validate(task)


@router.get(
    "",
    response_model=TaskListResponse,
    status_code=status.HTTP_200_OK,
    responses={400: {"model": ErrorResponse, "description": "Invalid query parameter"}},
    summary="List tasks with pagination and optional status/assigned_to filters",
)
def list_tasks(
    page: int = Query(default=1, ge=1, description="Page number (1-indexed)"),
    limit: int = Query(default=10, ge=1, le=100, description="Items per page (1-100)"),
    task_status: TaskStatus | None = Query(default=None, alias="status", description="Filter by status"),
    assigned_to: int | None = Query(default=None, ge=1, description="Filter by assigned user ID"),
    service: TaskService = Depends(get_task_service),
) -> TaskListResponse:
    tasks, pagination = service.list_tasks(
        page=page,
        limit=limit,
        status=task_status,
        assigned_to=assigned_to,
    )
    return TaskListResponse(
        items=[TaskResponse.model_validate(t) for t in tasks],
        pagination=pagination,
    )


@router.get(
    "/{task_id}",
    response_model=TaskResponse,
    status_code=status.HTTP_200_OK,
    responses={
        400: {"model": ErrorResponse, "description": "Invalid task ID"},
        404: {"model": ErrorResponse, "description": "Task not found"},
    },
    summary="Retrieve a task by ID",
)
def get_task(
    task_id: int = Path(..., ge=1, description="Task ID"),
    service: TaskService = Depends(get_task_service),
) -> TaskResponse:
    task = service.get_task(task_id)
    return TaskResponse.model_validate(task)


@router.put(
    "/{task_id}",
    response_model=TaskResponse,
    status_code=status.HTTP_200_OK,
    responses={
        400: {"model": ErrorResponse, "description": "Validation error"},
        401: {"model": ErrorResponse, "description": "Missing or invalid X-User-ID header"},
        404: {"model": ErrorResponse, "description": "Task not found"},
    },
    summary="Update a task and publish TaskUpdatedEvent",
)
def update_task(
    payload: TaskUpdate,
    task_id: int = Path(..., ge=1, description="Task ID"),
    requesting_user_id: int = Depends(require_user_id),
    service: TaskService = Depends(get_task_service),
) -> TaskResponse:
    task = service.update_task(task_id, payload, requesting_user_id=requesting_user_id)
    return TaskResponse.model_validate(task)


@router.delete(
    "/{task_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    responses={
        400: {"model": ErrorResponse, "description": "Invalid task ID"},
        401: {"model": ErrorResponse, "description": "Missing or invalid X-User-ID header"},
        404: {"model": ErrorResponse, "description": "Task not found"},
    },
    summary="Delete a task",
)
def delete_task(
    task_id: int = Path(..., ge=1, description="Task ID"),
    requesting_user_id: int = Depends(require_user_id),
    service: TaskService = Depends(get_task_service),
) -> Response:
    service.delete_task(task_id, requesting_user_id=requesting_user_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
