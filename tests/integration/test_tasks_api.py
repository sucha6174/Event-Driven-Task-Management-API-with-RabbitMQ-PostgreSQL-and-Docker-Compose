"""Integration tests for Task endpoints, auth middleware, filtering, and PostgreSQL constraints."""

import httpx
import psycopg2
import pytest

pytestmark = pytest.mark.integration


def test_seeded_tasks_and_health(api_client: httpx.Client) -> None:
    health_resp = api_client.get("/health")
    assert health_resp.status_code == 200
    assert health_resp.json()["status"] == "healthy"
    assert health_resp.json()["dependencies"] == {
        "database": "healthy",
        "message_queue": "healthy",
    }

    list_resp = api_client.get("/api/tasks?page=1&limit=10")
    assert list_resp.status_code == 200
    assert list_resp.json()["pagination"]["total_items"] >= 5


def test_foreign_key_constraint_enforced_in_database(pg_conn) -> None:
    with pytest.raises(psycopg2.IntegrityError):
        with pg_conn.cursor() as cur:
            cur.execute(
                "INSERT INTO tasks (title, status, assigned_to_user_id) VALUES (%s, %s, %s)",
                ("Invalid FK task", "pending", 999999),
            )


def test_auth_header_enforced_on_task_mutations(api_client: httpx.Client) -> None:
    assert api_client.post("/api/tasks", json={}).status_code == 401
    assert api_client.post("/api/tasks", headers={"X-User-ID": ""}, json={}).status_code == 401
    assert api_client.post("/api/tasks", headers={"X-User-ID": "abc"}, json={}).status_code == 401
    assert api_client.put("/api/tasks/1", json={"status": "completed"}).status_code == 401
    assert api_client.delete("/api/tasks/1").status_code == 401


def test_full_task_crud_filtering_and_validation(api_client: httpx.Client, pg_conn) -> None:
    headers = {"X-User-ID": "1"}

    # Invalid assignee -> 400
    invalid_assignee = api_client.post(
        "/api/tasks",
        headers=headers,
        json={"title": "Invalid assignee test", "assigned_to": 999999},
    )
    assert invalid_assignee.status_code == 400
    assert invalid_assignee.json()["error_code"] == "INVALID_ASSIGNED_USER"

    # Invalid status -> 400
    invalid_status = api_client.post(
        "/api/tasks",
        headers=headers,
        json={"title": "Invalid status test", "status": "unknown", "assigned_to": 1},
    )
    assert invalid_status.status_code == 400
    assert invalid_status.json()["error_code"] == "VALIDATION_ERROR"

    # Create valid task (default status -> pending)
    create_resp = api_client.post(
        "/api/tasks",
        headers=headers,
        json={
            "title": "Integration CRUD Task",
            "description": "Created during automated integration testing",
            "assigned_to": 1,
        },
    )
    assert create_resp.status_code == 201
    created = create_resp.json()
    task_id = created["id"]
    assert created["status"] == "pending"
    assert created["assigned_to_user_id"] == 1

    # Filter by status and assigned_to
    filtered = api_client.get("/api/tasks?status=pending&assigned_to=1&page=1&limit=50")
    assert filtered.status_code == 200
    assert any(item["id"] == task_id for item in filtered.json()["items"])

    # Update task
    update_resp = api_client.put(
        f"/api/tasks/{task_id}",
        headers=headers,
        json={"status": "in-progress", "title": "Updated CRUD Task"},
    )
    assert update_resp.status_code == 200
    assert update_resp.json()["status"] == "in-progress"
    assert update_resp.json()["title"] == "Updated CRUD Task"

    # Delete task -> 204 empty body
    delete_resp = api_client.delete(f"/api/tasks/{task_id}", headers=headers)
    assert delete_resp.status_code == 204
    assert delete_resp.content == b""

    # Verify deleted -> 404
    assert api_client.get(f"/api/tasks/{task_id}").status_code == 404
