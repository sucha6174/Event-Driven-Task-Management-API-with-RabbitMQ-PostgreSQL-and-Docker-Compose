"""Environment-driven configuration for the Task Management API service."""

from functools import lru_cache
from urllib.parse import quote_plus

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

from common.constants.messaging import (
    DEFAULT_DLQ_NAME,
    DEFAULT_DLX_NAME,
    DEFAULT_EXCHANGE_NAME,
    DEFAULT_QUEUE_NAME,
)


class Settings(BaseSettings):
    """Typed application settings loaded from environment variables."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    # Application
    service_name: str = "api-service"
    app_env: str = Field(default="development", alias="APP_ENV")
    log_level: str = Field(default="INFO", alias="LOG_LEVEL")
    api_host: str = Field(default="0.0.0.0", alias="API_HOST")
    api_port: int = Field(default=3000, alias="API_PORT")

    # PostgreSQL
    db_host: str = Field(default="localhost", alias="DB_HOST")
    db_port: int = Field(default=5432, alias="DB_PORT")
    db_user: str = Field(default="taskadmin", alias="DB_USER")
    db_password: str = Field(default="change_me_local_dev_password", alias="DB_PASSWORD")
    db_name: str = Field(default="task_db", alias="DB_NAME")
    db_pool_size: int = Field(default=10, alias="DB_POOL_SIZE")
    db_max_overflow: int = Field(default=20, alias="DB_MAX_OVERFLOW")
    database_url_override: str | None = Field(default=None, alias="DATABASE_URL")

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

    # Outbox relay
    outbox_relay_interval_seconds: float = Field(default=5.0, alias="OUTBOX_RELAY_INTERVAL_SECONDS")
    outbox_batch_size: int = Field(default=50, alias="OUTBOX_BATCH_SIZE")

    @property
    def database_url(self) -> str:
        """Build the SQLAlchemy PostgreSQL connection URI."""
        if self.database_url_override:
            return self.database_url_override
        encoded_user = quote_plus(self.db_user)
        encoded_password = quote_plus(self.db_password)
        return (
            f"postgresql+psycopg2://{encoded_user}:{encoded_password}"
            f"@{self.db_host}:{self.db_port}/{self.db_name}"
        )


@lru_cache
def get_settings() -> Settings:
    """Return cached settings instance."""
    return Settings()
