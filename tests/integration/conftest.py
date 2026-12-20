"""Fixtures connecting integration tests to live API, PostgreSQL, and RabbitMQ services."""

import os

import httpx
import pika
import psycopg2
import pytest

TEST_API_URL = os.getenv("TEST_API_URL", "http://127.0.0.1:3001").rstrip("/")
TEST_DB_HOST = os.getenv("TEST_DB_HOST", "127.0.0.1")
TEST_DB_PORT = int(os.getenv("TEST_DB_PORT", "5433"))
TEST_DB_USER = os.getenv("TEST_DB_USER", "tasktest")
TEST_DB_PASSWORD = os.getenv("TEST_DB_PASSWORD", "test_only_password")
TEST_DB_NAME = os.getenv("TEST_DB_NAME", "task_db_test")

TEST_MQ_HOST = os.getenv("TEST_MQ_HOST", "127.0.0.1")
TEST_MQ_PORT = int(os.getenv("TEST_MQ_PORT", "5673"))
TEST_MQ_USER = os.getenv("TEST_MQ_USER", "tasktestmq")
TEST_MQ_PASSWORD = os.getenv("TEST_MQ_PASSWORD", "test_only_mq_password")
TEST_MQ_EXCHANGE = os.getenv("TEST_MQ_EXCHANGE", "task_events_exchange")
TEST_MQ_DLQ = os.getenv("TEST_MQ_DLQ", "task_events_dlq")


@pytest.fixture(scope="session")
def api_client() -> httpx.Client:
    with httpx.Client(base_url=TEST_API_URL, timeout=10.0) as client:
        yield client


@pytest.fixture(scope="session")
def pg_conn():
    conn = psycopg2.connect(
        host=TEST_DB_HOST,
        port=TEST_DB_PORT,
        user=TEST_DB_USER,
        password=TEST_DB_PASSWORD,
        dbname=TEST_DB_NAME,
    )
    conn.autocommit = True
    try:
        yield conn
    finally:
        conn.close()


@pytest.fixture()
def mq_connection():
    credentials = pika.PlainCredentials(TEST_MQ_USER, TEST_MQ_PASSWORD)
    params = pika.ConnectionParameters(
        host=TEST_MQ_HOST,
        port=TEST_MQ_PORT,
        credentials=credentials,
        socket_timeout=5,
    )
    conn = pika.BlockingConnection(params)
    try:
        yield conn
    finally:
        if conn.is_open:
            conn.close()
