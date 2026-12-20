-- =============================================================================
-- Event-Driven Task Management API - PostgreSQL Initialization Script
-- Automatically executed on fresh PostgreSQL container startup via
-- /docker-entrypoint-initdb.d/init.sql
-- =============================================================================

-- Ensure task status enum type exists
DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_type WHERE typname = 'task_status') THEN
        CREATE TYPE task_status AS ENUM ('pending', 'in-progress', 'completed');
    END IF;
END
$$;

-- -----------------------------------------------------------------------------
-- Users table
-- -----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS users (
    id SERIAL PRIMARY KEY,
    username VARCHAR(50) NOT NULL UNIQUE,
    email VARCHAR(255) NOT NULL UNIQUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT chk_users_username_length CHECK (char_length(btrim(username)) >= 3 AND char_length(username) <= 50),
    CONSTRAINT chk_users_email_non_empty CHECK (char_length(btrim(email)) >= 5)
);

-- -----------------------------------------------------------------------------
-- Tasks table
-- -----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS tasks (
    id SERIAL PRIMARY KEY,
    title VARCHAR(100) NOT NULL,
    description VARCHAR(500),
    status task_status NOT NULL DEFAULT 'pending',
    assigned_to_user_id INTEGER NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT fk_tasks_assigned_user
        FOREIGN KEY (assigned_to_user_id)
        REFERENCES users(id)
        ON DELETE RESTRICT
        ON UPDATE CASCADE,
    CONSTRAINT chk_tasks_title_length CHECK (char_length(btrim(title)) >= 5 AND char_length(title) <= 100),
    CONSTRAINT chk_tasks_description_length CHECK (description IS NULL OR char_length(description) <= 500)
);

-- -----------------------------------------------------------------------------
-- Transactional Outbox table (guarantees atomic DB write + event staging)
-- -----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS outbox_events (
    id SERIAL PRIMARY KEY,
    event_id VARCHAR(36) NOT NULL UNIQUE,
    event_type VARCHAR(100) NOT NULL,
    routing_key VARCHAR(100) NOT NULL,
    payload JSONB NOT NULL,
    status VARCHAR(20) NOT NULL DEFAULT 'pending',
    attempts INTEGER NOT NULL DEFAULT 0,
    last_error TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    published_at TIMESTAMPTZ,
    CONSTRAINT chk_outbox_status CHECK (status IN ('pending', 'published', 'failed'))
);

-- -----------------------------------------------------------------------------
-- Processed Events table (durable idempotency ledger for the worker service)
-- -----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS processed_events (
    event_id VARCHAR(36) PRIMARY KEY,
    event_type VARCHAR(100) NOT NULL,
    task_id INTEGER,
    processed_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- -----------------------------------------------------------------------------
-- Indexes
-- -----------------------------------------------------------------------------
CREATE INDEX IF NOT EXISTS idx_tasks_status ON tasks(status);
CREATE INDEX IF NOT EXISTS idx_tasks_assigned_to_user_id ON tasks(assigned_to_user_id);
CREATE INDEX IF NOT EXISTS idx_tasks_status_assigned_to ON tasks(status, assigned_to_user_id);
CREATE INDEX IF NOT EXISTS idx_tasks_created_at ON tasks(created_at DESC);
CREATE INDEX IF NOT EXISTS idx_outbox_events_status_created ON outbox_events(status, created_at);

-- -----------------------------------------------------------------------------
-- Trigger to keep tasks.updated_at current
-- -----------------------------------------------------------------------------
CREATE OR REPLACE FUNCTION set_updated_at_timestamp()
RETURNS TRIGGER AS $$
BEGIN
    NEW.updated_at = NOW();
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

DROP TRIGGER IF EXISTS trg_tasks_updated_at ON tasks;
CREATE TRIGGER trg_tasks_updated_at
    BEFORE UPDATE ON tasks
    FOR EACH ROW
    EXECUTE FUNCTION set_updated_at_timestamp();

-- -----------------------------------------------------------------------------
-- Seed initial users (at least 3) - idempotent for repeatable execution
-- -----------------------------------------------------------------------------
INSERT INTO users (id, username, email) VALUES
    (1, 'alice_dev', 'alice.dev@example.com'),
    (2, 'bob_ops', 'bob.ops@example.com'),
    (3, 'carol_qa', 'carol.qa@example.com')
ON CONFLICT DO NOTHING;

-- -----------------------------------------------------------------------------
-- Seed initial tasks (at least 5) - idempotent for repeatable execution
-- -----------------------------------------------------------------------------
INSERT INTO tasks (id, title, description, status, assigned_to_user_id) VALUES
    (1, 'Design PostgreSQL database schema', 'Define normalized tables, constraints, and indexes for users and tasks.', 'completed', 1),
    (2, 'Configure RabbitMQ topic exchange', 'Set up durable exchange, main queue, dead-letter exchange, and routing bindings.', 'completed', 2),
    (3, 'Implement FastAPI task endpoints', 'Build CRUD endpoints with pagination, filtering, and X-User-ID authorization.', 'in-progress', 1),
    (4, 'Build background worker consumer', 'Consume TaskCreatedEvent and TaskUpdatedEvent messages with idempotency.', 'pending', 2),
    (5, 'Write automated integration tests', 'Verify API lifecycle, PostgreSQL constraints, and RabbitMQ event delivery.', 'pending', 3)
ON CONFLICT DO NOTHING;

-- Synchronize serial sequences after explicit seed IDs
SELECT setval(pg_get_serial_sequence('users', 'id'), COALESCE((SELECT MAX(id) FROM users), 1), true);
SELECT setval(pg_get_serial_sequence('tasks', 'id'), COALESCE((SELECT MAX(id) FROM tasks), 1), true);
