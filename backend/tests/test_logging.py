import logging
from io import StringIO
from queue import SimpleQueue
from unittest.mock import Mock
from uuid import UUID

import pytest
import redis
from fastapi.testclient import TestClient

from app.core.logging import ContextQueueHandler, JSONFormatter, RedisStreamHandler, build_entry
from app.core.middleware import _level_for


@pytest.mark.parametrize("incoming", [None, "unsafe value", "valid-id-123"])
def test_request_logging(
    client: TestClient, monkeypatch: pytest.MonkeyPatch, incoming: str | None
) -> None:
    # Alembic настраивает корневой логгер при подготовке тестовой БД.
    queue: SimpleQueue[logging.LogRecord] = SimpleQueue()
    logger = logging.Logger("app.request", logging.INFO)
    logger.addHandler(ContextQueueHandler(queue))
    monkeypatch.setattr("app.core.middleware.logger", logger)
    headers = {"X-Request-ID": incoming} if incoming else {}
    response = client.post(
        "/api/auth/login?token=private-query",
        headers=headers,
        json={"email": "unknown@example.com", "password": "private-password"},
    )
    assert response.status_code == 401
    request_id = response.headers["X-Request-ID"]
    if incoming == "valid-id-123":
        assert request_id == incoming
    else:
        assert UUID(request_id)
    client.get("/health")
    entry = build_entry(queue.get_nowait())
    assert entry["message"] == "POST /api/auth/login 401"
    assert entry["request_id"] == request_id
    assert "private-query" not in str(entry) and "private-password" not in str(entry)
    assert queue.empty()


@pytest.mark.parametrize(
    ("status", "level"),
    [(200, logging.INFO), (403, logging.WARNING), (409, logging.WARNING), (500, logging.ERROR)],
)
def test_request_severity(status: int, level: int) -> None:
    assert _level_for(status) == level


def test_stream_fallback() -> None:
    stream = Mock(spec=redis.Redis)
    stream.xadd.side_effect = redis.ConnectionError()
    output = StringIO()
    fallback = logging.StreamHandler(output)
    fallback.setFormatter(JSONFormatter())
    handler = RedisStreamHandler(stream, "logs", 14, fallback)
    record = logging.makeLogRecord({"msg": "test event", "levelno": logging.INFO})
    handler.emit(record)
    handler.emit(record)
    stream.xadd.assert_called_once()
    assert output.getvalue().count("test event") == 2
