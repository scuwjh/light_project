from fastapi.testclient import TestClient

from relic_backend.main import app


client = TestClient(app)


def test_health_check() -> None:
    resp = client.get("/api/v1/health")
    assert resp.status_code == 200
    assert resp.json() == {"status": "ok"}
