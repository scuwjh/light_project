#!/usr/bin/env python3
from __future__ import annotations

import argparse
import base64
import hashlib
import json
import os
import random
import time
from pathlib import Path
from uuid import uuid4

from fastapi.testclient import TestClient

from relic_backend.agents.relic_agent import RelicAgent
from relic_backend.main import create_app


def load_env_file(env_path: Path) -> None:
    if not env_path.exists():
        return
    for raw_line in env_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip()
        if key and key not in os.environ:
            os.environ[key] = value


def maybe_reset_sqlite_db(database_url: str, reset_db: bool) -> None:
    if not reset_db:
        return
    prefix = "sqlite+pysqlite:///"
    if not database_url.startswith(prefix):
        return
    db_path_text = database_url[len(prefix) :]
    if not db_path_text or db_path_text == ":memory:":
        return
    db_path = Path(db_path_text)
    if not db_path.is_absolute():
        db_path = Path.cwd() / db_path
    if db_path.exists():
        db_path.unlink()


def detect_media_type(path: Path) -> str:
    ext = path.suffix.lower()
    if ext in {".jpg", ".jpeg"}:
        return "image/jpeg"
    if ext == ".webp":
        return "image/webp"
    return "image/png"


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as file:
        while True:
            chunk = file.read(8192)
            if not chunk:
                break
            digest.update(chunk)
    return digest.hexdigest()


def load_identify_cache(path: Path) -> dict[str, dict[str, object]]:
    if not path.exists():
        return {}
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return {}
    if not isinstance(payload, dict):
        return {}
    return {str(k): v for k, v in payload.items() if isinstance(v, dict)}


