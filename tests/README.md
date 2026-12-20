# Automated Test Suite

This test suite separates fast isolated unit tests from full end-to-end integration tests running against real PostgreSQL, RabbitMQ, API, and background worker containers.

## Prerequisites

Install development dependencies:

```bash
pip install -r requirements-dev.txt
```

## Running Unit Tests

Unit tests use mocks and in-memory SQLite (with foreign keys enabled) and require no running containers:

```bash
pytest -m unit
```

## Running Integration Tests

1. Start the isolated integration test stack:

```bash
docker compose -f docker-compose.test.yml up --build -d --wait
```

2. Run integration tests against live PostgreSQL, RabbitMQ, API, and worker:

```bash
pytest -m integration
```

3. Verify worker structured JSON logs:

```bash
docker compose -f docker-compose.test.yml logs test_worker
```

4. Tear down the test stack and remove temporary volumes:

```bash
docker compose -f docker-compose.test.yml down -v
```
