"""FastAPI application entrypoint, lifespan management, and middleware wiring."""

from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.config import Settings, get_settings
from app.controllers import health_controller, task_controller, user_controller
from app.database.session import dispose_database, get_session_factory, init_database
from app.logging.json_logger import configure_logging, get_logger
from app.messaging.outbox_relay import OutboxRelay
from app.messaging.rabbitmq_publisher import RabbitMQPublisher
from app.middleware.auth import XUserIDAuthMiddleware
from app.middleware.error_handler import register_exception_handlers
from app.middleware.request_context import RequestContextMiddleware


def create_app(
    settings: Settings | None = None,
    *,
    publisher: RabbitMQPublisher | None = None,
    enable_startup_hooks: bool = True,
) -> FastAPI:
    """Create and configure the FastAPI application instance."""
    cfg = settings or get_settings()
    configure_logging(log_level=cfg.log_level, service_name=cfg.service_name)
    logger = get_logger(__name__)

    @asynccontextmanager
    async def lifespan(app_instance: FastAPI):
        if enable_startup_hooks:
            init_database(cfg)
            active_publisher = publisher or RabbitMQPublisher(cfg)
            app_instance.state.publisher = active_publisher
            connected = active_publisher.connect_with_retry()
            if connected:
                logger.info("API service initialized with active RabbitMQ connection")
            else:
                logger.warning(
                    "API service started without initial RabbitMQ connection; outbox relay will retry"
                )

            relay = OutboxRelay(
                session_factory=get_session_factory,
                publisher=active_publisher,
                interval_seconds=cfg.outbox_relay_interval_seconds,
                batch_size=cfg.outbox_batch_size,
            )
            app_instance.state.outbox_relay = relay
            relay.start()
        elif publisher is not None:
            app_instance.state.publisher = publisher

        try:
            yield
        finally:
            if enable_startup_hooks:
                relay_instance = getattr(app_instance.state, "outbox_relay", None)
                if relay_instance is not None:
                    relay_instance.stop()
                pub_instance = getattr(app_instance.state, "publisher", None)
                if pub_instance is not None:
                    pub_instance.close()
                dispose_database()
                logger.info("API service shutdown complete")

    application = FastAPI(
        title="Event-Driven Task Management API",
        version="1.0.0",
        description=(
            "Scalable Task Management REST API built with FastAPI, PostgreSQL, "
            "RabbitMQ, the Repository Pattern, and Transactional Outbox."
        ),
        lifespan=lifespan,
    )

    application.state.publisher = publisher
    application.state.outbox_relay = None

    # Middleware execution order (last added executes first on incoming requests):
    # RequestContextMiddleware -> XUserIDAuthMiddleware -> FastAPI routing/validation
    application.add_middleware(XUserIDAuthMiddleware)
    application.add_middleware(RequestContextMiddleware)

    register_exception_handlers(application)

    application.include_router(health_controller.router)
    application.include_router(user_controller.router)
    application.include_router(task_controller.router)

    return application


app = create_app()
