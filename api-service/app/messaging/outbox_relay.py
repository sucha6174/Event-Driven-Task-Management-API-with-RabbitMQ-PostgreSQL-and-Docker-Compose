"""Background relay that retries unpublished transactional outbox events."""

import threading
from typing import Callable

from sqlalchemy.orm import Session, sessionmaker

from app.logging.json_logger import get_logger
from app.messaging.rabbitmq_publisher import RabbitMQPublisher
from app.repositories.outbox_repository import OutboxRepository

logger = get_logger(__name__)


class OutboxRelay:
    """Periodically flushes pending outbox_events rows to RabbitMQ."""

    def __init__(
        self,
        *,
        session_factory: Callable[[], sessionmaker[Session]] | sessionmaker[Session],
        publisher: RabbitMQPublisher,
        interval_seconds: float = 5.0,
        batch_size: int = 50,
    ) -> None:
        self._session_factory = session_factory
        self._publisher = publisher
        self._interval_seconds = interval_seconds
        self._batch_size = batch_size
        self._stop_event = threading.Event()
        self._thread: threading.Thread | None = None

    def _get_session(self) -> Session:
        factory = self._session_factory() if callable(self._session_factory) and not isinstance(self._session_factory, sessionmaker) else self._session_factory
        return factory()

    def relay_once(self) -> int:
        """Attempt to publish a batch of pending outbox events. Returns published count."""
        published_count = 0
        session = self._get_session()
        try:
            outbox_repo = OutboxRepository(session)
            pending = outbox_repo.get_pending_events(limit=self._batch_size)
            for record in pending:
                try:
                    self._publisher.publish(
                        routing_key=record.routing_key,
                        payload=record.payload,
                    )
                    outbox_repo.mark_published(record.event_id)
                    session.commit()
                    published_count += 1
                except Exception as exc:
                    session.rollback()
                    outbox_repo.record_failure(record.event_id, type(exc).__name__)
                    session.commit()
                    logger.warning(
                        "Outbox relay deferred event publish",
                        extra={
                            "event_id": record.event_id,
                            "event_type": record.event_type,
                            "error_code": type(exc).__name__,
                        },
                    )
                    break
        except Exception as exc:
            session.rollback()
            logger.error(
                "Outbox relay cycle encountered an error",
                extra={"error_code": type(exc).__name__},
            )
        finally:
            session.close()
        return published_count

    def _run_loop(self) -> None:
        logger.info("Started transactional outbox relay loop")
        while not self._stop_event.wait(timeout=self._interval_seconds):
            self.relay_once()
        logger.info("Stopped transactional outbox relay loop")

    def start(self) -> None:
        if self._thread is not None and self._thread.is_alive():
            return
        self._stop_event.clear()
        self._thread = threading.Thread(target=self._run_loop, name="outbox-relay", daemon=True)
        self._thread.start()

    def stop(self, timeout: float = 5.0) -> None:
        self._stop_event.set()
        if self._thread is not None and self._thread.is_alive():
            self._thread.join(timeout=timeout)
