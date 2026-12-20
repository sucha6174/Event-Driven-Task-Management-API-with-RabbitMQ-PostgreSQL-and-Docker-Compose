"""Standalone background worker entrypoint with graceful SIGTERM/SIGINT handling."""

import signal
import sys

from app.config import get_worker_settings
from app.consumers.task_consumer import TaskConsumer
from app.logging.json_logger import configure_logging, get_logger


def main() -> None:
    settings = get_worker_settings()
    configure_logging(log_level=settings.log_level, service_name=settings.service_name)
    logger = get_logger(__name__)

    task_consumer = TaskConsumer(settings=settings)

    def _handle_shutdown(signum: int, _frame) -> None:
        logger.info("Received shutdown signal", extra={"signal": signum})
        task_consumer.stop()

    signal.signal(signal.SIGTERM, _handle_shutdown)
    signal.signal(signal.SIGINT, _handle_shutdown)

    logger.info("Starting background worker service")
    task_consumer.start()
    logger.info("Background worker service exited cleanly")
    sys.exit(0)


if __name__ == "__main__":
    main()
