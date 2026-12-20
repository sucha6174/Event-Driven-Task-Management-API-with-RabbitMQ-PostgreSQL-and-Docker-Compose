"""Environment-driven configuration for the background worker service."""

from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

from common.constants.messaging import (
    DEFAULT_DLQ_NAME,
    DEFAULT_DLX_NAME,
    DEFAULT_EXCHANGE_NAME,
    DEFAULT_QUEUE_NAME,
)


class WorkerSettings(BaseSettings):
    """Typed settings loaded from environment variables for worker-service."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    service_name: str = "worker-service"
    log_level: str = Field(default="INFO", alias="LOG_LEVEL")

    # PostgreSQL (for durable idempotency tracking in processed_events)
    db_host: str = Field(default="localhost", alias="DB_HOST")
    db_port: int = Field(default=5432, alias="DB_PORT")
    db_user: str = Field(default="taskadmin", alias="DB_USER")
    db_password: str = Field(default="change_me_local_dev_password", alias="DB_PASSWORD")
    db_name: str = Field(default="task_db", alias="DB_NAME")

    # RabbitMQ
    mq_host: str = Field(default="localhost", alias="MQ_HOST")
    mq_port: int = Field(default=5672, alias="MQ_PORT")
    mq_user: str = Field(default="taskmq", alias="MQ_USER")
    mq_password: str = Field(default="change_me_local_mq_password", alias="MQ_PASSWORD")
    mq_vhost: str = Field(default="/", alias="MQ_VHOST")
    mq_exchange: str = Field(default=DEFAULT_EXCHANGE_NAME, alias="MQ_EXCHANGE")
    mq_queue: str = Field(default=DEFAULT_QUEUE_NAME, alias="MQ_QUEUE")
    mq_dlx: str = Field(default=DEFAULT_DLX_NAME, alias="MQ_DLX")
    mq_dlq: str = Field(default=DEFAULT_DLQ_NAME, alias="MQ_DLQ")
    mq_heartbeat: int = Field(default=30, alias="MQ_HEARTBEAT")
    mq_connection_retries: int = Field(default=15, alias="MQ_CONNECTION_RETRIES")
    mq_retry_delay_seconds: float = Field(default=2.0, alias="MQ_RETRY_DELAY_SECONDS")

    # Worker tuning
    prefetch_count: int = Field(default=10, alias="WORKER_PREFETCH_COUNT")
    max_retries: int = Field(default=3, alias="WORKER_MAX_RETRIES")
    heartbeat_file: str = Field(default="/tmp/worker_heartbeat", alias="WORKER_HEARTBEAT_FILE")
    heartbeat_interval_seconds: float = Field(default=5.0, alias="WORKER_HEARTBEAT_INTERVAL_SECONDS")


@lru_cache
def get_worker_settings() -> WorkerSettings:
    """Return cached worker settings."""
    return WorkerSettings()
