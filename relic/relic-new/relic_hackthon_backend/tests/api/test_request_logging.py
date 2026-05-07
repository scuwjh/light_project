from __future__ import annotations

import logging

import pytest
from fastapi.testclient import TestClient

from relic_backend.main import create_app
from relic_backend.testing.fake_llm import FakeLLMClient


def build_client() -> TestClient:
    app = create_app(
        database_url="sqlite+pysqlite:///:memory:",
        llm_client_override=FakeLLMClient(),
    )
    return TestClient(app)


def test_http_request_logging_contains_request_context(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.INFO)
    client = build_client()

    response = client.post(
        "/api/v1/sessions/group",
        headers={"Device-ID": "device-test-001"},
        json={"relic_ids": ["relic_001", "relic_002"], "topic": "青铜器工艺"},
    )

    assert response.status_code == 200
    assert any(
        "http request start" in message
        and "method=POST" in message
        and "path=/api/v1/sessions/group" in message
        and "device_id=device-test-001" in message
        and "relic_ids" in message
        for message in caplog.messages
    )
    assert any(
        "http request end" in message
        and "method=POST" in message
        and "path=/api/v1/sessions/group" in message
        and "status_code=200" in message
        for message in caplog.messages
    )
