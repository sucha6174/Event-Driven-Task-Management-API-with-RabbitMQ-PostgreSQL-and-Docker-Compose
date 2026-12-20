"""User REST API endpoints."""

from fastapi import APIRouter, Depends, Path, Query, status
from sqlalchemy.orm import Session

from app.database.session import get_db
from app.schemas.common import ErrorResponse
from app.schemas.user import UserCreate, UserListResponse, UserResponse
from app.services.user_service import UserService

router = APIRouter(prefix="/api/users", tags=["Users"])


def get_user_service(db: Session = Depends(get_db)) -> UserService:
    return UserService(session=db)


@router.post(
    "",
    response_model=UserResponse,
    status_code=status.HTTP_201_CREATED,
    responses={
        400: {"model": ErrorResponse, "description": "Validation error"},
        409: {"model": ErrorResponse, "description": "Duplicate username or email"},
    },
    summary="Create a new user",
)
def create_user(
    payload: UserCreate,
    service: UserService = Depends(get_user_service),
) -> UserResponse:
    user = service.create_user(payload)
    return UserResponse.model_validate(user)


@router.get(
    "",
    response_model=UserListResponse,
    status_code=status.HTTP_200_OK,
    responses={400: {"model": ErrorResponse, "description": "Invalid pagination parameter"}},
    summary="List users with pagination",
)
def list_users(
    page: int = Query(default=1, ge=1, description="Page number (1-indexed)"),
    limit: int = Query(default=10, ge=1, le=100, description="Items per page (1-100)"),
    service: UserService = Depends(get_user_service),
) -> UserListResponse:
    users, pagination = service.list_users(page=page, limit=limit)
    return UserListResponse(
        items=[UserResponse.model_validate(u) for u in users],
        pagination=pagination,
    )


@router.get(
    "/{user_id}",
    response_model=UserResponse,
    status_code=status.HTTP_200_OK,
    responses={
        400: {"model": ErrorResponse, "description": "Invalid user ID"},
        404: {"model": ErrorResponse, "description": "User not found"},
    },
    summary="Retrieve a user by ID",
)
def get_user(
    user_id: int = Path(..., ge=1, description="User ID"),
    service: UserService = Depends(get_user_service),
) -> UserResponse:
    user = service.get_user(user_id)
    return UserResponse.model_validate(user)
