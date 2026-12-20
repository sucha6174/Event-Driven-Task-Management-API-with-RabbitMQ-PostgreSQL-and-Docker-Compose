"""Business logic layer for user management."""

from sqlalchemy.orm import Session

from app.exceptions import ConflictException, NotFoundException
from app.logging.json_logger import get_logger
from app.models.user import User
from app.repositories.user_repository import UserRepository
from app.schemas.common import PaginationMeta
from app.schemas.user import UserCreate

logger = get_logger(__name__)


class UserService:
    """Coordinates validation, uniqueness checks, and persistence for users."""

    def __init__(self, session: Session, user_repository: UserRepository | None = None) -> None:
        self.session = session
        self.user_repository = user_repository or UserRepository(session)

    def create_user(self, payload: UserCreate) -> User:
        """Create a new user after checking username and email uniqueness."""
        if self.user_repository.get_by_username(payload.username) is not None:
            raise ConflictException(
                f"Username '{payload.username}' is already taken.",
                error_code="DUPLICATE_USERNAME",
            )

        if self.user_repository.get_by_email(payload.email) is not None:
            raise ConflictException(
                f"Email '{payload.email}' is already registered.",
                error_code="DUPLICATE_EMAIL",
            )

        user = self.user_repository.create(username=payload.username, email=payload.email)
        self.session.commit()
        logger.info(
            "Created user",
            extra={"user_id": user.id, "username": user.username},
        )
        return user

    def get_user(self, user_id: int) -> User:
        """Retrieve a user by ID or raise NotFoundException."""
        user = self.user_repository.get_by_id(user_id)
        if user is None:
            raise NotFoundException(
                f"User with ID {user_id} was not found.",
                error_code="USER_NOT_FOUND",
            )
        return user

    def list_users(self, *, page: int = 1, limit: int = 10) -> tuple[list[User], PaginationMeta]:
        """Return a paginated list of users with pagination metadata."""
        items, total = self.user_repository.list_users(page=page, limit=limit)
        pagination = PaginationMeta.build(page=page, limit=limit, total_items=total)
        return items, pagination
