"""Thread-safe RabbitMQ publisher with publisher confirms, retries, and active health checks."""

import json
import threading
import time
from typing import Any

import pika
from pika.exceptions import AMQPError, UnroutableError

from app.config import Settings
from app.exceptions import MessageQueueException
from app.logging.json_logger import get_logger
from common.constants.messaging import ROUTING_KEY_TASK_ALL, ROUTING_KEY_TASK_DLQ

logger = get_logger(__name__)


class RabbitMQPublisher:
    """Publishes durable, confirmed JSON domain events to a RabbitMQ topic exchange."""

    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self._lock = threading.Lock()
        self._connection: pika.BlockingConnection | None = None
        self._channel: pika.adapters.blocking_connection.BlockingChannel | None = None

    def _build_connection_parameters(self) -> pika.ConnectionParameters:
        credentials = pika.PlainCredentials(self.settings.mq_user, self.settings.mq_password)
        return pika.ConnectionParameters(
            host=self.settings.mq_host,
            port=self.settings.mq_port,
            virtual_host=self.settings.mq_vhost,
            credentials=credentials,
            heartbeat=self.settings.mq_heartbeat,
            blocked_connection_timeout=10,
            socket_timeout=5,
            connection_attempts=1,
        )

    def _declare_topology(self, channel: pika.adapters.blocking_connection.BlockingChannel) -> None:
        """Declare durable DLX, DLQ, main topic exchange, main queue, and bindings."""
        channel.exchange_declare(
            exchange=self.settings.mq_dlx,
            exchange_type="direct",
            durable=True,
        )
        channel.queue_declare(
            queue=self.settings.mq_dlq,
            durable=True,
        )
        channel.queue_bind(
            queue=self.settings.mq_dlq,
            exchange=self.settings.mq_dlx,
            routing_key=ROUTING_KEY_TASK_DLQ,
        )

        channel.exchange_declare(
            exchange=self.settings.mq_exchange,
            exchange_type="topic",
            durable=True,
        )
        channel.queue_declare(
            queue=self.settings.mq_queue,
            durable=True,
            arguments={
                "x-dead-letter-exchange": self.settings.mq_dlx,
                "x-dead-letter-routing-key": ROUTING_KEY_TASK_DLQ,
            },
        )
        channel.queue_bind(
            queue=self.settings.mq_queue,
            exchange=self.settings.mq_exchange,
            routing_key=ROUTING_KEY_TASK_ALL,
        )

    def _reset_connection_unlocked(self) -> None:
        if self._channel is not None:
            try:
                if self._channel.is_open:
                    self._channel.close()
            except Exception:
                pass
        if self._connection is not None:
            try:
                if self._connection.is_open:
                    self._connection.close()
            except Exception:
                pass
        self._channel = None
        self._connection = None

    def _ensure_connected_unlocked(self) -> pika.adapters.blocking_connection.BlockingChannel:
        if (
            self._connection is not None
            and self._connection.is_open
            and self._channel is not None
            and self._channel.is_open
        ):
            return self._channel

        self._reset_connection_unlocked()
        params = self._build_connection_parameters()
        connection = pika.BlockingConnection(params)
        channel = connection.channel()
        self._declare_topology(channel)
        channel.confirm_delivery()

        self._connection = connection
        self._channel = channel
        logger.info(
            "Connected to RabbitMQ broker",
            extra={
                "mq_host": self.settings.mq_host,
                "mq_exchange": self.settings.mq_exchange,
                "mq_queue": self.settings.mq_queue,
            },
        )
        return channel

    def connect_with_retry(self, max_retries: int | None = None) -> bool:
        """Establish an initial connection with bounded exponential backoff."""
        retries = max_retries if max_retries is not None else self.settings.mq_connection_retries
        delay = self.settings.mq_retry_delay_seconds

        for attempt in range(1, retries + 1):
            try:
                with self._lock:
                    self._ensure_connected_unlocked()
                return True
            except Exception as exc:
                logger.warning(
                    "RabbitMQ connection attempt failed",
                    extra={
                        "attempt": attempt,
                        "max_retries": retries,
                        "retry_delay_seconds": delay,
                        "error_code": type(exc).__name__,
                    },
                )
                if attempt < retries:
                    time.sleep(min(delay, 10.0))
                    delay = min(delay * 1.5, 10.0)
        return False

    def publish(self, *, routing_key: str, payload: dict[str, Any]) -> None:
        """Publish a persistent JSON event and wait for broker confirmation."""
        body = json.dumps(payload, default=str).encode("utf-8")
        event_id = str(payload.get("event_id", ""))
        event_type = str(payload.get("event_type", "UnknownEvent"))
        properties = pika.BasicProperties(
            content_type="application/json",
            content_encoding="utf-8",
            delivery_mode=pika.DeliveryMode.Persistent,
            message_id=event_id,
            type=event_type,
        )

        last_error: Exception | None = None
        for attempt in range(1, 3):
            try:
                with self._lock:
                    channel = self._ensure_connected_unlocked()
                    channel.basic_publish(
                        exchange=self.settings.mq_exchange,
                        routing_key=routing_key,
                        body=body,
                        properties=properties,
                        mandatory=True,
                    )
                logger.info(
                    "Published domain event to RabbitMQ",
                    extra={
                        "event_id": event_id,
                        "event_type": event_type,
                        "routing_key": routing_key,
                        "task_id": payload.get("task_id"),
                    },
                )
                return
            except UnroutableError as exc:
                last_error = exc
                logger.error(
                    "RabbitMQ rejected unroutable event",
                    extra={
                        "event_id": event_id,
                        "event_type": event_type,
                        "routing_key": routing_key,
                        "error_code": "UNROUTABLE_EVENT",
                    },
                )
                break
            except (AMQPError, OSError) as exc:
                last_error = exc
                with self._lock:
                    self._reset_connection_unlocked()
                logger.warning(
                    "RabbitMQ publish attempt failed; retrying connection",
                    extra={
                        "attempt": attempt,
                        "event_id": event_id,
                        "event_type": event_type,
                        "error_code": type(exc).__name__,
                    },
                )

        raise MessageQueueException(
            f"Failed to publish event {event_id} to RabbitMQ.",
            error_code="MESSAGE_QUEUE_PUBLISH_FAILED",
        ) from last_error

    def check_health(self) -> bool:
        """Actively verify RabbitMQ broker liveness via a passive exchange declaration."""
        try:
            with self._lock:
                channel = self._ensure_connected_unlocked()
                channel.exchange_declare(
                    exchange=self.settings.mq_exchange,
                    exchange_type="topic",
                    durable=True,
                    passive=True,
                )
                return True
        except Exception:
            with self._lock:
                self._reset_connection_unlocked()
            return False

    def close(self) -> None:
        """Cleanly close the active RabbitMQ channel and connection."""
        with self._lock:
            self._reset_connection_unlocked()
        logger.info("Closed RabbitMQ publisher connection")
