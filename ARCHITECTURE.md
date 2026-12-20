# Architecture Documentation

## 1. System Overview

This project implements a decoupled, **Event-Driven Task Management API** orchestrated via Docker Compose. Four independent services communicate over a private bridge network (`task_network`):

```mermaid
flowchart LR
    Client["HTTP Client"]
    API["api-service\n(FastAPI)"]
    DB["database\n(PostgreSQL 15)"]
    MQ["message_queue\n(RabbitMQ 3.13)"]
    DLQ["task_events_dlq\n(Dead-Letter Queue)"]
    Worker["worker-service\n(Standalone Consumer)"]

    Client -->|"REST JSON + X-User-ID"| API
    API -->|"Atomic TX: tasks + outbox_events"| DB
    API -->|"Publisher-confirmed JSON events"| MQ
    MQ -->|"task.* routing key"| Worker
    Worker -->|"Durable idempotency check"| DB
    MQ -->|"Rejected / max-retry messages"| DLQ
```

## 2. Service Responsibilities

| Service | Container | Responsibility | Exposes HTTP |
| --- | --- | --- | --- |
| `api` | `task_mgr_api` | REST endpoints, validation, `X-User-ID` auth, Repository pattern, atomic Transactional Outbox staging, immediate RabbitMQ publishing, background outbox relay, active `/health` checks | Yes (`:3000`) |
| `worker` | `task_mgr_worker` | Durable RabbitMQ consumer, schema validation, PostgreSQL-backed idempotency ledger (`processed_events`), structured JSON logging, retry & DLQ handling, heartbeat healthcheck | No |
| `database` | `task_mgr_database` | Persistent storage for `users`, `tasks`, `outbox_events`, and `processed_events` with foreign keys, uniqueness constraints, check constraints, and indexes | No (`:5432`) |
| `message_queue` | `task_mgr_rabbitmq` | Durable topic exchange, durable queues, routing rules, dead-letter exchange/queue, management UI | Management UI (`:15672`) |

## 3. Database Relationships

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

## 4. API Request & Transactional Outbox Flow

Creating or updating a task solves the classic **dual-write problem** by writing both the domain mutation and the domain event into PostgreSQL within a **single atomic transaction**, then immediately attempting confirmed delivery to RabbitMQ:

```mermaid
sequenceDiagram
    participant C as HTTP Client
    participant A as api-service
    participant DB as PostgreSQL
    participant MQ as RabbitMQ
    participant R as OutboxRelay
    participant W as worker-service

    C->>A: POST /api/tasks (X-User-ID: 1)
    A->>A: Validate X-User-ID & Pydantic schema
    A->>DB: BEGIN -> INSERT tasks -> INSERT outbox_events (pending) -> COMMIT
    A->>MQ: basic_publish(task.created, persistent, confirms)
    alt RabbitMQ available
        MQ-->>A: Publisher Confirm (ACK)
        A->>DB: UPDATE outbox_events SET status='published'
    else RabbitMQ temporarily unreachable
        A->>DB: Increment attempts, keep status='pending'
        Note over R,MQ: Background relay retries pending rows every OUTBOX_RELAY_INTERVAL_SECONDS
        R->>MQ: Retry publish when broker recovers
        MQ-->>R: Publisher Confirm (ACK)
        R->>DB: UPDATE outbox_events SET status='published'
    end
    A-->>C: 201 Created (does not wait for worker)
    MQ->>W: Deliver TaskCreatedEvent
    W->>DB: INSERT processed_events ON CONFLICT DO NOTHING
    W->>W: Emit structured JSON log
    W-->>MQ: basic_ack
```

## 5. RabbitMQ Topology

| Component | Name | Type | Durable | Purpose |
| --- | --- | --- | --- | --- |
| Topic Exchange | `task_events_exchange` | `topic` | Yes | Primary domain event exchange |
| Main Queue | `task_events_queue` | classic queue | Yes | Consumed by `worker-service`, bound to `task.*`, configured with DLX |
| Dead-Letter Exchange | `task_events_dlx` | `direct` | Yes | Receives rejected / poison / max-retry messages |
| Dead-Letter Queue | `task_events_dlq` | classic queue | Yes | Holds failed messages for inspection & replay, bound to `task.dead` |

Routing keys:
- `task.created` -> `TaskCreatedEvent`
- `task.updated` -> `TaskUpdatedEvent`
- `task.*` -> bound to `task_events_queue`
- `task.dead` -> bound to `task_events_dlq`

## 6. Reliability & Delivery Guarantees

- **Atomic persistence (Transactional Outbox)**: A task mutation and its corresponding event record are committed in one PostgreSQL transaction. No event is silently dropped if RabbitMQ crashes right after commit.
- **At-least-once delivery**: `OutboxRelay` guarantees pending events are eventually published once RabbitMQ recovers; RabbitMQ persists durable messages to disk (`delivery_mode=2`) with publisher confirms enabled.
- **Idempotent consumption**: `worker-service` checks and records `event_id` atomically inside PostgreSQL's `processed_events` table before emitting business logs, safely ignoring redelivered duplicates across worker restarts and horizontally scaled replicas.
- **Poison message isolation**: Malformed JSON, schema violations, or messages exceeding `WORKER_MAX_RETRIES` are `nack`ed with `requeue=False` and routed to `task_events_dlq` so bad payloads never stall the consumer.
- **Active health probes**:
  - `GET /health` runs `SELECT 1` on PostgreSQL and a passive `exchange_declare` against RabbitMQ (rather than only checking whether a channel object exists).
  - `worker-service` updates a heartbeat file only while its RabbitMQ consumer loop is actively connected and processing data events.

## 7. Security & Known Scope Boundaries

- **Header-based authentication (`X-User-ID`)**: Applied uniformly to `POST /api/tasks`, `PUT /api/tasks/{id}`, and `DELETE /api/tasks/{id}` via `XUserIDAuthMiddleware`. Missing, empty, or non-positive-integer headers immediately return `401 Unauthorized` before body parsing.
- **No JWT/RBAC layer by design**: Per project requirements, authentication simulates an upstream API gateway injecting `X-User-ID`. For multi-tenant production deployments, add upstream JWT/OAuth2 validation and service-layer ownership/RBAC checks (e.g., comparing `requesting_user_id` against a `created_by_user_id` or `assigned_to_user_id` column).
- **Safe error responses**: Centralized exception handlers guarantee every `4xx`/`5xx` response uses `{ "error_code": "...", "message": "..." }` and never leaks credentials, SQL statements, or stack traces.
