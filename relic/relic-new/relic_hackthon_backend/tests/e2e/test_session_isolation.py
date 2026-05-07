from fastapi.testclient import TestClient

from relic_backend.main import create_app
from relic_backend.testing.fake_llm import FakeLLMClient


def build_client() -> TestClient:
    app = create_app(
        database_url="sqlite+pysqlite:///:memory:",
        llm_client_override=FakeLLMClient(),
    )
    return TestClient(app)


def headers(device_id: str = "device-001") -> dict[str, str]:
    return {"Device-ID": device_id}


def create_session(client: TestClient, image_url: str) -> str:
    resp = client.post(
        "/api/v1/sessions/identify",
        headers=headers(),
        json={"image_base64": "data:image/jpeg;base64,dGVzdA==", "image_url": image_url},
    )
    assert resp.status_code == 200
    return resp.json()["session_id"]


def test_session_reconnect_and_isolation() -> None:
    client = build_client()
    s1 = create_session(client, "https://x/y.jpg")
    s2 = create_session(client, "https://x/spear.jpg")

    with client.websocket_connect(f"/ws/chat/{s1}?device_id=device-001") as ws:
        ws.send_json({"type": "chat", "data": {"content": "你是谁"}})
        for _ in range(50):
            event = ws.receive_json()
            if event["type"] == "chat_stream" and event["data"]["is_final"]:
                break

    s1_messages = client.get(f"/api/v1/sessions/{s1}/messages", headers=headers()).json()
    s2_messages = client.get(f"/api/v1/sessions/{s2}/messages", headers=headers()).json()

    assert any("你是谁" in msg["content"] for msg in s1_messages)
    assert not any("你是谁" in msg["content"] for msg in s2_messages)
