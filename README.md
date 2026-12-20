<div align="center">

# Event-Driven Task Management API

**A containerized, production-oriented REST API built with FastAPI, PostgreSQL, RabbitMQ, and Docker Compose.**

Decouples synchronous HTTP writes from asynchronous background processing using a **Transactional Outbox**, **Repository Pattern**, **publisher confirms**, **dead-letter queues**, **durable idempotency**, and **structured JSON logging**.

![Python 3.12+](https://img.shields.io/badge/Python-3.12%2B-3776AB?logo=python&logoColor=white)
![FastAPI 0.115.6](https://img.shields.io/badge/FastAPI-0.115.6-009688?logo=fastapi&logoColor=white)
![PostgreSQL 15](https://img.shields.io/badge/PostgreSQL-15-4169E1?logo=postgresql&logoColor=white)
![RabbitMQ 3.13](https://img.shields.io/badge/RabbitMQ-3.13-FF6600?logo=rabbitmq&logoColor=white)
![Docker Compose](https://img.shields.io/badge/Docker%20Compose-v2-2496ED?logo=docker&logoColor=white)
![SQLAlchemy 2.0.36](https://img.shields.io/badge/SQLAlchemy-2.0.36-D71F00)
![Tests 72 Passed](https://img.shields.io/badge/Tests-72%20Passed%20(64%20Unit%20%7C%208%20Integration)-2EA44F?logo=pytest&logoColor=white)

[Architecture](ARCHITECTURE.md) · [API Reference](#api-documentation) · [Event-Driven Flow](#event-driven-architecture) · [Testing](#testing) · [Quick Start](#installation-and-setup)

</div>

---

## Table of Contents

1. [Project Overview](#project-overview)
2. [Key Features](#key-features)
3. [Technology Stack](#technology-stack)
4. [System Architecture](#system-architecture)
5. [Project Structure](#project-structure)
6. [Prerequisites](#prerequisites)
7. [Installation and Setup](#installation-and-setup)
8. [Environment Variables](#environment-variables)
9. [API Documentation](#api-documentation)
10. [Database Design](#database-design)
11. [Event-Driven Architecture](#event-driven-architecture)
12. [Testing](#testing)
13. [Error Handling and Security](#error-handling-and-security)
14. [Logging and Monitoring](#logging-and-monitoring)
15. [Troubleshooting](#troubleshooting)
16. [Future Improvements](#future-improvements)
17. [Project Status and Author](#project-status-and-author)

---

## Project Overview

The **Event-Driven Task Management API** is a multi-service backend system demonstrating how modern distributed backends stay fast, reliable, and loosely coupled.

- **Real-world problem**: In traditional monolithic REST APIs, triggering downstream work (such as sending notifications, updating analytics, or indexing search records) directly inside `POST`/`PUT` request handlers increases API latency, tightly couples unrelated subsystems, and creates single points of failure.
- **Architectural solution**: This system persists user and task mutations in **PostgreSQL**, stages domain events atomically in a **Transactional Outbox** table within the same database transaction, publishes persistent events to **RabbitMQ** with **publisher confirms**, and returns HTTP responses immediately without waiting for downstream processing. A standalone **background worker** consumes those events asynchronously with durable idempotency and dead-letter queue protection.
- **Primary objectives**:
  - Maintain clean separation of concerns via layered architecture and the **Repository Pattern**.
  - Prevent silent event loss during temporary message broker outages.
  - Guarantee reproducible startup ordering with Docker Compose health checks (`depends_on: condition: service_healthy`).
  - Provide machine-readable observability via structured single-line JSON logs.
  - Validate behavior thoroughly with isolated unit tests and live containerized integration tests.

---

## Key Features

- **RESTful API (FastAPI)** — Full user and task management with pagination, dynamic multi-filter querying, and interactive OpenAPI/Swagger documentation at `/docs`.
- **Complete CRUD Operations** — Create, list, retrieve, update, and delete tasks; create, list, and retrieve users.
- **PostgreSQL Persistence** — Relational schema initialized automatically via `init.sql` with primary keys, foreign keys (`ON DELETE RESTRICT`), uniqueness checks, check constraints, indexes, and an automatic `updated_at` trigger.
- **Repository & Service Layers** — Zero SQL in HTTP controllers; SQLAlchemy queries and database error translation live exclusively in dedicated repository classes (`UserRepository`, `TaskRepository`, `OutboxRepository`).
- **Transactional Outbox Pattern** — Task mutations and outgoing domain events are written in a single atomic PostgreSQL transaction, eliminating the classic dual-write gap. A background `OutboxRelay` retries any events left pending during a broker outage.
- **RabbitMQ Topic Exchange & Durable Queues** — Persistent messages (`delivery_mode=2`), publisher confirms, automatic reconnection with exponential backoff, and dead-letter exchange/queue (`task_events_dlx` / `task_events_dlq`) isolation.
- **Standalone Background Worker** — Separate container with no HTTP server that validates shared Pydantic event schemas, enforces durable idempotency via PostgreSQL `processed_events`, emits structured JSON logs, handles bounded retries, and shuts down gracefully on `SIGTERM`/`SIGINT`.
- **Custom Header Authorization** — Uniform `X-User-ID` validation middleware protecting task mutation endpoints (`POST`, `PUT`, `DELETE`) and returning `401 Unauthorized` before body parsing.
- **Centralized Error Handling** — Consistent `{ "error_code": "...", "message": "..." }` JSON schema across all `4xx` and `5xx` responses (including Pydantic validation errors mapped to HTTP `400`).
- **Structured JSON Logging** — Single-line JSON logs with `timestamp`, `level`, `service`, `message`, `request_id`, `event_id`, `task_id`, and `user_id` across both services.
- **Active Health Probes** — `GET /health` actively executes `SELECT 1` on PostgreSQL and a passive `exchange_declare` against RabbitMQ; the worker maintains an active heartbeat file.
- **Docker Compose Orchestration** — Multi-stage non-root Dockerfiles, private bridge network, named persistent volumes, and health-gated startup order.
- **Automated Testing Suite** — 64 isolated unit tests (mocks + SQLite with foreign keys) and 8 live end-to-end integration tests running against an isolated `docker-compose.test.yml` stack.

---

## Technology Stack

| Category | Technology | Version | Purpose |
| --- | --- | --- | --- |
| Language & Runtime | Python | `3.12+` (`python:3.12-slim`) | Core runtime for API, worker, and tests |
| Web Framework | FastAPI | `0.115.6` | REST API routing, OpenAPI generation, dependency injection |
| ASGI Server | Uvicorn | `0.34.0` | High-performance async HTTP server |
| Validation & Config | Pydantic / pydantic-settings | `2.10.4` / `2.7.1` | Request/response schemas, shared event validation, typed env settings |
| Email Validation | email-validator | `2.2.0` | RFC-compliant email format checks |
| Database | PostgreSQL | `15-alpine` | Primary relational data store, outbox, and idempotency ledger |
| ORM / Driver | SQLAlchemy / psycopg2-binary | `2.0.36` / `2.9.10` | Repository persistence, transaction management, PostgreSQL adapter |
| Message Broker | RabbitMQ | `3.13-management-alpine` | Topic exchange, durable queues, DLX/DLQ, Management UI |
| AMQP Client | pika | `1.3.2` | Publisher confirms, durable topology declaration, consumer loop |
| Containerization | Docker / Docker Compose | Engine `29.1.2` / Compose `v2` | Multi-stage non-root builds and multi-service orchestration |
| Automated Testing | Pytest / pytest-cov / HTTPX | `8.3.4` / `6.0.0` / `0.28.1` | Unit tests, coverage reports, live HTTP integration tests |
| Observability | Python `logging` + custom JSON formatter | stdlib | Machine-readable structured logs with request/event correlation |

---

## System Architecture

See [ARCHITECTURE.md](ARCHITECTURE.md) for extended design notes and delivery guarantees.

### 1. High-Level System Architecture

```mermaid
flowchart LR
    Client["HTTP Client / Swagger UI"]
    subgraph Network["Docker Bridge Network (task_network)"]
        API["api-service\n(FastAPI :3000)"]
        DB[("database\n(PostgreSQL 15 :5432)")]
        MQ["message_queue\n(RabbitMQ 3.13 :5672 / :15672)"]
        DLQ["task_events_dlq\n(Dead-Letter Queue)"]
        Worker["worker-service\n(Background Consumer)"]
    end

    Client -->|"REST JSON + X-User-ID"| API
    API -->|"Atomic TX: tasks + outbox_events"| DB
    API -->|"Publish persistent JSON (confirms)"| MQ
    MQ -->|"Deliver task.*"| Worker
    Worker -->|"Idempotency check (processed_events)"| DB
    MQ -->|"Rejected / max-retry messages"| DLQ
```

### 2. API Request and Response Flow

```mermaid
flowchart TD
    Req["Incoming HTTP Request"] --> Ctx["RequestContextMiddleware\n(assigns X-Request-ID & timing)"]
    Ctx --> Auth["XUserIDAuthMiddleware\n(validates X-User-ID on task mutations)"]
    Auth -->|"Missing/invalid"| Err401["401 Unauthorized JSON"]
    Auth -->|"Valid or public route"| Ctrl["Controller (FastAPI Router)\n(Pydantic validation)"]
    Ctrl -->|"Validation error"| Err400["400 VALIDATION_ERROR JSON"]
    Ctrl --> Svc["Service Layer\n(business rules & outbox orchestration)"]
    Svc --> Repo["Repository Layer\n(SQLAlchemy CRUD & error translation)"]
    Repo --> DB[("PostgreSQL")]
    Svc -->|"201 / 200 / 204"| Resp["JSON Response + Access Log"]
    Svc -->|"Domain / DB error"| ErrHandler["Centralized Exception Handler\n{error_code, message}"]
```

### 3. Event-Driven Communication (API, RabbitMQ, and Worker)

```mermaid
sequenceDiagram
    participant C as HTTP Client
    participant A as api-service
    participant DB as PostgreSQL
    participant MQ as RabbitMQ
    participant R as OutboxRelay
    participant W as worker-service

    C->>A: POST /api/tasks (X-User-ID: 1)
    A->>A: Validate header and payload
    A->>DB: BEGIN -> INSERT tasks -> INSERT outbox_events (pending) -> COMMIT
    A->>MQ: basic_publish(task.created, persistent, confirm)
    alt Broker healthy
        MQ-->>A: Publisher Confirm (ACK)
        A->>DB: UPDATE outbox_events SET status='published'
    else Broker temporarily down
        A->>DB: Increment attempts, retain status='pending'
        Note over R,MQ: Retries every OUTBOX_RELAY_INTERVAL_SECONDS
        R->>MQ: Republish pending outbox events
        MQ-->>R: Publisher Confirm (ACK)
        R->>DB: UPDATE outbox_events SET status='published'
    end
    A-->>C: 201 Created (does not wait for worker)
    MQ->>W: Deliver TaskCreatedEvent
    W->>DB: INSERT processed_events ON CONFLICT DO NOTHING
    W->>W: Emit structured JSON log
    W-->>MQ: basic_ack
```

### 4. Database Interaction & Layered Architecture

```mermaid
flowchart LR
    UC["user_controller.py"] --> US["UserService"] --> UR["UserRepository"]
    TC["task_controller.py"] --> TS["TaskService"] --> TR["TaskRepository"]
    TS --> UR
    TS --> OR["OutboxRepository"]
    OR2["OutboxRelay"] --> OR
    UR --> PG[("PostgreSQL\nusers | tasks | outbox_events | processed_events")]
    TR --> PG
    OR --> PG
    IS["PostgresIdempotencyStore\n(worker-service)"] --> PG
```

### 5. Task Creation and Update Event Lifecycle

```mermaid
stateDiagram-v2
    [*] --> StagedInOutbox : DB commit (task + outbox_events)
    StagedInOutbox --> PublishedToExchange : Publisher confirm ACK
    StagedInOutbox --> RetryPending : Broker unreachable
    RetryPending --> PublishedToExchange : OutboxRelay succeeds
    PublishedToExchange --> DeliveredToWorker : Routed via task.*
    DeliveredToWorker --> ProcessedAndAcked : Schema valid & event_id newly claimed
    DeliveredToWorker --> DuplicateSkippedAndAcked : event_id already in processed_events
    DeliveredToWorker --> RequeuedForRetry : Transient error (retry < WORKER_MAX_RETRIES)
    RequeuedForRetry --> DeliveredToWorker
    DeliveredToWorker --> DeadLettered : Malformed JSON, invalid schema, or max retries
    DeadLettered --> [*]
    ProcessedAndAcked --> [*]
    DuplicateSkippedAndAcked --> [*]
```

### Component Responsibilities

| Component | Container Name | Responsibility |
| --- | --- | --- |
| `api` | `task_mgr_api` | Serves REST API, enforces `X-User-ID`, coordinates PostgreSQL + Transactional Outbox, publishes confirmed events, runs background `OutboxRelay`, exposes active `/health` |
| `worker` | `task_mgr_worker` | Background-only AMQP consumer (no HTTP server); validates event schemas, tracks idempotency in PostgreSQL, emits structured JSON logs, manages retries and DLQ routing, updates heartbeat file |
| `database` | `task_mgr_database` | Persists `users`, `tasks`, `outbox_events`, and `processed_events` with constraints, indexes, trigger, and initial seed records |
| `message_queue` | `task_mgr_rabbitmq` | Hosts durable `task_events_exchange`, `task_events_queue`, `task_events_dlx`, `task_events_dlq`, and web Management UI |

---

## Project Structure

```text
Event-Driven-Task-Management-API-with-RabbitMQ-PostgreSQL-and-Docker-Compose/
├── api-service/
│   ├── app/
│   │   ├── controllers/        # FastAPI routers (health, users, tasks) — zero SQL
│   │   ├── services/           # Business logic, uniqueness checks, outbox orchestration
│   │   ├── repositories/       # SQLAlchemy repositories & DB error translation
│   │   ├── models/             # ORM models (Base, User, Task, OutboxEvent)
│   │   ├── schemas/            # Pydantic request/response & pagination schemas
│   │   ├── middleware/         # Request context, X-User-ID auth, centralized error handlers
│   │   ├── messaging/          # RabbitMQPublisher (confirms) & OutboxRelay thread
│   │   ├── database/           # SQLAlchemy engine, session factory, DB health probe
│   │   ├── logging/            # Structured single-line JSON log formatter
│   │   ├── config.py           # Typed Pydantic Settings
│   │   ├── exceptions.py       # Domain exception hierarchy & error codes
│   │   └── main.py             # App factory, lifespan hooks, graceful shutdown
│   ├── Dockerfile              # Multi-stage build, non-root appuser, HTTP healthcheck
│   └── requirements.txt        # Pinned API dependencies
├── worker-service/
│   ├── app/
│   │   ├── consumers/          # TaskConsumer lifecycle coordinator
│   │   ├── handlers/           # Event parsing, schema validation, idempotency, JSON logging
│   │   ├── messaging/          # Resilient RabbitMQConsumer (ack/nack, retries, DLQ)
│   │   ├── database/           # PostgresIdempotencyStore & InMemoryIdempotencyStore
│   │   ├── logging/            # Structured single-line JSON log formatter
│   │   ├── config.py           # Typed worker Pydantic Settings
│   │   └── main.py             # Standalone entrypoint with SIGTERM/SIGINT handlers
│   ├── Dockerfile              # Multi-stage build, non-root workeruser, heartbeat healthcheck
│   └── requirements.txt        # Pinned worker dependencies
├── common/
│   ├── constants/              # Exchange/queue/routing keys, event types, TaskStatus enum
│   ├── events/                 # Factory builders for TaskCreatedEvent & TaskUpdatedEvent
│   └── schemas/                # Shared Pydantic event envelope & parse_task_event()
├── tests/
│   ├── unit/                   # 64 isolated unit tests (6 modules)
│   ├── integration/            # 8 live end-to-end integration tests (3 modules)
│   ├── conftest.py             # Root test import configuration
│   └── README.md               # Test execution guide
├── docker-compose.yml          # Main 4-service stack orchestration
├── docker-compose.test.yml     # Isolated test stack with parameterized host ports
├── init.sql                    # Schema, constraints, indexes, trigger, 3 users, 5 tasks
├── .env.example                # Environment variable template (no real secrets)
├── .dockerignore               # Excludes venv, secrets, tests, caches from Docker builds
├── .gitignore                  # Excludes .env, .venv, caches, coverage artifacts
├── pytest.ini                  # Pytest markers (unit, integration) & defaults
├── requirements-dev.txt        # Pinned local dev & testing dependencies
├── ARCHITECTURE.md             # Deep-dive architecture & reliability notes
└── README.md                   # Project documentation
```

---

## Prerequisites

- **Docker Desktop** (or Docker Engine with **Docker Compose v2**)
- **Git**
- **Python 3.12+** *(optional — required only if running Pytest locally outside Docker)*

---

## Installation and Setup

### 1. Clone the repository

```bash
git clone https://github.com/sucha6174/Event-Driven-Task-Management-API-with-RabbitMQ-PostgreSQL-and-Docker-Compose.git
cd Event-Driven-Task-Management-API-with-RabbitMQ-PostgreSQL-and-Docker-Compose
```

### 2. Configure environment variables

```bash
# macOS / Linux / Git Bash
cp .env.example .env

# Windows PowerShell
Copy-Item .env.example .env
```

Update placeholder passwords in `.env` as needed. Never commit `.env`.

### 3. Build and start all four services

```bash
docker compose up --build -d --wait
```

> If host ports `3000` or `5432` are already in use on your machine, override `API_PORT` and `DB_PORT` in `.env` (for example `API_PORT=3010` and `DB_PORT=5434`).

### 4. Verify container health

```bash
docker compose ps
```

All four containers (`task_mgr_api`, `task_mgr_database`, `task_mgr_rabbitmq`, `task_mgr_worker`) should display `healthy`.

### 5. Access the API & management interfaces

```bash
curl http://localhost:3000/health
```

- **API Base URL**: `http://localhost:3000` *(or `http://localhost:<API_PORT>`)*
- **Swagger UI (`/docs`)**: `http://localhost:3000/docs`
- **ReDoc (`/redoc`)**: `http://localhost:3000/redoc`
- **RabbitMQ Management UI**: `http://localhost:15672` *(credentials from `MQ_USER` / `MQ_PASSWORD` in `.env`)*

### 6. Stop the services

```bash
# Stop containers while preserving database and RabbitMQ volumes
docker compose down

# Stop containers and delete persisted volumes (triggers fresh init.sql on next startup)
docker compose down -v
```

---

## Environment Variables

All required variables are declared in [.env.example](.env.example).

| Variable | Purpose | Example Placeholder Value |
| --- | --- | --- |
| `DB_HOST` | PostgreSQL hostname (Docker service name inside Compose) | `database` |
| `DB_PORT` | Host port mapped to PostgreSQL (`5432` inside container) | `5432` |
| `DB_USER` | PostgreSQL database user | `taskadmin` |
| `DB_PASSWORD` | PostgreSQL password (placeholder only) | `change_me_local_dev_password` |
| `DB_NAME` | PostgreSQL database name | `task_db` |
| `DB_POOL_SIZE` | SQLAlchemy connection pool size | `10` |
| `DB_MAX_OVERFLOW` | Maximum overflow connections above pool size | `20` |
| `MQ_HOST` | RabbitMQ hostname (Docker service name inside Compose) | `message_queue` |
| `MQ_PORT` | AMQP port (`5672`) | `5672` |
| `MQ_MANAGEMENT_PORT` | RabbitMQ Management UI port | `15672` |
| `MQ_USER` | RabbitMQ username | `taskmq` |
| `MQ_PASSWORD` | RabbitMQ password (placeholder only) | `change_me_local_mq_password` |
| `MQ_VHOST` | RabbitMQ virtual host | `/` |
| `MQ_EXCHANGE` | Durable topic exchange name | `task_events_exchange` |
| `MQ_QUEUE` | Durable main consumer queue name | `task_events_queue` |
| `MQ_DLX` | Durable dead-letter exchange name | `task_events_dlx` |
| `MQ_DLQ` | Durable dead-letter queue name | `task_events_dlq` |
| `MQ_HEARTBEAT` | AMQP heartbeat interval (seconds) | `30` |
| `MQ_CONNECTION_RETRIES` | Startup connection retry attempts | `15` |
| `MQ_RETRY_DELAY_SECONDS` | Initial retry delay (seconds, exponential backoff) | `2.0` |
| `API_HOST` | Bind interface for Uvicorn | `0.0.0.0` |
| `API_PORT` | API HTTP port exposed by container | `3000` |
| `APP_ENV` | Runtime environment label | `development` |
| `LOG_LEVEL` | Minimum JSON log level | `INFO` |
| `OUTBOX_RELAY_INTERVAL_SECONDS` | Polling interval for retrying pending outbox events | `5.0` |
| `OUTBOX_BATCH_SIZE` | Max pending outbox records processed per relay cycle | `50` |
| `WORKER_PREFETCH_COUNT` | RabbitMQ QoS prefetch limit per worker | `10` |
| `WORKER_MAX_RETRIES` | Max retry attempts before routing message to DLQ | `3` |
| `WORKER_HEARTBEAT_FILE` | Path updated by worker loop for Docker healthcheck | `/tmp/worker_heartbeat` |
| `WORKER_HEARTBEAT_INTERVAL_SECONDS` | Configured heartbeat interval (seconds) | `5.0` |

> `docker-compose.test.yml` also supports optional port overrides (`TEST_DB_PORT`, `TEST_MQ_PORT`, `TEST_MQ_MANAGEMENT_PORT`, `TEST_API_PORT`) defaulting to `5433`, `5673`, `15673`, and `3001`.

---

## API Documentation

### Endpoint Reference

| Method | Endpoint | Description | Required Headers | Success | Key Error Responses |
| --- | --- | --- | --- | --- | --- |
| `GET` | `/health` | Active probe of PostgreSQL & RabbitMQ | None | `200 OK` | `503 Service Unavailable` |
| `POST` | `/api/users` | Create a new user | `Content-Type: application/json` | `201 Created` | `400 VALIDATION_ERROR`, `409 DUPLICATE_USERNAME` / `DUPLICATE_EMAIL` |
| `GET` | `/api/users` | List users (`?page=1&limit=10`) | None | `200 OK` | `400 VALIDATION_ERROR` |
| `GET` | `/api/users/{id}` | Retrieve a single user | None | `200 OK` | `400 VALIDATION_ERROR`, `404 USER_NOT_FOUND` |
| `POST` | `/api/tasks` | Create a task & publish `TaskCreatedEvent` | `X-User-ID`, `Content-Type: application/json` | `201 Created` | `400 VALIDATION_ERROR` / `INVALID_ASSIGNED_USER`, `401 UNAUTHORIZED` |
| `GET` | `/api/tasks` | List tasks (`?page=1&limit=10&status=&assigned_to=`) | None | `200 OK` | `400 VALIDATION_ERROR` |
| `GET` | `/api/tasks/{id}` | Retrieve a single task | None | `200 OK` | `400 VALIDATION_ERROR`, `404 TASK_NOT_FOUND` |
| `PUT` | `/api/tasks/{id}` | Update task fields & publish `TaskUpdatedEvent` | `X-User-ID`, `Content-Type: application/json` | `200 OK` | `400 VALIDATION_ERROR`, `401 UNAUTHORIZED`, `404 TASK_NOT_FOUND` |
| `DELETE` | `/api/tasks/{id}` | Delete an existing task | `X-User-ID` | `204 No Content` | `400 VALIDATION_ERROR`, `401 UNAUTHORIZED`, `404 TASK_NOT_FOUND` |

### Request & Response Examples

#### `GET /health`

```json
{
  "status": "healthy",
  "service": "api-service",
  "dependencies": {
    "database": "healthy",
    "message_queue": "healthy"
  }
}
```

#### `POST /api/users`

Validation: `username` (3–50 chars, unique, trimmed), `email` (valid email, unique, normalized lowercase).

```bash
curl -X POST http://localhost:3000/api/users \
  -H "Content-Type: application/json" \
  -d '{"username": "dana_eng", "email": "dana.eng@example.com"}'
```

Response (`201 Created`):

```json
{
  "id": 4,
  "username": "dana_eng",
  "email": "dana.eng@example.com",
  "created_at": "2026-12-20T08:32:04.004051Z"
}
```

#### `GET /api/users?page=1&limit=10`

Response (`200 OK`):

```json
{
  "items": [
    {
      "id": 1,
      "username": "alice_dev",
      "email": "alice.dev@example.com",
      "created_at": "2026-12-20T08:31:40.610000Z"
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

#### `POST /api/tasks`

Validation: `title` (5–100 chars), `description` (optional, max 500 chars), `status` (`pending` | `in-progress` | `completed`, default `pending`), `assigned_to` (existing user ID, returned as `assigned_to_user_id`).

```bash
curl -X POST http://localhost:3000/api/tasks \
  -H "Content-Type: application/json" \
  -H "X-User-ID: 1" \
  -d '{
    "title": "Configure automated backups",
    "description": "Schedule daily PostgreSQL snapshots.",
    "assigned_to": 2
  }'
```

Response (`201 Created`):

```json
{
  "id": 6,
  "title": "Configure automated backups",
  "description": "Schedule daily PostgreSQL snapshots.",
  "status": "pending",
  "assigned_to_user_id": 2,
  "created_at": "2026-12-20T08:32:04.004051Z",
  "updated_at": "2026-12-20T08:32:04.004051Z"
}
```

#### `GET /api/tasks?status=pending&assigned_to=2&page=1&limit=10`

Supports pagination, filtering by `status`, filtering by `assigned_to`, or combining both filters. Returns the same `{ "items": [...], "pagination": { ... } }` envelope.

#### `PUT /api/tasks/{id}`

At least one of `title`, `description`, or `status` must be provided.

```bash
curl -X PUT http://localhost:3000/api/tasks/6 \
  -H "Content-Type: application/json" \
  -H "X-User-ID: 1" \
  -d '{"status": "completed"}'
```

Response (`200 OK`):

```json
{
  "id": 6,
  "title": "Configure automated backups",
  "description": "Schedule daily PostgreSQL snapshots.",
  "status": "completed",
  "assigned_to_user_id": 2,
  "created_at": "2026-12-20T08:32:04.004051Z",
  "updated_at": "2026-12-20T08:32:04.035723Z"
}
```

#### `DELETE /api/tasks/{id}`

```bash
curl -X DELETE http://localhost:3000/api/tasks/6 -H "X-User-ID: 1"
```

Response: `204 No Content` (empty body).

---

## Database Design

`init.sql` is mounted read-only into `/docker-entrypoint-initdb.d/init.sql` and runs automatically on fresh PostgreSQL volume initialization.

```mermaid
erDiagram
    users ||--o{ tasks : "assigned_to_user_id"
    users {
        int id PK
        varchar username UK
        varchar email UK
        timestamptz created_at
    }
    tasks {
        int id PK
        varchar title
        varchar description
        task_status status
        int assigned_to_user_id FK
        timestamptz created_at
        timestamptz updated_at
    }
    outbox_events {
        int id PK
        varchar event_id UK
        varchar event_type
        varchar routing_key
        jsonb payload
        varchar status
        int attempts
        text last_error
        timestamptz created_at
        timestamptz published_at
    }
    processed_events {
        varchar event_id PK
        varchar event_type
        int task_id
        timestamptz processed_at
    }
```

### Tables & Constraints

- **`users`**: `id` (`SERIAL PRIMARY KEY`), `username` (`VARCHAR(50) UNIQUE`, length `3..50`), `email` (`VARCHAR(255) UNIQUE`), `created_at`.
- **`tasks`**: `id` (`SERIAL PRIMARY KEY`), `title` (`VARCHAR(100)`, length `5..100`), `description` (`VARCHAR(500)`, nullable), `status` (`task_status` enum: `pending`, `in-progress`, `completed`, default `pending`), `assigned_to_user_id` (`INTEGER NOT NULL REFERENCES users(id) ON DELETE RESTRICT ON UPDATE CASCADE`), `created_at`, `updated_at` (auto-maintained by trigger `trg_tasks_updated_at`).
- **`outbox_events`**: Transactional outbox table tracking event `status` (`pending`, `published`, `failed`), `attempts`, `last_error`, `created_at`, and `published_at`.
- **`processed_events`**: Durable idempotency ledger keyed by `event_id` so the background worker processes redelivered events only once across restarts.
- **Indexes**: `idx_tasks_status`, `idx_tasks_assigned_to_user_id`, `idx_tasks_status_assigned_to`, `idx_tasks_created_at`, `idx_outbox_events_status_created`.

### Seed Data (Idempotent `ON CONFLICT DO NOTHING`)

- **3 initial users**: `alice_dev` (`id=1`), `bob_ops` (`id=2`), `carol_qa` (`id=3`).
- **5 initial tasks**: Spanning `completed`, `in-progress`, and `pending` statuses across all 3 users. Serial sequences are synchronized via `setval(...)` so subsequent inserts never collide.

---

## Event-Driven Architecture

### RabbitMQ Topology

| Component | Name | Type | Durable | Binding / Arguments |
| --- | --- | --- | --- | --- |
| Topic Exchange | `task_events_exchange` | `topic` | Yes | Receives `task.created` and `task.updated` |
| Main Queue | `task_events_queue` | classic | Yes | Bound to `task.*`; DLX set to `task_events_dlx` (`task.dead`) |
| Dead-Letter Exchange | `task_events_dlx` | `direct` | Yes | Routes failed/malformed messages |
| Dead-Letter Queue | `task_events_dlq` | classic | Yes | Bound to `task.dead` for inspection/replay |

### Event Payloads

**`TaskCreatedEvent`** (routing key: `task.created`)

```json
{
  "event_id": "e237a45f-9177-4323-8107-1a45449b2075",
  "event_type": "TaskCreatedEvent",
  "event_version": "1.0",
  "timestamp": "2026-12-20T08:32:04.011915Z",
  "source": "api-service",
  "task_id": 6,
  "title": "Live Docker Verification",
  "assigned_to_user_id": 2,
  "status": "pending"
}
```

**`TaskUpdatedEvent`** (routing key: `task.updated`)

```json
{
  "event_id": "5c687746-6d6f-4571-9537-27be1d4fc31a",
  "event_type": "TaskUpdatedEvent",
  "event_version": "1.0",
  "timestamp": "2026-12-20T08:32:04.038973Z",
  "source": "api-service",
  "task_id": 6,
  "new_status": "completed",
  "title": "Live Docker Verification",
  "assigned_to_user_id": 2
}
```

### Delivery Reliability

- **Atomic Transactional Outbox**: Every task create/update writes both the `tasks` row and `outbox_events` row inside one PostgreSQL transaction.
- **Persistent Messages & Publisher Confirms**: `RabbitMQPublisher` enables `confirm_delivery()` and publishes with `delivery_mode=Persistent` (`2`) and `mandatory=True`.
- **Automatic Recovery**: If RabbitMQ is temporarily unreachable, `OutboxRelay` retains the event as `pending` and retries publishing on `OUTBOX_RELAY_INTERVAL_SECONDS`.
- **Manual Acknowledgment, Retry, & DLQ**: `RabbitMQConsumer` uses `auto_ack=False` and `basic_qos(prefetch_count=WORKER_PREFETCH_COUNT)`. Malformed JSON or schema errors are `nack`ed with `requeue=False` directly to `task_events_dlq`. Transient errors republish with an incremented `x-retry-count` header up to `WORKER_MAX_RETRIES`, then route to the DLQ.
- **Durable Idempotency**: `PostgresIdempotencyStore` executes `INSERT INTO processed_events ... ON CONFLICT (event_id) DO NOTHING RETURNING event_id` so redeliveries are skipped safely.

---

## Testing

The test suite separates fast, isolated **unit tests** from full containerized **integration tests**. See [tests/README.md](tests/README.md) for additional details.

### Test Coverage Overview

| Category | Modules | Test Count | Infrastructure |
| --- | --- | --- | --- |
| **Unit Tests** (`-m unit`) | `test_validation.py`, `test_repositories.py`, `test_services.py`, `test_auth_and_errors.py`, `test_events_and_publisher.py`, `test_worker_handler.py` | **64** | Mocks + in-memory SQLite (`PRAGMA foreign_keys=ON`) |
| **Integration Tests** (`-m integration`) | `test_users_api.py`, `test_tasks_api.py`, `test_event_driven_flow.py` | **8** | Live PostgreSQL 15, RabbitMQ 3.13, FastAPI API, and worker via `docker-compose.test.yml` |
| **Total** | **9 modules** | **72** | — |

### Commands

```bash
# 1. Install dev dependencies (one-time)
pip install -r requirements-dev.txt

# 2. Run unit tests (no Docker required)
pytest -m unit

# 3. Run unit tests with coverage
pytest -m unit --cov=api-service/app --cov=common --cov-report=term-missing

# 4. Run full end-to-end integration tests in isolation
docker compose -p task_api_test -f docker-compose.test.yml up --build -d --wait
pytest -m integration -v
docker compose -p task_api_test -f docker-compose.test.yml logs test_worker --tail 20
docker compose -p task_api_test -f docker-compose.test.yml down -v
```

### Verified Execution Results

- **Unit tests**: `64 passed, 0 failed` (`1.24s`; `77%` statement coverage reported across `api-service/app` and `common` on the preceding coverage run before a 4-line reconnect guard in `worker-service`).
- **Integration tests**: `8 passed, 0 failed` (`2.43s`) against a live `task_api_test` stack (`test_api`, `test_database`, `test_message_queue`, `test_worker` — all healthy), verifying:
  - Seeded users (`>= 3`) and tasks (`>= 5`), plus PostgreSQL foreign key enforcement.
  - Full user & task CRUD, pagination, filtering, validation (`400`), conflicts (`409`), not found (`404`), and `X-User-ID` enforcement (`401`).
  - Live RabbitMQ delivery of `TaskCreatedEvent` and `TaskUpdatedEvent`, DLQ presence, `outbox_events` marked `published`, and `processed_events` recorded by the background worker.

---

## Error Handling and Security

### Standardized Error Format

Every `4xx` and `5xx` response returns a consistent JSON object without exposing SQL queries, credentials, or stack traces:

```json
{
  "error_code": "TASK_NOT_FOUND",
  "message": "Task with ID 6 was not found."
}
```

| HTTP Status | Error Code(s) | Cause |
| --- | --- | --- |
| `400 Bad Request` | `VALIDATION_ERROR`, `INVALID_ASSIGNED_USER` | Invalid schema input (FastAPI validation errors remapped from `422` to `400`) or nonexistent `assigned_to` user |
| `401 Unauthorized` | `UNAUTHORIZED` | Missing, empty, or non-positive-integer `X-User-ID` header on task mutations |
| `404 Not Found` | `USER_NOT_FOUND`, `TASK_NOT_FOUND`, `NOT_FOUND` | Resource or route does not exist |
| `409 Conflict` | `DUPLICATE_USERNAME`, `DUPLICATE_EMAIL`, `CONFLICT` | Uniqueness violation on user creation |
| `500 Internal Server Error` | `DATABASE_ERROR`, `INTERNAL_SERVER_ERROR` | Unexpected database or server failure |
| `503 Service Unavailable` | `MESSAGE_QUEUE_PUBLISH_FAILED`, `SERVICE_UNAVAILABLE` | Dependency unavailable during active probe or publish |

### Implemented Security Measures & Scope Boundaries

- **Header authentication (`X-User-ID`)**: Applied uniformly by `XUserIDAuthMiddleware` to `POST /api/tasks`, `PUT /api/tasks/{id}`, and `DELETE /api/tasks/{id}` before payload parsing.
- **Container hardening**: Multi-stage Docker builds running as dedicated non-root users (`appuser`, `workeruser`).
- **Secrets hygiene**: Credentials are supplied strictly via environment variables; `.env` is excluded by `.gitignore` and `.dockerignore`.
- **Current scope note**: JWT/OAuth2 authentication, role-based access control (RBAC), and per-task resource-ownership checks are **not** implemented in this project (authentication simulates an upstream API gateway injecting `X-User-ID`).

---

## Logging and Monitoring

Both services emit single-line JSON logs to `stdout` for seamless ingestion by log aggregators (ELK, Loki, Datadog) or local filtering with `jq`.

**Observed API log sample (`api-service`):**

```json
{"timestamp":"2026-12-20T09:00:27.026776+00:00","level":"info","service":"api-service","message":"HTTP request completed","request_id":"304e0244-0599-4ef8-8920-ebb26e2cd752","method":"DELETE","path":"/api/tasks/6","status_code":404,"duration_ms":15.86}
```

**Observed Worker log samples (`worker-service`):**

```json
{"timestamp":"2026-12-20T08:32:04.024149+00:00","level":"info","service":"worker-service","message":"Processed TaskCreatedEvent","event_id":"e237a45f-9177-4323-8107-1a45449b2075","event_type":"TaskCreatedEvent","task_id":6,"title":"Live Docker Verification","assigned_to_user_id":2,"user_id":2,"task_status":"pending","event_timestamp":"2026-12-20T08:32:04.011915+00:00"}
{"timestamp":"2026-12-20T08:32:04.043815+00:00","level":"info","service":"worker-service","message":"Processed TaskUpdatedEvent","event_id":"5c687746-6d6f-4571-9537-27be1d4fc31a","event_type":"TaskUpdatedEvent","task_id":6,"new_status":"completed","assigned_to_user_id":2,"event_timestamp":"2026-12-20T08:32:04.038973+00:00"}
```

### Useful Inspection Commands

```bash
# Follow API and worker logs
docker compose logs -f api worker

# Inspect recent PostgreSQL and RabbitMQ logs
docker compose logs --tail 25 database message_queue

# Check outbox delivery and worker idempotency state
docker compose exec database psql -U taskadmin -d task_db \
  -c "SELECT event_type, status, attempts FROM outbox_events ORDER BY id;"
docker compose exec database psql -U taskadmin -d task_db \
  -c "SELECT event_type, task_id FROM processed_events ORDER BY processed_at;"

# Check error logs using jq
docker compose logs --no-log-prefix api worker | jq 'select(.level=="error")'
```

---

## Troubleshooting

| Issue | Likely Cause | Resolution |
| --- | --- | --- |
| `docker` connects to `localhost:2375` and fails | `DOCKER_HOST` env var overrides Docker Desktop context | Unset `DOCKER_HOST` or pass `docker --context desktop-linux ...` |
| `Bind for 0.0.0.0:5432 failed: port is already allocated` | Another local PostgreSQL/service uses `5432` or `3000` | Set `DB_PORT=5434` and `API_PORT=3010` in `.env` (and `TEST_*_PORT` for tests) |
| Containers exit with `Connection refused` on startup | Broker/DB still initializing | Ensure `depends_on: condition: service_healthy` is active; both services also implement retry loops |
| Edits to `init.sql` do not take effect | PostgreSQL skips `/docker-entrypoint-initdb.d/` on non-empty volumes | Recreate volumes: `docker compose down -v && docker compose up --build -d --wait` |
| Worker healthcheck turns unhealthy | RabbitMQ disconnected or heartbeat file stale (`> 25s`) | Check `docker compose logs worker message_queue` and verify `MQ_*` env vars match |
| Integration tests cannot connect | `docker-compose.test.yml` not running or using overridden ports | Start test stack and set matching `TEST_API_URL`, `TEST_DB_PORT`, `TEST_MQ_PORT` env vars |
| Windows PowerShell `Invoke-WebRequest` hangs on `DELETE` | PowerShell 5.1 invokes legacy IE parser without `-UseBasicParsing` | Prefer `curl.exe --max-time 5` or `Invoke-WebRequest -UseBasicParsing` |

---

## Future Improvements

The following enhancements are **planned ideas** and are **not yet implemented**:

- **JWT / OAuth2 Authentication** — Replace simulated `X-User-ID` header auth with signed tokens and refresh workflows.
- **RBAC & Resource Ownership Checks** — Enforce fine-grained authorization inside `TaskService` (e.g., restricting mutations to owners/admins).
- **Database Migrations (Alembic)** — Version-controlled schema evolution beyond initial `init.sql` bootstrap.
- **API Rate Limiting** — Protect public endpoints with token-bucket or Redis-backed throttling.
- **Distributed Tracing & Metrics** — OpenTelemetry trace propagation across HTTP/AMQP plus Prometheus/Grafana dashboards.
- **Dead-Letter Replay CLI/Service** — Automated inspection and controlled replay of messages in `task_events_dlq`.
- **Cloud Deployment & CI/CD** — Automated GitHub Actions pipelines for linting, tests, image builds, and managed cloud hosting.

---

## Project Status and Author

- **Status**: Complete and verified locally with Docker Compose (**64/64 unit tests** and **8/8 live integration tests** passing). No public cloud deployment URL is currently published.
- **Repository**: [github.com/sucha6174/Event-Driven-Task-Management-API-with-RabbitMQ-PostgreSQL-and-Docker-Compose](https://github.com/sucha6174/Event-Driven-Task-Management-API-with-RabbitMQ-PostgreSQL-and-Docker-Compose)
- **Author**: **sucha6174** ([GitHub Profile](https://github.com/sucha6174))
