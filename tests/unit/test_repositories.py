"""Unit tests for UserRepository, TaskRepository, and OutboxRepository using SQLite."""

from sqlalchemy import create_engine, event
from sqlalchemy.orm import Session, sessionmaker
import pytest

from app.exceptions import ConflictException, ValidationException
from app.models.base import Base
from app.repositories.outbox_repository import OutboxRepository
from app.repositories.task_repository import TaskRepository
from app.repositories.user_repository import UserRepository
from common.constants.messaging import TaskStatus

pytestmark = pytest.mark.unit


@pytest.fixture()
def db_session() -> Session:
    engine = create_engine("sqlite:///:memory:", future=True)

    @event.listens_for(engine, "connect")
    def _enable_sqlite_fk(dbapi_conn, _connection_record) -> None:
        dbapi_conn.create_function("char_length", 1, lambda value: len(value) if value is not None else None)
        cursor = dbapi_conn.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)
    session = factory()
    try:
        yield session
    finally:
        session.close()
        engine.dispose()


class TestUserRepository:
    def test_create_retrieve_and_paginate_users(self, db_session: Session) -> None:
        repo = UserRepository(db_session)
        u1 = repo.create(username="alpha", email="alpha@example.com")
        repo.create(username="beta_user", email="beta@example.com")
        repo.create(username="gamma_user", email="gamma@example.com")
        db_session.commit()

        assert repo.get_by_id(u1.id) is not None
        assert repo.get_by_username("alpha") is not None
        assert repo.get_by_email("beta@example.com") is not None
        assert repo.get_by_id(999) is None

        items, total = repo.list_users(page=1, limit=2)
        assert total == 3
        assert len(items) == 2

    def test_duplicate_username_raises_conflict(self, db_session: Session) -> None:
        repo = UserRepository(db_session)
        repo.create(username="duplicate_me", email="first@example.com")
        db_session.commit()

        with pytest.raises(ConflictException):
            repo.create(username="duplicate_me", email="second@example.com")

    def test_duplicate_email_raises_conflict(self, db_session: Session) -> None:
        repo = UserRepository(db_session)
        repo.create(username="first_user", email="dup@example.com")
        db_session.commit()

        with pytest.raises(ConflictException):
            repo.create(username="second_user", email="dup@example.com")


class TestTaskRepository:
    def test_create_filter_update_and_delete_tasks(self, db_session: Session) -> None:
        user_repo = UserRepository(db_session)
        task_repo = TaskRepository(db_session)

        user1 = user_repo.create(username="user_one", email="one@example.com")
        user2 = user_repo.create(username="user_two", email="two@example.com")
        db_session.commit()

        t1 = task_repo.create(
            title="First task",
            description="Pending for user one",
            status=TaskStatus.PENDING,
            assigned_to_user_id=user1.id,
        )
        task_repo.create(
            title="Second task",
            description="Completed for user one",
            status=TaskStatus.COMPLETED,
            assigned_to_user_id=user1.id,
        )
        task_repo.create(
            title="Third task",
            description="Pending for user two",
            status=TaskStatus.PENDING,
            assigned_to_user_id=user2.id,
        )
        db_session.commit()

        items, total = task_repo.list_tasks(page=1, limit=10, status=TaskStatus.PENDING)
        assert total == 2
        assert len(items) == 2

        items, total = task_repo.list_tasks(
            page=1,
            limit=10,
            status=TaskStatus.PENDING,
            assigned_to=user1.id,
        )
        assert total == 1
        assert items[0].id == t1.id

        updated = task_repo.update(t1, fields_to_update={"status": TaskStatus.IN_PROGRESS})
        db_session.commit()
        assert updated.status == TaskStatus.IN_PROGRESS

        task_repo.delete(updated)
        db_session.commit()
        assert task_repo.get_by_id(t1.id) is None

    def test_invalid_foreign_key_raises_validation_exception(self, db_session: Session) -> None:
        task_repo = TaskRepository(db_session)
        with pytest.raises(ValidationException):
            task_repo.create(
                title="Orphan task",
                description=None,
                status=TaskStatus.PENDING,
                assigned_to_user_id=9999,
            )


class TestOutboxRepository:
    def test_stage_fetch_mark_published_and_record_failure(self, db_session: Session) -> None:
        repo = OutboxRepository(db_session)
        repo.add_event(
            event_id="evt-001",
            event_type="TaskCreatedEvent",
            routing_key="task.created",
            payload={"event_id": "evt-001", "task_id": 1},
        )
        db_session.commit()

        pending = repo.get_pending_events()
        assert len(pending) == 1

        repo.record_failure("evt-001", "ConnectionError", max_attempts=3)
        db_session.commit()
        pending = repo.get_pending_events()
        assert pending[0].attempts == 1
        assert pending[0].status == "pending"

        repo.mark_published("evt-001")
        db_session.commit()
        assert repo.get_pending_events() == []
