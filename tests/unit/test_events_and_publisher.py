"""Unit tests for shared event schemas/builders and mocked RabbitMQPublisher."""

import json
from unittest.mock import MagicMock, patch

from pika.exceptions import AMQPConnectionError
import pytest

from app.config import Settings
from app.exceptions import MessageQueueException
from app.messaging.rabbitmq_publisher import RabbitMQPublisher
from common.constants.messaging import (
    EVENT_TYPE_TASK_CREATED,
    EVENT_TYPE_TASK_UPDATED,
    ROUTING_KEY_TASK_CREATED,
    TaskStatus,
)
from common.events.task_events import build_task_created_event, build_task_updated_event
from common.schemas.events import TaskCreatedEvent, TaskUpdatedEvent, parse_task_event

pytestmark = pytest.mark.unit


class TestTaskEvents:
    def test_build_and_parse_task_created_event(self) -> None:
        event = build_task_created_event(
            task_id=42,
            title="Implement outbox relay",
            assigned_to_user_id=2,
            status=TaskStatus.PENDING,
        )
        raw = event.model_dump(mode="json")
        assert raw["event_type"] == EVENT_TYPE_TASK_CREATED
        assert raw["event_id"]
        assert raw["timestamp"]
        assert raw["task_id"] == 42
        assert raw["title"] == "Implement outbox relay"
        assert raw["assigned_to_user_id"] == 2

        parsed = parse_task_event(raw)
        assert isinstance(parsed, TaskCreatedEvent)
        assert parsed.task_id == 42

    def test_build_and_parse_task_updated_event(self) -> None:
        event = build_task_updated_event(
            task_id=42,
            new_status=TaskStatus.COMPLETED,
            title="Implement outbox relay",
            assigned_to_user_id=2,
        )
        raw = event.model_dump(mode="json")
        assert raw["event_type"] == EVENT_TYPE_TASK_UPDATED
        assert raw["new_status"] == "completed"

        parsed = parse_task_event(raw)
        assert isinstance(parsed, TaskUpdatedEvent)
        assert parsed.new_status == TaskStatus.COMPLETED

    def test_parse_rejects_unknown_event_type(self) -> None:
        with pytest.raises(ValueError, match="Unsupported event_type"):
            parse_task_event({"event_type": "UnknownEvent"})


class TestRabbitMQPublisher:
    def _build_settings(self) -> Settings:
        return Settings(
            MQ_HOST="rabbitmq-mock",
            MQ_PORT=5672,
            MQ_USER="user",
            MQ_PASSWORD="password",
            MQ_CONNECTION_RETRIES=2,
            MQ_RETRY_DELAY_SECONDS=0.01,
        )

    @patch("app.messaging.rabbitmq_publisher.pika.BlockingConnection")
    def test_publish_declares_durable_topology_confirms_and_sends_persistent_json(
        self,
        mock_conn_cls: MagicMock,
    ) -> None:
        mock_conn = MagicMock()
        mock_conn.is_open = True
        mock_channel = MagicMock()
        mock_channel.is_open = True
        mock_conn.channel.return_value = mock_channel
        mock_conn_cls.return_value = mock_conn

        publisher = RabbitMQPublisher(self._build_settings())
        payload = build_task_created_event(
            task_id=1,
            title="Verify publisher confirms",
            assigned_to_user_id=1,
        ).model_dump(mode="json")

        publisher.publish(routing_key=ROUTING_KEY_TASK_CREATED, payload=payload)

        mock_channel.confirm_delivery.assert_called_once()
        mock_channel.exchange_declare.assert_any_call(
            exchange="task_events_exchange",
            exchange_type="topic",
            durable=True,
        )
        mock_channel.basic_publish.assert_called_once()
        publish_kwargs = mock_channel.basic_publish.call_args.kwargs
        assert publish_kwargs["exchange"] == "task_events_exchange"
        assert publish_kwargs["routing_key"] == ROUTING_KEY_TASK_CREATED
        assert publish_kwargs["mandatory"] is True
        assert publish_kwargs["properties"].delivery_mode == 2
        assert json.loads(publish_kwargs["body"].decode("utf-8"))["task_id"] == 1

    @patch("app.messaging.rabbitmq_publisher.pika.BlockingConnection")
    def test_publish_raises_message_queue_exception_after_retries(
        self,
        mock_conn_cls: MagicMock,
    ) -> None:
        mock_conn_cls.side_effect = AMQPConnectionError("Broker unavailable")
        publisher = RabbitMQPublisher(self._build_settings())

        with pytest.raises(MessageQueueException):
            publisher.publish(routing_key=ROUTING_KEY_TASK_CREATED, payload={"event_id": "e1"})

    @patch("app.messaging.rabbitmq_publisher.pika.BlockingConnection")
    def test_check_health_uses_passive_exchange_declare(
        self,
        mock_conn_cls: MagicMock,
    ) -> None:
        mock_conn = MagicMock()
        mock_conn.is_open = True
        mock_channel = MagicMock()
        mock_channel.is_open = True
        mock_conn.channel.return_value = mock_channel
        mock_conn_cls.return_value = mock_conn

        publisher = RabbitMQPublisher(self._build_settings())
        assert publisher.check_health() is True
        mock_channel.exchange_declare.assert_any_call(
            exchange="task_events_exchange",
            exchange_type="topic",
            durable=True,
            passive=True,
        )
