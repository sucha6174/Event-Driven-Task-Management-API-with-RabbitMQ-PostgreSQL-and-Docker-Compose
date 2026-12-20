"""Data access layer for User entities."""

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session

from app.exceptions import ConflictException, DatabaseException
from app.models.user import User


def _extract_pgcode(exc: IntegrityError) -> str | None:
    orig = getattr(exc, "orig", None)
    return getattr(orig, "pgcode", None)


class UserRepository:
    """Repository encapsulating all SQLAlchemy operations for users."""

    def __init__(self, session: Session) -> None:
        self.session = session

    def get_by_id(self, user_id: int) -> User | None:
        """Return a user by primary key, or None if not found."""
        try:
            stmt = select(User).where(User.id == user_id)
            return self.session.execute(stmt).scalar_one_or_none()
        except SQLAlchemyError as exc:
            raise DatabaseException("Failed to retrieve user.") from exc

    def get_by_username(self, username: str) -> User | None:
        """Return a user matching username, or None."""
        try:
            stmt = select(User).where(User.username == username)
            return self.session.execute(stmt).scalar_one_or_none()
        except SQLAlchemyError as exc:
            raise DatabaseException("Failed to query user by username.") from exc

    def get_by_email(self, email: str) -> User | None:
        """Return a user matching email, or None."""
        try:
            stmt = select(User).where(User.email == email)
            return self.session.execute(stmt).scalar_one_or_none()
        except SQLAlchemyError as exc:
            raise DatabaseException("Failed to query user by email.") from exc

    def list_users(self, *, page: int, limit: int) -> tuple[list[User], int]:
        """Return a page of users along with the total record count."""
        try:
            total = self.session.execute(select(func.count(User.id))).scalar_one()
            offset = (page - 1) * limit
            stmt = select(User).order_by(User.id.asc()).offset(offset).limit(limit)
            items = list(self.session.execute(stmt).scalars().all())
            return items, int(total)
        except SQLAlchemyError as exc:
            raise DatabaseException("Failed to list users.") from exc

    def create(self, *, username: str, email: str) -> User:
        """Persist a new user and flush to assign an ID."""
        user = User(username=username, email=email)
        try:
            self.session.add(user)
            self.session.flush()
            self.session.refresh(user)
            return user
        except IntegrityError as exc:
            self.session.rollback()
            pgcode = _extract_pgcode(exc)
            message = str(getattr(exc, "orig", exc)).lower()
            if pgcode == "23505" or "unique" in message:
                if "username" in message:
                    raise ConflictException("Username is already taken.", error_code="DUPLICATE_USERNAME") from exc
                if "email" in message:
                    raise ConflictException("Email address is already registered.", error_code="DUPLICATE_EMAIL") from exc
                raise ConflictException("A user with those credentials already exists.") from exc
            raise DatabaseException("Failed to create user due to a data constraint error.") from exc
        except SQLAlchemyError as exc:
            self.session.rollback()
            raise DatabaseException("Failed to create user.") from exc
