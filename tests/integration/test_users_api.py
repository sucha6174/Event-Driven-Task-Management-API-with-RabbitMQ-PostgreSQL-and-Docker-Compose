"""Integration tests for User endpoints and PostgreSQL initialization."""

from uuid import uuid4

import httpx
import pytest

pytestmark = pytest.mark.integration


def test_seeded_users_exist(api_client: httpx.Client) -> None:
    response = api_client.get("/api/users?page=1&limit=10")
    assert response.status_code == 200
    body = response.json()
    assert len(body["items"]) >= 3
    assert body["pagination"]["total_items"] >= 3


def test_create_retrieve_and_paginate_user(api_client: httpx.Client, pg_conn) -> None:
    suffix = uuid4().hex[:8]
    username = f"int_{suffix}"
    email = f"int_{suffix}@example.com"

    create_resp = api_client.post("/api/users", json={"username": username, "email": email})
    assert create_resp.status_code == 201
    created = create_resp.json()
    assert created["username"] == username
    assert created["email"] == email
    assert isinstance(created["id"], int)

    # Confirm direct database persistence
    with pg_conn.cursor() as cur:
        cur.execute("SELECT username, email FROM users WHERE id = %s", (created["id"],))
        row = cur.fetchone()
    assert row == (username, email)

    # Retrieve via API
    get_resp = api_client.get(f"/api/users/{created['id']}")
    assert get_resp.status_code == 200
    assert get_resp.json()["id"] == created["id"]

    # Duplicate username -> 409
    dup_user_resp = api_client.post(
        "/api/users",
        json={"username": username, "email": f"other_{suffix}@example.com"},
    )
    assert dup_user_resp.status_code == 409
    assert dup_user_resp.json()["error_code"] == "DUPLICATE_USERNAME"

    # Duplicate email -> 409
    dup_email_resp = api_client.post(
        "/api/users",
        json={"username": f"other_{suffix}", "email": email},
    )
    assert dup_email_resp.status_code == 409
    assert dup_email_resp.json()["error_code"] == "DUPLICATE_EMAIL"


def test_user_validation_and_not_found(api_client: httpx.Client) -> None:
    bad_resp = api_client.post("/api/users", json={"username": "ab", "email": "not-an-email"})
    assert bad_resp.status_code == 400
    assert bad_resp.json()["error_code"] == "VALIDATION_ERROR"

    missing_resp = api_client.get("/api/users/999999")
    assert missing_resp.status_code == 404
    assert missing_resp.json()["error_code"] == "USER_NOT_FOUND"
