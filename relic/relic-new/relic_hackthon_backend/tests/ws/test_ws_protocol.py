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


def create_session(client: TestClient) -> str:
    resp = client.post(
        "/api/v1/sessions/identify",
        headers=headers(),
        json={"image_base64": "data:image/jpeg;base64,dGVzdA=="},
    )
    assert resp.status_code == 200
    return resp.json()["session_id"]


def test_ws_chat_message_can_stream_back() -> None:
    client = build_client()
    session_id = create_session(client)

    with client.websocket_connect(f"/ws/chat/{session_id}?device_id=device-001") as ws:
        ws.send_json({"type": "chat", "data": {"content": "你好"}})
        event = ws.receive_json()
        assert event["type"] in {"chat_stream", "status_event"}


def test_ws_invalid_event_returns_error() -> None:
    client = build_client()
    session_id = create_session(client)

    with client.websocket_connect(f"/ws/chat/{session_id}?device_id=device-001") as ws:
        ws.send_json({"type": "unknown", "data": {}})
        event = ws.receive_json()
        assert event["type"] == "error"


def test_ws_tool_call_emits_processing() -> None:
    client = build_client()
    session_id = create_session(client)

    with client.websocket_connect(f"/ws/chat/{session_id}?device_id=device-001") as ws:
        ws.send_json(
            {
                "type": "tool_call",
                "data": {
                    "tool_id": "t_image_gen",
                    "params": {"prompt": "复原这把剑"},
                },
            }
        )
        event = ws.receive_json()
        assert event["type"] == "tool_response"
        assert event["data"]["status"] == "processing"


def test_ws_stream_final_packet_has_is_final_true() -> None:
    client = build_client()
    session_id = create_session(client)

    with client.websocket_connect(f"/ws/chat/{session_id}?device_id=device-001") as ws:
        ws.send_json({"type": "chat", "data": {"content": "你是谁"}})

        stream_events = []
        for _ in range(50):
            event = ws.receive_json()
            if event["type"] == "chat_stream":
                stream_events.append(event)
                if event["data"]["is_final"]:
                    break

        assert stream_events
        assert stream_events[-1]["data"]["is_final"] is True
        first_message_id = stream_events[0]["data"]["message_id"]
        assert all(item["data"]["message_id"] == first_message_id for item in stream_events)
