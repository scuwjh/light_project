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


def test_identify_creates_single_session() -> None:
    client = build_client()

    resp = client.post(
        "/api/v1/sessions/identify",
        headers=headers(),
        json={"image_base64": "data:image/jpeg;base64,dGVzdA=="},
    )

    assert resp.status_code == 200
    body = resp.json()
    assert body["session_id"]
    assert body["relic_info"]["id"] == body["identify_title"]
    assert isinstance(body["first_message"], str)
    assert body["identify_title"] == "青花瓷罐"
    assert isinstance(body["identify_subtitle"], str)
    assert isinstance(body["identify_info"], str)


def test_identify_reuses_existing_session_for_same_relic_name() -> None:
    client = build_client()
    payload = {"image_base64": "data:image/jpeg;base64,dGVzdA=="}

    resp1 = client.post("/api/v1/sessions/identify", headers=headers(), json=payload)
    resp2 = client.post("/api/v1/sessions/identify", headers=headers(), json=payload)

    assert resp1.status_code == 200
    assert resp2.status_code == 200
    body1 = resp1.json()
    body2 = resp2.json()
    assert body2["session_id"] == body1["session_id"]
    assert body2["relic_info"]["id"] == "青花瓷罐"

    messages_resp = client.get(f"/api/v1/sessions/{body1['session_id']}/messages", headers=headers())
    assert messages_resp.status_code == 200
    messages = messages_resp.json()
    assert len(messages) == 2


def test_create_group_session() -> None:
    client = build_client()

    resp = client.post(
        "/api/v1/sessions/group",
        headers=headers(),
        json={"relic_ids": ["relic_001", "relic_002"], "topic": "青铜器工艺"},
    )

    assert resp.status_code == 200
    body = resp.json()
    assert body["session_id"]
    assert body["topic"] == "青铜器工艺"
    assert len(body["members"]) == 2


def test_list_relics_includes_all_and_identified() -> None:
    client = build_client()

    list_resp = client.get("/api/v1/sessions/relics", headers=headers())
    assert list_resp.status_code == 200
    payload = list_resp.json()
    all_ids = {item["id"] for item in payload["all_relics"]}
    assert {"relic_001", "relic_002", "relic_003"}.issubset(all_ids)
    assert payload["identified_relics"] == []

    identify_resp = client.post(
        "/api/v1/sessions/identify",
        headers=headers(),
        json={"image_base64": "data:image/jpeg;base64,dGVzdA=="},
    )
    assert identify_resp.status_code == 200
    identified_id = identify_resp.json()["relic_info"]["id"]

    list_after_identify_resp = client.get("/api/v1/sessions/relics", headers=headers())
    assert list_after_identify_resp.status_code == 200
    after_payload = list_after_identify_resp.json()
    identified_ids = {item["id"] for item in after_payload["identified_relics"]}
    assert identified_id in identified_ids
    assert identified_id in {item["id"] for item in after_payload["all_relics"]}


def test_create_manual_group_session() -> None:
    client = build_client()

    resp = client.post(
        "/api/v1/sessions/manual_group",
        headers=headers(),
        json={"relic_ids": ["relic_001", "relic_002"]},
    )

    assert resp.status_code == 200
    body = resp.json()
    assert body["session_id"]
    assert isinstance(body["topic"], str)
    assert body["topic"]
    assert {item["id"] for item in body["members"]} == {"relic_001", "relic_002"}


def test_list_sessions_and_messages() -> None:
    client = build_client()

    create_resp = client.post(
        "/api/v1/sessions/identify",
        headers=headers(),
        json={"image_base64": "data:image/jpeg;base64,dGVzdA=="},
    )
    session_id = create_resp.json()["session_id"]

    sessions_resp = client.get("/api/v1/sessions", headers=headers())
    assert sessions_resp.status_code == 200
    sessions = sessions_resp.json()
    assert len(sessions) >= 1
    assert sessions[0]["session_id"] == session_id

    messages_resp = client.get(f"/api/v1/sessions/{session_id}/messages", headers=headers())
    assert messages_resp.status_code == 200
    messages = messages_resp.json()
    assert len(messages) >= 1
    assert any(item["message_type"] == "identify_raw" for item in messages)


def test_add_member_and_mention_options() -> None:
    client = build_client()

    create_resp = client.post(
        "/api/v1/sessions/identify",
        headers=headers(),
        json={"image_base64": "data:image/jpeg;base64,dGVzdA=="},
    )
    session_id = create_resp.json()["session_id"]

    add_member_resp = client.post(
        f"/api/v1/sessions/{session_id}/members",
        headers=headers(),
        json={"relic_id": "relic_002"},
    )
    assert add_member_resp.status_code == 200

    mention_resp = client.get(f"/api/v1/sessions/{session_id}/mention_options", headers=headers())
    assert mention_resp.status_code == 200
    payload = mention_resp.json()
    assert any(item["relic_id"] == "relic_002" for item in payload["relics"])
    assert any(item["tool_id"] == "t_image_gen" for item in payload["tools"])


def test_delete_session() -> None:
    client = build_client()

    create_resp = client.post(
        "/api/v1/sessions/identify",
        headers=headers(),
        json={"image_base64": "data:image/jpeg;base64,dGVzdA=="},
    )
    session_id = create_resp.json()["session_id"]

    delete_resp = client.delete(f"/api/v1/sessions/{session_id}", headers=headers())
    assert delete_resp.status_code == 204

    messages_resp = client.get(f"/api/v1/sessions/{session_id}/messages", headers=headers())
    assert messages_resp.status_code == 404