def save_identify_cache(path: Path, cache: dict[str, dict[str, object]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(cache, ensure_ascii=False, indent=2), encoding="utf-8")


def image_to_data_uri(path: Path) -> str:
    media_type = detect_media_type(path)
    encoded = base64.b64encode(path.read_bytes()).decode("utf-8")
    return f"data:{media_type};base64,{encoded}"


def pick_images(sync_dir: Path) -> list[Path]:
    candidates = sorted(
        [
            p
            for p in sync_dir.iterdir()
            if p.is_file() and p.suffix.lower() in {".png", ".jpg", ".jpeg", ".webp"}
        ]
    )
    priority = [p for p in candidates if "湖北省博元青花四爱梅瓶" in p.name]
    if len(priority) >= 2:
        return priority[:2]
    if len(candidates) < 2:
        raise RuntimeError(f"{sync_dir} 下图片不足 2 张，无法进行 smoke 测试")
    return candidates[:2]


def identify_image(
    client: TestClient,
    *,
    device_id: str,
    image_path: Path,
    identify_cache: dict[str, dict[str, object]] | None = None,
    refresh_cache: bool = False,
) -> dict[str, object]:
    cache_key = f"{image_path.resolve()}::{sha256_file(image_path)}"
    if identify_cache is not None and not refresh_cache and cache_key in identify_cache:
        cached = identify_cache[cache_key]
        print(f"[CACHE] 复用识别结果: {image_path.name}")
        return cached

    response = client.post(
        "/api/v1/sessions/identify",
        headers={"Device-ID": device_id},
        json={"image_base64": image_to_data_uri(image_path)},
    )
    if response.status_code != 200:
        raise RuntimeError(
            f"识别失败: image={image_path}, status={response.status_code}, body={response.text}"
        )
    payload = response.json()
    if identify_cache is not None:
        identify_cache[cache_key] = payload
    return payload


def create_group_session(
    client: TestClient,
    *,
    device_id: str,
    relic_ids: list[str],
    topic: str,
) -> str:
    response = client.post(
        "/api/v1/sessions/group",
        headers={"Device-ID": device_id},
        json={"relic_ids": relic_ids, "topic": topic},
    )
    if response.status_code != 200:
        raise RuntimeError(f"创建群聊失败: status={response.status_code}, body={response.text}")
    return response.json()["session_id"]


def ensure_two_relic_ids(
    *,
    app,
    identified_relic_ids: list[str],
) -> list[str]:
    uniq: list[str] = []
    for item in identified_relic_ids:
        if item not in uniq:
            uniq.append(item)

    if len(uniq) >= 2:
        return uniq[:2]

    # 如果两张图识别成同一文物，则补数据库里已有文物，保证群聊至少2个Agent。
    profiles = app.state.chat_service._relic_registry.list_profiles()
    for profile in profiles:
        if profile.relic_id not in uniq:
            uniq.append(profile.relic_id)
        if len(uniq) >= 2:
            return uniq[:2]

    raise RuntimeError("数据库中可用文物不足 2 个，无法创建群聊")


def pick_two_catalog_relic_ids(app) -> list[str]:
    profiles = app.state.chat_service._relic_registry.list_profiles()
    uniq: list[str] = []
    for profile in profiles:
        if profile.relic_id not in uniq:
            uniq.append(profile.relic_id)
        if len(uniq) >= 2:
            return uniq[:2]
    raise RuntimeError("数据库中可用文物不足 2 个，无法执行 WS smoke 测试")


def run_silent_auto_mock(
    *,
    app,
    session_id: str,
    max_rounds: int,
    cooldown_seconds: float,
) -> list[dict[str, str]]:
    chat_service = app.state.chat_service
    session_repo = chat_service._session_repo

    chat_service._continuous_turns[session_id] = 0
    chat_service._forced_speakers.pop(session_id, None)

    last_content = "会话刚建立，请你先开场并引出一个有争议的话题。"
    logs: list[dict[str, str]] = []

    for _ in range(max_rounds):
        session_messages = session_repo.list_messages(session_id)
        members = session_repo.list_members(session_id)
        candidate_agents = [member.relic_id for member in members]
        if not candidate_agents:
            break

        decision = chat_service._dispatcher.decide(
            event={"type": "chat", "data": {"content": last_content, "mentions": None}},
            context={
                "last_user_content": last_content,
                "candidate_agents": candidate_agents,
                "candidate_agents_metadata": chat_service._build_candidate_metadata(candidate_agents),
                "recent_messages": chat_service._build_recent_messages(session_messages),
                "continuous_agent_turns": chat_service._continuous_turns.get(session_id, 0),
                "forced_speaker_id": chat_service._forced_speakers.get(session_id),
            },
        )

        if decision.mode != "agent":
            break

        target_id = decision.target_id or candidate_agents[0]
        profile = chat_service._relic_registry.get_profile(target_id)
        all_profiles = [chat_service._relic_registry.get_profile(item) for item in candidate_agents]
        detect_result = chat_service._extract_detect_result(session_messages)

        agent = RelicAgent(
            profile=profile,
            llm_client=chat_service._llm_client,
            gpt_type=chat_service._single_chat_gpt_type,
        )
        response = agent.respond(
            user_content=last_content,
            session_messages=session_messages,
            detect_result=detect_result,
            all_profiles=all_profiles,
            target_relic_id=target_id,
            directed=False,
        )

        session_repo.append_message(
            session_id=session_id,
            sender_id=target_id,
            sender_name=profile.name,
            content=response,
            message_id=f"msg_auto_{uuid4().hex[:10]}",
        )
        logs.append({"speaker": target_id, "reason": decision.reason, "content": response})

        forced_next = chat_service._extract_forced_next_speaker(response=response, members=members)
        if forced_next is not None:
            chat_service._forced_speakers[session_id] = forced_next

        chat_service._continuous_turns[session_id] = chat_service._continuous_turns.get(session_id, 0) + 1
        last_content = response
        if cooldown_seconds > 0:
            time.sleep(cooldown_seconds)

    return logs


def run_ws_noise_rounds(
    client: TestClient,
    *,
    device_id: str,
    session_id: str,
    target_agent_messages: int,
    max_turns: int,
    wait_per_turn_seconds: float,
) -> list[dict[str, str]]:
    noise_inputs = [
        "啊啊啊",
        "嗯",
        "随便说说",
        "哈哈哈",
        "???",
        "继续",
        "123",
        "你们聊",
    ]

    logs: list[dict[str, str]] = []
    seen_agent_message_ids: set[str] = set()
    poll_rounds = max(1, int(wait_per_turn_seconds / 0.5))
    with client.websocket_connect(f"/ws/chat/{session_id}?device_id={device_id}") as ws:
        turns = 0
        while turns < max_turns:
            turns += 1
            prompt = random.choice(noise_inputs)
            ws.send_json({"type": "chat", "data": {"content": prompt}})

            messages: list[dict[str, object]] = []
            for _ in range(poll_rounds):
                messages_resp = client.get(
                    f"/api/v1/sessions/{session_id}/messages",
                    headers={"Device-ID": device_id},
                )
                if messages_resp.status_code != 200:
                    raise RuntimeError(
                        f"读取消息失败: status={messages_resp.status_code}, body={messages_resp.text}"
                    )
                payload = messages_resp.json()
                if not isinstance(payload, list):
                    raise RuntimeError(f"消息接口响应格式异常: {payload}")
                messages = payload

                new_agent_messages = [
                    item
                    for item in messages
                    if item.get("message_type") == "chat"
                    and item.get("sender_id") not in {"user"}
                    and str(item.get("message_id", "")) not in seen_agent_message_ids
                ]
                if new_agent_messages:
                    latest = new_agent_messages[-1]
                    seen_agent_message_ids.add(str(latest.get("message_id", "")))
                    logs.append(
                        {
                            "speaker": str(latest.get("sender_id", "")),
                            "content": str(latest.get("content", "")),
                            "user": prompt,
                        }
                    )
                    break
                time.sleep(0.5)

            for item in messages:
                if item.get("message_type") == "chat" and item.get("sender_id") not in {"user"}:
                    seen_agent_message_ids.add(str(item.get("message_id", "")))

            agent_chat_count = sum(
                1
                for item in messages
                if item.get("message_type") == "chat" and item.get("sender_id") not in {"user"}
            )
            if agent_chat_count > target_agent_messages:
                break

    return logs


def main() -> None:
    parser = argparse.ArgumentParser(description="Real 模式群聊 smoke 测试脚本")
    parser.add_argument(
        "--sync-dir",
        default="/data/shi/sync",
        help="图片目录，默认 /data/shi/sync",
    )
    parser.add_argument(
        "--database-url",
        default="sqlite+pysqlite:///./relic_smoke_test.db",
        help="用于 smoke 测试的数据库连接串",
    )
    parser.add_argument(
        "--no-reset-db",
        action="store_true",
        help="不重建数据库（默认每次重建，避免历史 schema 污染）",
    )
    parser.add_argument(
        "--device-id",
        default="device-smoke-real",
        help="测试设备ID",
    )
    parser.add_argument(
        "--target-agent-messages",
        type=int,
        default=5,
        help="WS 场景下，Agent聊天消息数量超过该值即停止",
    )
    parser.add_argument(
        "--max-ws-turns",
        type=int,
        default=12,
        help="WS 随机输入最大轮数",
    )
    parser.add_argument(
        "--max-auto-rounds",
        type=int,
        default=int(os.getenv("AUTO_TURN_MAX_STEPS", "3")),
        help="静默场景调度轮数上限",
    )
    parser.add_argument(
        "--cooldown-ms",
        type=int,
        default=int(os.getenv("AUTO_TURN_COOLDOWN_MS", "1000")),
        help="静默场景每轮间隔（毫秒）",
    )
    parser.add_argument(
        "--ws-only",
        action="store_true",
        help="仅执行 WS 连续聊天测试，跳过识别和静默场景",
    )
    parser.add_argument(
        "--identify-cache-file",
        default=".cache/identify_results.json",
        help="识别缓存文件路径",
    )
    parser.add_argument(
        "--refresh-identify-cache",
        action="store_true",
        help="忽略识别缓存并重新调用识别接口",
    )
    parser.add_argument(
        "--wait-per-turn-seconds",
        type=float,
        default=12.0,
        help="WS 每轮等待 agent 新消息的最大秒数",
    )
    args = parser.parse_args()

    load_env_file(Path(".env"))

    database_url = args.database_url
    maybe_reset_sqlite_db(database_url=database_url, reset_db=not args.no_reset_db)
    app = create_app(database_url=database_url)
    client = TestClient(app)

    if args.ws_only:
        group_relic_ids = pick_two_catalog_relic_ids(app=app)
        print(f"[INFO] WS-only 模式，群聊成员 relic_ids={group_relic_ids}")
        ws_session_id = create_group_session(
            client,
            device_id=args.device_id,
            relic_ids=group_relic_ids,
            topic="WS随机输入 smoke",
        )
        ws_logs = run_ws_noise_rounds(
            client,
            device_id=args.device_id,
            session_id=ws_session_id,
            target_agent_messages=max(args.target_agent_messages, 1),
            max_turns=max(args.max_ws_turns, 1),
            wait_per_turn_seconds=max(args.wait_per_turn_seconds, 0.5),
        )
        print(f"[INFO] 场景B session_id={ws_session_id}, rounds={len(ws_logs)}")
        for idx, item in enumerate(ws_logs, start=1):
            print(
                f"  B{idx}. user={item['user']} speaker={item['speaker']} content={item['content'][:80]}"
            )
        print("\n[DONE] WS-only smoke 测试执行完成")
        return

    sync_dir = Path(args.sync_dir)
    images = pick_images(sync_dir)
    print("[INFO] 使用图片:")
    for image in images:
        print(f"  - {image}")

    identify_cache_file = Path(args.identify_cache_file)
    identify_cache = load_identify_cache(identify_cache_file)

    identified_ids: list[str] = []
    print("\n[STEP1] 识别两张图片并写入数据库")
    for image_path in images:
        payload = identify_image(
            client,
            device_id=args.device_id,
            image_path=image_path,
            identify_cache=identify_cache,
            refresh_cache=args.refresh_identify_cache,
        )
        relic_info = payload.get("relic_info", {})
        relic_id = str(relic_info.get("id", ""))
        identified_ids.append(relic_id)
        print(
            json.dumps(
                {
                    "image": image_path.name,
                    "session_id": payload.get("session_id"),
                    "relic_id": relic_id,
                    "identify_title": payload.get("identify_title"),
                    "identify_subtitle": payload.get("identify_subtitle"),
                },
                ensure_ascii=False,
            )
        )
    save_identify_cache(identify_cache_file, identify_cache)
    print(f"[INFO] 识别缓存已写入: {identify_cache_file}")

    group_relic_ids = ensure_two_relic_ids(app=app, identified_relic_ids=identified_ids)
    print(f"\n[INFO] 群聊成员 relic_ids={group_relic_ids}")

    print("\n[STEP2] 场景A：用户不说话，调度器 mock 自动接话")
    silent_session_id = create_group_session(
        client,
        device_id=args.device_id,
        relic_ids=group_relic_ids,
        topic="静默自动接话 smoke",
    )
    silent_logs = run_silent_auto_mock(
        app=app,
        session_id=silent_session_id,
        max_rounds=max(args.max_auto_rounds, 1),
        cooldown_seconds=max(args.cooldown_ms, 0) / 1000.0,
    )
    print(f"[INFO] 场景A session_id={silent_session_id}, rounds={len(silent_logs)}")
    for idx, item in enumerate(silent_logs, start=1):
        print(f"  A{idx}. speaker={item['speaker']} reason={item['reason']} content={item['content'][:80]}")

    print("\n[STEP3] 场景B：用户随机无意义输入，WS 多轮直到消息>阈值")
    ws_session_id = create_group_session(
        client,
        device_id=args.device_id,
        relic_ids=group_relic_ids,
        topic="WS随机输入 smoke",
    )
    ws_logs = run_ws_noise_rounds(
        client,
        device_id=args.device_id,
        session_id=ws_session_id,
        target_agent_messages=max(args.target_agent_messages, 1),
        max_turns=max(args.max_ws_turns, 1),
        wait_per_turn_seconds=max(args.wait_per_turn_seconds, 0.5),
    )
    print(f"[INFO] 场景B session_id={ws_session_id}, rounds={len(ws_logs)}")
    for idx, item in enumerate(ws_logs, start=1):
        print(
            f"  B{idx}. user={item['user']} speaker={item['speaker']} content={item['content'][:80]}"
        )

    print("\n[DONE] smoke 测试执行完成")


if __name__ == "__main__":
    main()
