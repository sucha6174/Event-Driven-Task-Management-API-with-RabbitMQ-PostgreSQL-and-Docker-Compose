"""Unit tests for X-User-ID authorization middleware, standardized errors, and /health."""

from unittest.mock import MagicMock, patch

from fastapi.testclient import TestClient
import pytest

from app.config import Settings
from app.database.session import get_db
from app.exceptions import UnauthorizedException
from app.main import create_app
from app.middleware.auth import validate_user_id_header

pytestmark = pytest.mark.unit


@pytest.fixture()
def test_client() -> tuple[TestClient, MagicMock]:
    publisher = MagicMock()
    publisher.check_health.return_value = True
    app = create_app(Settings(APP_ENV="testing"), publisher=publisher, enable_startup_hooks=False)

    mock_session = MagicMock()
    app.dependency_overrides[get_db] = lambda: mock_session

    with TestClient(app) as client:
        yield client, publisher


class TestValidateUserIdHeader:
    def test_valid_positive_integer(self) -> None:
        assert validate_user_id_header("1") == 1
        assert validate_user_id_header(" 42 ") == 42

    @pytest.mark.parametrize("bad_header", [None, "", "   ", "abc", "0", "-5", "1.5", "12a"])
    def test_invalid_headers_raise_unauthorized(self, bad_header: str | None) -> None:
        with pytest.raises(UnauthorizedException) as exc_info:
            validate_user_id_header(bad_header)
        assert exc_info.value.status_code == 401
        assert exc_info.value.error_code == "UNAUTHORIZED"


class TestAuthMiddlewareAndStandardizedErrors:
    @pytest.mark.parametrize(
        ("method", "path"),
        [
            ("POST", "/api/tasks"),
            ("PUT", "/api/tasks/1"),
            ("DELETE", "/api/tasks/1"),
        ],
    )
    def test_missing_header_returns_401_with_standard_schema(
        self,
        test_client: tuple[TestClient, MagicMock],
        method: str,
        path: str,
    ) -> None:
        client, _ = test_client
        response = client.request(method, path, json={"bad": "body"})
        assert response.status_code == 401
        body = response.json()
        assert body["error_code"] == "UNAUTHORIZED"
        assert "message" in body and len(body["message"]) > 0

    def test_invalid_header_returns_401(self, test_client: tuple[TestClient, MagicMock]) -> None:
        client, _ = test_client
        response = client.post("/api/tasks", headers={"X-User-ID": "not-a-number"}, json={})
        assert response.status_code == 401
        assert response.json()["error_code"] == "UNAUTHORIZED"

    def test_validation_error_returns_400_with_standard_schema(
        self,
        test_client: tuple[TestClient, MagicMock],
    ) -> None:
        client, _ = test_client
        response = client.post("/api/users", json={"username": "a", "email": "invalid"})
        assert response.status_code == 400
        body = response.json()
        assert body["error_code"] == "VALIDATION_ERROR"
        assert "message" in body

    def test_unknown_route_returns_404_with_standard_schema(
        self,
        test_client: tuple[TestClient, MagicMock],
    ) -> None:
        client, _ = test_client
        response = client.get("/api/does-not-exist")
        assert response.status_code == 404
        body = response.json()
        assert body["error_code"] == "NOT_FOUND"
        assert "message" in body

    def test_health_endpoint_returns_200_when_db_and_mq_healthy(
        self,
        test_client: tuple[TestClient, MagicMock],
    ) -> None:
        client, publisher = test_client
        with patch("app.controllers.health_controller.check_database_health", return_value=True):
            response = client.get("/health")
        assert response.status_code == 200
        assert response.json()["status"] == "healthy"
        publisher.check_health.assert_called_once()

    def test_health_endpoint_returns_503_when_mq_unhealthy(
        self,
        test_client: tuple[TestClient, MagicMock],
    ) -> None:
        client, publisher = test_client
        publisher.check_health.return_value = False
        with patch("app.controllers.health_controller.check_database_health", return_value=True):
            response = client.get("/health")
        assert response.status_code == 503
        assert response.json()["dependencies"]["message_queue"] == "unhealthy"
