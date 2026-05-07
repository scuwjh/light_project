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


def test_single_chat_can_suggest_and_upgrade_to_group() -> None:
    client = build_client()
    create_resp = client.post(
        "/api/v1/sessions/identify",
        headers=headers(),
        json={"image_base64": "data:image/jpeg;base64,dGVzdA=="},
    )
    session_id = create_resp.json()["session_id"]

    suggestion_event = None
    with client.websocket_connect(f"/ws/chat/{session_id}?device_id=device-001") as ws:
        ws.send_json({"type": "chat", "data": {"content": "聊聊工艺"}})
        for _ in range(50):
            event = ws.receive_json()
            if event["type"] == "suggestion":
                suggestion_event = event
                break

    assert suggestion_event is not None
    assert suggestion_event["data"]["suggest_type"] == "new_group"
    assert "relic_002" in suggestion_event["data"]["relic_ids"]

    add_member_resp = client.post(
        f"/api/v1/sessions/{session_id}/members",
        headers=headers(),
        json={"relic_id": "relic_002"},
    )
    assert add_member_resp.status_code == 200
    assert add_member_resp.json()["type"] == "group"

    messages_resp = client.get(f"/api/v1/sessions/{session_id}/messages", headers=headers())
    assert messages_resp.status_code == 200
    messages = messages_resp.json()
    assert any(msg["sender_id"] == "relic_002" and "加入" in msg["content"] for msg in messages)
