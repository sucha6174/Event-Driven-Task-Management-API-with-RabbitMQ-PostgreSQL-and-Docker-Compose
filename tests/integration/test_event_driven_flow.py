"""End-to-end event-driven integration tests verifying RabbitMQ, outbox, and worker consumption."""

import json
import time

import httpx
import pytest

from tests.integration.conftest import TEST_MQ_DLQ, TEST_MQ_EXCHANGE

pytestmark = pytest.mark.integration


def _wait_for_matching_event(channel, queue_name: str, *, expected_event_type: str, expected_task_id: int, timeout: float = 10.0) -> dict:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        method_frame, _header_frame, body = channel.basic_get(queue=queue_name, auto_ack=True)
        if method_frame is not None:
            payload = json.loads(body.decode("utf-8"))
            if payload.get("event_type") == expected_event_type and payload.get("task_id") == expected_task_id:
                return payload
        else:
            time.sleep(0.2)
    raise AssertionError(f"Timed out waiting for {expected_event_type} for task_id={expected_task_id}")


def _wait_for_worker_processed(pg_conn, *, event_id: str, timeout: float = 15.0) -> None:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        with pg_conn.cursor() as cur:
            cur.execute("SELECT event_id FROM processed_events WHERE event_id = %s", (event_id,))
            if cur.fetchone() is not None:
                return
        time.sleep(0.25)
    raise AssertionError(f"Timed out waiting for worker to record processed event_id={event_id}")


def test_task_created_and_updated_events_flow_through_rabbitmq_and_worker(
    api_client: httpx.Client,
    pg_conn,
    mq_connection,
) -> None:
    channel = mq_connection.channel()
    # Verify DLQ exists
    channel.queue_declare(queue=TEST_MQ_DLQ, passive=True)

    # Bind a temporary exclusive tap queue to observe real published events
    tap = channel.queue_declare(queue="", exclusive=True, auto_delete=True)
    tap_queue = tap.method.queue
    channel.queue_bind(queue=tap_queue, exchange=TEST_MQ_EXCHANGE, routing_key="task.*")

    headers = {"X-User-ID": "1"}
    create_resp = api_client.post(
        "/api/tasks",
        headers=headers,
        json={"title": "EDA E2E Verification Task", "assigned_to": 2},
    )
    assert create_resp.status_code == 201
    task_id = create_resp.json()["id"]

    created_event = _wait_for_matching_event(
        channel,
        tap_queue,
        expected_event_type="TaskCreatedEvent",
        expected_task_id=task_id,
    )
    assert created_event["title"] == "EDA E2E Verification Task"
    assert created_event["assigned_to_user_id"] == 2
    assert "event_id" in created_event
    assert "timestamp" in created_event

    # Verify outbox marked published & worker recorded idempotent consumption
    with pg_conn.cursor() as cur:
        cur.execute("SELECT status FROM outbox_events WHERE event_id = %s", (created_event["event_id"],))
        row = cur.fetchone()
    assert row == ("published",)
    _wait_for_worker_processed(pg_conn, event_id=created_event["event_id"])

    # Update task and verify TaskUpdatedEvent
    update_resp = api_client.put(
        f"/api/tasks/{task_id}",
        headers=headers,
        json={"status": "completed"},
    )
    assert update_resp.status_code == 200

    updated_event = _wait_for_matching_event(
        channel,
        tap_queue,
        expected_event_type="TaskUpdatedEvent",
        expected_task_id=task_id,
    )
    assert updated_event["new_status"] == "completed"
    assert "event_id" in updated_event
    assert "timestamp" in updated_event

    with pg_conn.cursor() as cur:
        cur.execute("SELECT status FROM outbox_events WHERE event_id = %s", (updated_event["event_id"],))
        row = cur.fetchone()
    assert row == ("published",)
    _wait_for_worker_processed(pg_conn, event_id=updated_event["event_id"])

    # Cleanup
    assert api_client.delete(f"/api/tasks/{task_id}", headers=headers).status_code == 204
