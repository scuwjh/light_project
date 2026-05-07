from fastapi.testclient import TestClient

from relic_backend.main import create_app


def test_identify_returns_503_when_llm_not_configured(monkeypatch) -> None:
    monkeypatch.delenv("CHARABOARD_API_KEY", raising=False)
    app = create_app(database_url="sqlite+pysqlite:///:memory:", llm_client_override=None)
    client = TestClient(app)

    resp = client.post(
        "/api/v1/sessions/identify",
        headers={"Device-ID": "device-no-llm"},
        json={"image_base64": "data:image/jpeg;base64,dGVzdA=="},
    )

    assert resp.status_code == 503
    assert resp.json()["detail"] == "Identify model is not configured"
