"""Idempotency stores ensuring duplicate RabbitMQ deliveries are processed once."""

from typing import Protocol

import psycopg2

from app.config import WorkerSettings
from app.logging.json_logger import get_logger

logger = get_logger(__name__)


class IdempotencyStore(Protocol):
    """Protocol for tracking already-processed event IDs."""

    def claim_event(self, *, event_id: str, event_type: str, task_id: int | None) -> bool:
        """Return True if newly claimed, or False if already processed."""


class InMemoryIdempotencyStore:
    """In-memory idempotency store used for unit tests or standalone runs."""

    def __init__(self) -> None:
        self._processed: set[str] = set()

    def claim_event(self, *, event_id: str, event_type: str, task_id: int | None) -> bool:
        if event_id in self._processed:
            return False
        self._processed.add(event_id)
        return True


class PostgresIdempotencyStore:
    """Durable idempotency store backed by PostgreSQL's processed_events table."""

    def __init__(self, settings: WorkerSettings) -> None:
        self.settings = settings
        self._conn: psycopg2.extensions.connection | None = None

    def _ensure_connection(self) -> psycopg2.extensions.connection:
        if self._conn is None or self._conn.closed != 0:
            self._conn = psycopg2.connect(
                host=self.settings.db_host,
                port=self.settings.db_port,
                user=self.settings.db_user,
                password=self.settings.db_password,
                dbname=self.settings.db_name,
                connect_timeout=5,
            )
            self._conn.autocommit = True
        return self._conn

    def claim_event(self, *, event_id: str, event_type: str, task_id: int | None) -> bool:
        """Atomically record event_id in processed_events; returns False on duplicate."""
        conn = self._ensure_connection()
        try:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    INSERT INTO processed_events (event_id, event_type, task_id)
                    VALUES (%s, %s, %s)
                    ON CONFLICT (event_id) DO NOTHING
                    RETURNING event_id
                    """,
                    (event_id, event_type, task_id),
                )
                inserted = cur.fetchone() is not None
            return inserted
        except psycopg2.Error:
            self.close()
            raise

    def close(self) -> None:
        if self._conn is not None and self._conn.closed == 0:
            try:
                self._conn.close()
            except Exception:
                pass
        self._conn = None
