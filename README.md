# Event-Driven Task Management API

A production-oriented, containerized **Task Management REST API** built with **FastAPI**, **PostgreSQL**, **RabbitMQ**, and **Docker Compose**. It decouples synchronous HTTP request handling from asynchronous background processing using a durable topic exchange, **Transactional Outbox** staging, **Repository Pattern** abstraction, idempotent event consumption, Dead-Letter Queue (DLQ) handling, and structured JSON logging.

## Table of Contents

1. [Project Overview](#project-overview)
2. [Problem Statement & Objectives](#problem-statement--objectives)
3. [Technology Stack](#technology-stack)
4. [Architecture Overview](#architecture-overview)
5. [Project Directory Structure](#project-directory-structure)
6. [Prerequisites](#prerequisites)
7. [Environment Configuration](#environment-configuration)
8. [Quick Start with Docker Compose](#quick-start-with-docker-compose)
9. [Database Initialization](#database-initialization)
10. [API Endpoint Documentation](#api-endpoint-documentation)
11. [HTTP Status Codes & Standardized Errors](#http-status-codes--standardized-errors)
12. [RabbitMQ Topology & Background Worker](#rabbitmq-topology--background-worker)
13. [Structured Logging Examples](#structured-logging-examples)
14. [Running Automated Tests](#running-automated-tests)
15. [Troubleshooting](#troubleshooting)
16. [Shutdown & Cleanup](#shutdown--cleanup)

---

## Project Overview

This repository provides four orchestrated services running on a private Docker bridge network:

- **API Service (`api`)**: FastAPI REST service handling user and task management, validation, `X-User-ID` authorization, Repository/Service layers, atomic outbox writes, and publisher-confirmed RabbitMQ event production.
- **Background Worker (`worker`)**: Standalone Python consumer (no HTTP server) subscribing to `task.*` events, validating shared Pydantic event schemas, deduplicating via PostgreSQL `processed_events`, and emitting structured JSON logs with manual acknowledgments and DLQ handling.
- **PostgreSQL (`database`)**: Relational persistence with strict foreign keys, uniqueness constraints, check constraints, indexes, automatic `updated_at` trigger, and idempotent seed data.
- **RabbitMQ (`message_queue`)**: Durable AMQP broker with management UI (`:15672`), topic exchange, main queue, and dead-letter exchange/queue.

---

## Problem Statement & Objectives

In traditional monolithic REST APIs, performing downstream actions (notifications, analytics, indexing, auditing) synchronously slows down write endpoints and couples unrelated domains together.

This project demonstrates how to:

- Decouple synchronous CRUD APIs from asynchronous background workflows using RabbitMQ.
- Prevent dual-write event loss using a **Transactional Outbox** (`outbox_events`) + background relay (`OutboxRelay`).
- Isolate database persistence behind clean **Repository** and **Service** layers for maintainability and testability.
- Guarantee safe startup ordering via Docker Compose health checks and `depends_on: condition: service_healthy`.
- Provide machine-readable JSON observability across all services.

---

## Technology Stack

| Layer | Technology |
| --- | --- |
| Language & Runtime | Python 3.12+ |
| Web Framework | FastAPI 0.115.6, Uvicorn 0.34.0 |
| Data Validation | Pydantic 2.10.4, pydantic-settings 2.7.1, email-validator 2.2.0 |
| Database & ORM | PostgreSQL 15 (Alpine), SQLAlchemy 2.0.36, psycopg2-binary 2.9.10 |
| Message Broker | RabbitMQ 3.13 Management (Alpine), pika 1.3.2 |
| Containerization | Docker (multi-stage builds, non-root users), Docker Compose v2 |
| Testing | Pytest 8.3.4, pytest-cov 6.0.0, HTTPX 0.28.1 |
| Logging | Structured single-line JSON (`timestamp`, `level`, `service`, `message`, correlation fields) |

---

## Architecture Overview

See [ARCHITECTURE.md](ARCHITECTURE.md) for detailed Mermaid diagrams covering service communication, ER schema, Transactional Outbox sequence flow, RabbitMQ topology, and delivery guarantees.

### Repository Pattern

- **Controllers** (`api-service/app/controllers/`) handle HTTP routing, query/path parsing, and response serialization. They contain zero SQL.
- **Services** (`api-service/app/services/`) enforce business rules, uniqueness checks, atomic outbox staging, and RabbitMQ publishing.
- **Repositories** (`api-service/app/repositories/`) encapsulate all SQLAlchemy queries, dynamic filtering, pagination, and database integrity error translation (`23505` -> `409 Conflict`, `23503` -> `400 Bad Request`).
- **Models** (`api-service/app/models/`) define ORM entities (`User`, `Task`, `OutboxEvent`).
- **Shared Contracts** (`common/`) centralize messaging constants, `TaskStatus`, and Pydantic event schemas used by both producer and consumer.

---

## Project Directory Structure

```text
Event-Driven-Task-Management-API-with-RabbitMQ-PostgreSQL-and-Docker-Compose/
├── api-service/
│   ├── app/
│   │   ├── config.py
│   │   ├── exceptions.py
│   │   ├── main.py
│   │   ├── controllers/
│   │   ├── services/
│   │   ├── repositories/
│   │   ├── models/
│   │   ├── schemas/
│   │   ├── middleware/
│   │   ├── messaging/
│   │   ├── database/
│   │   └── logging/
│   ├── Dockerfile
│   └── requirements.txt
├── worker-service/
│   ├── app/
│   │   ├── config.py
│   │   ├── main.py
│   │   ├── consumers/
│   │   ├── handlers/
│   │   ├── messaging/
│   │   ├── database/
│   │   └── logging/
│   ├── Dockerfile
│   └── requirements.txt
├── common/
│   ├── constants/
│   ├── events/
│   └── schemas/
├── tests/
│   ├── unit/
│   ├── integration/
│   ├── conftest.py
│   └── README.md
├── docker-compose.yml
├── docker-compose.test.yml
├── init.sql
├── .env.example
├── .gitignore
├── pytest.ini
├── requirements-dev.txt
├── ARCHITECTURE.md
└── README.md
```

---

## Prerequisites

- Docker Desktop / Docker Engine with Docker Compose v2
- Python 3.12+ (only needed to run Pytest locally outside Docker)

---

## Environment Configuration

Copy the environment template before starting the stack:

```bash
cp .env.example .env
```

Key environment variables (see `.env.example` for the complete list):

- `DB_HOST`, `DB_PORT`, `DB_USER`, `DB_PASSWORD`, `DB_NAME`
- `MQ_HOST`, `MQ_PORT`, `MQ_MANAGEMENT_PORT`, `MQ_USER`, `MQ_PASSWORD`, `MQ_VHOST`
- `MQ_EXCHANGE`, `MQ_QUEUE`, `MQ_DLX`, `MQ_DLQ`
- `API_PORT`, `LOG_LEVEL`, `OUTBOX_RELAY_INTERVAL_SECONDS`
- `WORKER_PREFETCH_COUNT`, `WORKER_MAX_RETRIES`, `WORKER_HEARTBEAT_FILE`

> Never commit `.env` or real credentials to version control.

---

## Quick Start with Docker Compose

Build and start all four services (waiting for every healthcheck to pass):

```bash
docker compose up --build -d --wait
```

Inspect service status and health:

```bash
docker compose ps
```

Verify active API, database, and RabbitMQ health:

```bash
curl http://localhost:3000/health
```

Interactive OpenAPI documentation is available at:

- Swagger UI: `http://localhost:3000/docs`
- RabbitMQ Management UI: `http://localhost:15672` (using `MQ_USER` / `MQ_PASSWORD` from `.env`)

---

## Database Initialization

`init.sql` is mounted read-only into `/docker-entrypoint-initdb.d/init.sql` and runs automatically on fresh PostgreSQL volume creation. It creates:

- `task_status` enum (`pending`, `in-progress`, `completed`)
- `users` table (`id`, unique `username`, unique `email`, `created_at`)
- `tasks` table (`id`, `title`, `description`, `status`, foreign key `assigned_to_user_id -> users.id`, `created_at`, `updated_at`)
- `outbox_events` table for atomic event staging and relay tracking
- `processed_events` table for durable worker idempotency
- Indexes and `trg_tasks_updated_at` trigger
- **3 seeded users** (`alice_dev`, `bob_ops`, `carol_qa`)
- **5 seeded tasks** linked to those users

---

## API Endpoint Documentation

### Health Check

- **`GET /health`**: Actively probes PostgreSQL (`SELECT 1`) and RabbitMQ (`exchange_declare(..., passive=True)`). Returns `200 OK` when healthy or `503 Service Unavailable` when degraded.

### Users

#### Create User — `POST /api/users`

Request body:

```json
{
  "username": "dana_eng",
  "email": "dana.eng@example.com"
}
```

Response (`201 Created`):

```json
{
  "id": 4,
  "username": "dana_eng",
  "email": "dana.eng@example.com",
  "created_at": "2026-12-20T07:05:00Z"
}
```

#### List Users — `GET /api/users?page=1&limit=10`

Response (`200 OK`):

```json
{
  "items": [
    {
      "id": 1,
      "username": "alice_dev",
      "email": "alice.dev@example.com",
      "created_at": "2026-12-20T07:00:00Z"
    }
  ],
  "pagination": {
    "page": 1,
    "limit": 10,
    "total_items": 3,
    "total_pages": 1,
    "has_next": false,
    "has_previous": false
  }
}
```

#### Retrieve User — `GET /api/users/{id}`

Returns `200 OK` with the user object, or `404 Not Found` if missing.

---

### Tasks

> **Authorization**: `POST /api/tasks`, `PUT /api/tasks/{id}`, and `DELETE /api/tasks/{id}` require the `X-User-ID` header containing a valid positive integer (e.g., `X-User-ID: 1`). Missing, empty, or invalid headers return `401 Unauthorized`.

#### Create Task — `POST /api/tasks`

Headers: `X-User-ID: 1`

Request body (`status` defaults to `"pending"`):

```json
{
  "title": "Configure automated backups",
  "description": "Schedule daily pg_dump snapshots to encrypted storage.",
  "status": "pending",
  "assigned_to": 2
}
```

Response (`201 Created`):

```json
{
  "id": 6,
  "title": "Configure automated backups",
  "description": "Schedule daily pg_dump snapshots to encrypted storage.",
  "status": "pending",
  "assigned_to_user_id": 2,
  "created_at": "2026-12-20T07:06:00Z",
  "updated_at": "2026-12-20T07:06:00Z"
}
```

#### List Tasks — `GET /api/tasks?status=pending&assigned_to=2&page=1&limit=10`

Supports pagination (`page`, `limit`), filtering by `status`, filtering by `assigned_to`, or combining both filters.

#### Retrieve Task — `GET /api/tasks/{id}`

Returns `200 OK` with the task object, or `404 Not Found`.

#### Update Task — `PUT /api/tasks/{id}`

Headers: `X-User-ID: 1`

Request body (at least one field required):

```json
{
  "title": "Configure encrypted daily backups",
  "status": "in-progress"
}
```

Returns `200 OK` with the updated task object and publishes `TaskUpdatedEvent`.

#### Delete Task — `DELETE /api/tasks/{id}`

Headers: `X-User-ID: 1`

Returns `204 No Content` with an empty response body.

---

## HTTP Status Codes & Standardized Errors

| Status | Meaning | Example `error_code` |
| --- | --- | --- |
| `200 OK` | Read or update succeeded | — |
| `201 Created` | Resource created | — |
| `204 No Content` | Task deleted (empty body) | — |
| `400 Bad Request` | Validation error or invalid `assigned_to` user | `VALIDATION_ERROR`, `INVALID_ASSIGNED_USER` |
| `401 Unauthorized` | Missing, empty, or invalid `X-User-ID` header | `UNAUTHORIZED` |
| `404 Not Found` | Resource or route not found | `USER_NOT_FOUND`, `TASK_NOT_FOUND`, `NOT_FOUND` |
| `409 Conflict` | Duplicate username or email | `DUPLICATE_USERNAME`, `DUPLICATE_EMAIL` |
| `500 Internal Server Error` | Unexpected server or database error | `INTERNAL_SERVER_ERROR`, `DATABASE_ERROR` |
| `503 Service Unavailable` | Backing dependency unhealthy | `SERVICE_UNAVAILABLE` |

All `4xx`/`5xx` error responses follow this strict JSON schema:

```json
{
  "error_code": "VALIDATION_ERROR",
  "message": "Invalid value for 'title': String should have at least 5 characters"
}
```

---

## RabbitMQ Topology & Background Worker

- **Exchange**: `task_events_exchange` (`topic`, durable)
- **Main Queue**: `task_events_queue` (durable, bound to `task.*`)
- **Dead-Letter Exchange / Queue**: `task_events_dlx` (`direct`, durable) -> `task_events_dlq` (durable, routing key `task.dead`)

### Published Events

`TaskCreatedEvent` (`task.created`):

```json
{
  "event_id": "550e8400-e29b-41d4-a716-446655440000",
  "event_type": "TaskCreatedEvent",
  "event_version": "1.0",
  "timestamp": "2026-12-20T07:06:00.123456Z",
  "source": "api-service",
  "task_id": 6,
  "title": "Configure automated backups",
  "assigned_to_user_id": 2,
  "status": "pending"
}
```

`TaskUpdatedEvent` (`task.updated`):

```json
{
  "event_id": "7c9e6679-7425-40de-944b-e07fc1f90ae7",
  "event_type": "TaskUpdatedEvent",
  "event_version": "1.0",
  "timestamp": "2026-12-20T07:07:15.654321Z",
  "source": "api-service",
  "task_id": 6,
  "new_status": "in-progress",
  "title": "Configure encrypted daily backups",
  "assigned_to_user_id": 2
}
```

---

## Structured Logging Examples

API log:

```json
{"timestamp":"2026-12-20T07:06:00.125+00:00","level":"info","service":"api-service","message":"Published domain event to RabbitMQ","request_id":"req-123","user_id":1,"event_id":"550e8400-e29b-41d4-a716-446655440000","event_type":"TaskCreatedEvent","routing_key":"task.created","task_id":6}
```

Worker log:

```json
{"timestamp":"2026-12-20T07:06:00.148+00:00","level":"info","service":"worker-service","message":"Processed TaskCreatedEvent","event_id":"550e8400-e29b-41d4-a716-446655440000","event_type":"TaskCreatedEvent","task_id":6,"title":"Configure automated backups","assigned_to_user_id":2,"user_id":2,"task_status":"pending","event_timestamp":"2026-12-20T07:06:00.123456+00:00"}
```

Inspect logs live:

```bash
docker compose logs -f api worker
```

---

## Running Automated Tests

Install development dependencies:

```bash
pip install -r requirements-dev.txt
```

Run isolated unit tests (no containers required):

```bash
pytest -m unit
```

Run full end-to-end integration tests against real PostgreSQL, RabbitMQ, API, and worker:

```bash
docker compose -f docker-compose.test.yml up --build -d --wait
pytest -m integration
docker compose -f docker-compose.test.yml down -v
```

---

## Troubleshooting

- **Docker daemon refused connection**: Start Docker Desktop before running `docker compose` commands.
- **Database seed script didn't re-run after edits**: PostgreSQL only executes `/docker-entrypoint-initdb.d/init.sql` on an empty volume. Reset with `docker compose down -v && docker compose up --build -d --wait`.
- **Inspecting unpublished events**: Check `SELECT event_id, event_type, status, attempts, last_error FROM outbox_events ORDER BY id DESC;` inside PostgreSQL.
- **Inspecting dead-lettered messages**: Open RabbitMQ Management UI (`http://localhost:15672`) -> Queues -> `task_events_dlq`.

---

## Shutdown & Cleanup

Stop running containers (preserving PostgreSQL and RabbitMQ data volumes):

```bash
docker compose down
```

Stop containers and remove all persisted volumes:

```bash
docker compose down -v
```
