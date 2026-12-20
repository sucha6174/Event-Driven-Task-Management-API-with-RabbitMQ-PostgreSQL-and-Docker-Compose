"""Domain exceptions mapped cleanly to standardized HTTP error responses."""


class AppException(Exception):
    """Base application exception carrying an HTTP status code and error code."""

    def __init__(
        self,
        message: str,
        *,
        error_code: str = "INTERNAL_SERVER_ERROR",
        status_code: int = 500,
    ) -> None:
        super().__init__(message)
        self.message = message
        self.error_code = error_code
        self.status_code = status_code


class ValidationException(AppException):
    """Raised when input or domain validation rules are violated."""

    def __init__(self, message: str, error_code: str = "VALIDATION_ERROR") -> None:
        super().__init__(message, error_code=error_code, status_code=400)


class UnauthorizedException(AppException):
    """Raised when required X-User-ID authorization is missing or invalid."""

    def __init__(self, message: str, error_code: str = "UNAUTHORIZED") -> None:
        super().__init__(message, error_code=error_code, status_code=401)


class NotFoundException(AppException):
    """Raised when a requested resource does not exist."""

    def __init__(self, message: str, error_code: str = "NOT_FOUND") -> None:
        super().__init__(message, error_code=error_code, status_code=404)


class ConflictException(AppException):
    """Raised when a uniqueness or state conflict occurs."""

    def __init__(self, message: str, error_code: str = "CONFLICT") -> None:
        super().__init__(message, error_code=error_code, status_code=409)


class ServiceUnavailableException(AppException):
    """Raised when a critical backing dependency is unavailable."""

    def __init__(self, message: str, error_code: str = "SERVICE_UNAVAILABLE") -> None:
        super().__init__(message, error_code=error_code, status_code=503)


class DatabaseException(AppException):
    """Raised when an unexpected database operation error occurs."""

    def __init__(self, message: str = "A database error occurred.", error_code: str = "DATABASE_ERROR") -> None:
        super().__init__(message, error_code=error_code, status_code=500)


class MessageQueueException(AppException):
    """Raised when RabbitMQ publishing or connectivity fails."""

    def __init__(
        self,
        message: str = "Message queue operation failed.",
        error_code: str = "MESSAGE_QUEUE_ERROR",
    ) -> None:
        super().__init__(message, error_code=error_code, status_code=503)
