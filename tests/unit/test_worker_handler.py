"""Unit tests for worker-service TaskEventHandler and structured JSON logging."""

import importlib.util
import json
import logging
from pathlib import Path
import sys
import types

import pytest

from common.events.task_events import build_task_created_event, build_task_updated_event
from common.constants.messaging import TaskStatus

pytestmark = pytest.mark.unit

ROOT_DIR = Path(__file__).resolve().parent.parent.parent
WORKER_APP_DIR = ROOT_DIR / "worker-service" / "app"


def _load_worker_modules():
    """Load worker-service modules under an isolated namespace to avoid clashing with api-service `app`."""
    saved_modules = {k: v for k, v in sys.modules.items() if k == "app" or k.startswith("app.")}
    for key in list(saved_modules.keys()):
        sys.modules.pop(key, None)

    worker_root_str = str(ROOT_DIR / "worker-service")
    sys.path.insert(0, worker_root_str)
    try:
        json_logger_mod = importlib.import_module("app.logging.json_logger")
        idempotency_mod = importlib.import_module("app.database.idempotency_store")
        handler_mod = importlib.import_module("app.handlers.task_event_handler")
        return json_logger_mod, idempotency_mod, handler_mod
    finally:
        sys.path.remove(worker_root_str)
        for key in list(sys.modules.keys()):
            if key == "app" or key.startswith("app."):
                sys.modules.pop(key, None)
        sys.modules.update(saved_modules)


class _ListHandler(logging.Handler):
    def __init__(self, formatter: logging.Formatter) -> None:
        super().__init__()
        self.setFormatter(formatter)
        self.records: list[dict] = []

    def emit(self, record: logging.LogRecord) -> None:
        self.records.append(json.loads(self.format(record)))


class TestWorkerTaskEventHandler:
    def test_processes_task_created_event_and_emits_structured_json_log(self) -> None:
        json_logger_mod, idempotency_mod, handler_mod = _load_worker_modules()
        handler = handler_mod.TaskEventHandler(idempotency_store=idempotency_mod.InMemoryIdempotencyStore())

        log_handler = _ListHandler(json_logger_mod.JsonLogFormatter(service_name="worker-service"))
        target_logger = logging.getLogger(handler_mod.__name__)
        target_logger.addHandler(log_handler)
        target_logger.setLevel(logging.INFO)
        try:
            event = build_task_created_event(
                task_id=101,
                title="Process welcome task",
                assigned_to_user_id=2,
            )
            result = handler.handle_raw_message(event.model_dump_json().encode("utf-8"))
        finally:
            target_logger.removeHandler(log_handler)

        assert result["status"] == "processed"
        assert len(log_handler.records) == 1
        entry = log_handler.records[0]
        assert entry["level"] == "info"
        assert entry["service"] == "worker-service"
        assert entry["task_id"] == 101
        assert entry["title"] == "Process welcome task"
        assert entry["assigned_to_user_id"] == 2
        assert "event_timestamp" in entry
        assert "timestamp" in entry
        assert "message" in entry

    def test_processes_task_updated_event_and_skips_duplicates(self) -> None:
        _, idempotency_mod, handler_mod = _load_worker_modules()
        handler = handler_mod.TaskEventHandler(idempotency_store=idempotency_mod.InMemoryIdempotencyStore())

        event = build_task_updated_event(task_id=202, new_status=TaskStatus.COMPLETED)
        raw = event.model_dump_json().encode("utf-8")

        first = handler.handle_raw_message(raw)
        second = handler.handle_raw_message(raw)

        assert first["status"] == "processed"
        assert second["status"] == "duplicate"

    def test_malformed_json_raises_non_retryable_error(self) -> None:
        _, idempotency_mod, handler_mod = _load_worker_modules()
        handler = handler_mod.TaskEventHandler(idempotency_store=idempotency_mod.InMemoryIdempotencyStore())

        with pytest.raises(handler_mod.NonRetryableEventError):
            handler.handle_raw_message(b"{not-json")

    def test_invalid_schema_raises_non_retryable_error(self) -> None:
        _, idempotency_mod, handler_mod = _load_worker_modules()
        handler = handler_mod.TaskEventHandler(idempotency_store=idempotency_mod.InMemoryIdempotencyStore())

        with pytest.raises(handler_mod.NonRetryableEventError):
            handler.handle_raw_message(json.dumps({"event_type": "TaskCreatedEvent", "task_id": "bad"}).encode())
