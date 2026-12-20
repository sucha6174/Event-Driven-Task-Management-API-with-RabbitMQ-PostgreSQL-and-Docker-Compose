"""High-level task event consumer coordinator."""

from app.config import WorkerSettings
from app.database.idempotency_store import PostgresIdempotencyStore
from app.handlers.task_event_handler import TaskEventHandler
from app.messaging.rabbitmq_consumer import RabbitMQConsumer


class TaskConsumer:
    """Wires idempotency store, event handler, and RabbitMQ consumer lifecycle."""

    def __init__(self, settings: WorkerSettings) -> None:
        self.settings = settings
        self.idempotency_store = PostgresIdempotencyStore(settings)
        self.handler = TaskEventHandler(idempotency_store=self.idempotency_store)
        self.consumer = RabbitMQConsumer(settings=settings, handler=self.handler)

    def start(self) -> None:
        try:
            self.consumer.run()
        finally:
            self.idempotency_store.close()

    def stop(self) -> None:
        self.consumer.stop()
