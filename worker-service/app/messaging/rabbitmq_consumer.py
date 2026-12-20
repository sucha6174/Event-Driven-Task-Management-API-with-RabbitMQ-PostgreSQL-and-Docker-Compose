"""Resilient RabbitMQ consumer with durable topology, manual ack, retries, and DLQ routing."""

from pathlib import Path
import threading
import time

import pika
from pika.exceptions import AMQPError

from app.config import WorkerSettings
from app.handlers.task_event_handler import NonRetryableEventError, TaskEventHandler
from app.logging.json_logger import get_logger
from common.constants.messaging import ROUTING_KEY_TASK_ALL, ROUTING_KEY_TASK_DLQ

logger = get_logger(__name__)


class RabbitMQConsumer:
    """Connects to RabbitMQ, declares durable topology, and dispatches deliveries."""

    def __init__(self, settings: WorkerSettings, handler: TaskEventHandler) -> None:
        self.settings = settings
        self.handler = handler
        self._stop_event = threading.Event()
        self._connection: pika.BlockingConnection | None = None
        self._channel: pika.adapters.blocking_connection.BlockingChannel | None = None

    def _build_parameters(self) -> pika.ConnectionParameters:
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
        channel.exchange_declare(
            exchange=self.settings.mq_dlx,
            exchange_type="direct",
            durable=True,
        )
        channel.queue_declare(queue=self.settings.mq_dlq, durable=True)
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
        channel.basic_qos(prefetch_count=self.settings.prefetch_count)

    def _touch_heartbeat(self) -> None:
        try:
            heartbeat_path = Path(self.settings.heartbeat_file)
            heartbeat_path.parent.mkdir(parents=True, exist_ok=True)
            heartbeat_path.write_text(str(time.time()), encoding="utf-8")
        except OSError:
            pass

    def _handle_delivery(
        self,
        channel: pika.adapters.blocking_connection.BlockingChannel,
        method: pika.spec.Basic.Deliver,
        properties: pika.spec.BasicProperties,
        body: bytes,
    ) -> None:
        headers = dict(properties.headers or {})
        retry_count = int(headers.get("x-retry-count", 0))

        try:
            self.handler.handle_raw_message(body)
            channel.basic_ack(delivery_tag=method.delivery_tag)
            self._touch_heartbeat()
        except NonRetryableEventError as exc:
            logger.error(
                "Sending non-retryable message to dead-letter queue",
                extra={
                    "routing_key": method.routing_key,
                    "error_code": "DEAD_LETTERED",
                    "reason": str(exc),
                },
            )
            channel.basic_nack(delivery_tag=method.delivery_tag, requeue=False)
        except Exception as exc:
            if retry_count < self.settings.max_retries:
                next_retry = retry_count + 1
                headers["x-retry-count"] = next_retry
                logger.warning(
                    "Transient event processing failure; republishing for retry",
                    extra={
                        "routing_key": method.routing_key,
                        "retry_attempt": next_retry,
                        "max_retries": self.settings.max_retries,
                        "error_code": type(exc).__name__,
                    },
                )
                retry_properties = pika.BasicProperties(
                    content_type=properties.content_type or "application/json",
                    content_encoding=properties.content_encoding or "utf-8",
                    delivery_mode=pika.DeliveryMode.Persistent,
                    message_id=properties.message_id,
                    type=properties.type,
                    headers=headers,
                )
                channel.basic_publish(
                    exchange=self.settings.mq_exchange,
                    routing_key=method.routing_key,
                    body=body,
                    properties=retry_properties,
                )
                channel.basic_ack(delivery_tag=method.delivery_tag)
            else:
                logger.error(
                    "Exhausted retries; sending message to dead-letter queue",
                    extra={
                        "routing_key": method.routing_key,
                        "retry_attempt": retry_count,
                        "error_code": "MAX_RETRIES_EXCEEDED",
                        "exception_type": type(exc).__name__,
                    },
                )
                channel.basic_nack(delivery_tag=method.delivery_tag, requeue=False)

    def _close_connection(self) -> None:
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

    def run(self) -> None:
        """Continuously connect, consume events, and reconnect automatically on outages."""
        delay = self.settings.mq_retry_delay_seconds

        while not self._stop_event.is_set():
            try:
                connection = pika.BlockingConnection(self._build_parameters())
                channel = connection.channel()
                self._declare_topology(channel)
                self._connection = connection
                self._channel = channel

                channel.basic_consume(
                    queue=self.settings.mq_queue,
                    on_message_callback=self._handle_delivery,
                    auto_ack=False,
                )

                logger.info(
                    "Worker connected to RabbitMQ and awaiting events",
                    extra={
                        "mq_host": self.settings.mq_host,
                        "mq_exchange": self.settings.mq_exchange,
                        "mq_queue": self.settings.mq_queue,
                        "mq_dlq": self.settings.mq_dlq,
                        "prefetch_count": self.settings.prefetch_count,
                    },
                )
                delay = self.settings.mq_retry_delay_seconds
                self._touch_heartbeat()

                while not self._stop_event.is_set():
                    connection.process_data_events(time_limit=1.0)
                    self._touch_heartbeat()

            except (AMQPError, OSError) as exc:
                if self._stop_event.is_set():
                    break
                logger.warning(
                    "RabbitMQ consumer disconnected; scheduling reconnect",
                    extra={
                        "error_code": type(exc).__name__,
                        "retry_delay_seconds": delay,
                    },
                )
                self._close_connection()
                self._stop_event.wait(timeout=min(delay, 10.0))
                delay = min(delay * 1.5, 10.0)
            except Exception as exc:
                if self._stop_event.is_set():
                    break
                logger.error(
                    "Unexpected consumer loop error; scheduling reconnect",
                    extra={"error_code": type(exc).__name__, "retry_delay_seconds": delay},
                )
                self._close_connection()
                self._stop_event.wait(timeout=min(delay, 10.0))
                delay = min(delay * 1.5, 10.0)
            finally:
                self._close_connection()

        logger.info("Worker RabbitMQ consumer stopped cleanly")

    def stop(self) -> None:
        """Signal the consumer loop to exit gracefully."""
        self._stop_event.set()
