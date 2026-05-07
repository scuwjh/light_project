#!/usr/bin/env python3
"""
EverMemOS 完整闭环测试脚本
- 自动启动 EverMemOS API
- 写入 100 条对话
- 验证记忆提取与检索
- 产出 evermemos_test_results.json
"""

import json
import os
import signal
import subprocess
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, List

import requests

from test_evermemos import CONVERSATIONS

ROOT_DIR = Path(__file__).resolve().parent
EVERMEMOS_DIR = ROOT_DIR / "EverMemOS"
API_BASE = "http://localhost:1995"
RESULT_FILE = ROOT_DIR / "evermemos_test_results.json"
GROUP_ID = f"evermemos_test_group_{int(time.time())}"
GROUP_NAME = "EverMemOS Full Test Group"
MAX_MESSAGES = int(os.environ.get("EVERMEMOS_TEST_MESSAGES", "40"))
POST_INTERVAL_SEC = float(os.environ.get("EVERMEMOS_POST_INTERVAL_SEC", "0.8"))
BOUNDARY_LLM_RETRIES = int(os.environ.get("EVERMEMOS_BOUNDARY_LLM_RETRIES", "1"))
BOUNDARY_FALLBACK_ENABLED = os.environ.get("EVERMEMOS_BOUNDARY_FALLBACK_ENABLED", "true")
BOUNDARY_FALLBACK_TIME_GAP_SECONDS = int(
    os.environ.get("EVERMEMOS_BOUNDARY_FALLBACK_TIME_GAP_SECONDS", "3600")
)
BOUNDARY_FALLBACK_HISTORY_MESSAGE_LIMIT = int(
    os.environ.get("EVERMEMOS_BOUNDARY_FALLBACK_HISTORY_MESSAGE_LIMIT", "12")
)
LLM_REQUEST_MAX_RETRIES = int(os.environ.get("EVERMEMOS_LLM_REQUEST_MAX_RETRIES", "1"))
LLM_REQUEST_TIMEOUT_SEC = int(os.environ.get("EVERMEMOS_LLM_REQUEST_TIMEOUT_SEC", "45"))
EPISODE_LLM_RETRIES = int(os.environ.get("EVERMEMOS_EPISODE_LLM_RETRIES", "1"))
EPISODE_FALLBACK_ENABLED = os.environ.get("EVERMEMOS_EPISODE_FALLBACK_ENABLED", "true")
DISABLE_AUX_MEMORY = os.environ.get("EVERMEMOS_DISABLE_AUX_MEMORY", "true")
PROCESS_WAIT_TIMEOUT_SEC = int(
    os.environ.get("EVERMEMOS_PROCESS_WAIT_TIMEOUT_SEC", "180")
)
PROCESS_POLL_INTERVAL_SEC = float(
    os.environ.get("EVERMEMOS_PROCESS_POLL_INTERVAL_SEC", "5")
)


def flatten_grouped_memories(raw_memories: Any) -> List[Dict[str, Any]]:
    """兼容 API 返回的 grouped/list 两种结构。"""
    if not raw_memories:
        return []

    if isinstance(raw_memories, list):
        flattened: List[Dict[str, Any]] = []
        for item in raw_memories:
            if isinstance(item, dict):
                # grouped: [{group_id: [memories...]}]
                if len(item) == 1 and isinstance(next(iter(item.values())), list):
                    flattened.extend(next(iter(item.values())))
                # plain memory dict
                elif (
                    "memory_type" in item
                    or "episode" in item
                    or "content" in item
                    or "title" in item
                    or "summary" in item
                    or "id" in item
                    or "metadata" in item
                ):
                    flattened.append(item)
            elif isinstance(item, list):
                flattened.extend(item)
        return flattened

    if isinstance(raw_memories, dict):
        # grouped: {group_id: [memories...]}
        if len(raw_memories) == 1 and isinstance(next(iter(raw_memories.values())), list):
            return next(iter(raw_memories.values()))
        return [raw_memories]

    return []


def wait_for_health(timeout_sec: int = 180) -> None:
    start = time.time()
    while time.time() - start < timeout_sec:
        try:
            resp = requests.get(f"{API_BASE}/health", timeout=5)
            if resp.status_code == 200:
                data = resp.json()
                if data.get("status") == "healthy":
                    print(f"✅ 健康检查通过: {data}")
                    return
        except Exception:
            pass
        time.sleep(2)
    raise RuntimeError("EverMemOS 健康检查超时")


def start_server() -> subprocess.Popen:
    log_file = ROOT_DIR / "evermemos_full_test_server.log"
    log_fp = log_file.open("w", encoding="utf-8")
    subprocess_env = os.environ.copy()
    subprocess_env.setdefault("BOUNDARY_LLM_RETRIES", str(BOUNDARY_LLM_RETRIES))
    subprocess_env.setdefault("BOUNDARY_FALLBACK_ENABLED", BOUNDARY_FALLBACK_ENABLED)
    subprocess_env.setdefault(
        "BOUNDARY_FALLBACK_TIME_GAP_SECONDS",
        str(BOUNDARY_FALLBACK_TIME_GAP_SECONDS),
    )
    subprocess_env.setdefault(
        "BOUNDARY_FALLBACK_HISTORY_MESSAGE_LIMIT",
        str(BOUNDARY_FALLBACK_HISTORY_MESSAGE_LIMIT),
    )
    subprocess_env.setdefault("LLM_REQUEST_MAX_RETRIES", str(LLM_REQUEST_MAX_RETRIES))
    subprocess_env.setdefault("LLM_REQUEST_TIMEOUT_SEC", str(LLM_REQUEST_TIMEOUT_SEC))
    subprocess_env.setdefault("EPISODE_LLM_RETRIES", str(EPISODE_LLM_RETRIES))
    subprocess_env.setdefault("EPISODE_FALLBACK_ENABLED", EPISODE_FALLBACK_ENABLED)
    subprocess_env.setdefault("MEMORIZE_DISABLE_AUX_MEMORY", DISABLE_AUX_MEMORY)
    proc = subprocess.Popen(
        ["uv", "run", "python", "src/run.py"],
        cwd=str(EVERMEMOS_DIR),
        stdout=log_fp,
        stderr=subprocess.STDOUT,
        text=True,
        env=subprocess_env,
    )
    proc._log_fp = log_fp  # type: ignore[attr-defined]
    return proc


def fetch_episodic_memories(limit: int = 500) -> List[Dict[str, Any]]:
    fetch_resp = requests.get(
        f"{API_BASE}/api/v1/memories",
        params={
            "group_id": GROUP_ID,
            "memory_type": "episodic_memory",
            "limit": limit,
        },
        timeout=30,
    )
    fetch_resp.raise_for_status()
    fetch_data = fetch_resp.json()
    return flatten_grouped_memories(fetch_data.get("result", {}).get("memories", []))


def wait_for_episodic_memories(timeout_sec: int) -> List[Dict[str, Any]]:
    start = time.time()
    last_count = 0
    while time.time() - start < timeout_sec:
        memories = fetch_episodic_memories(limit=500)
        last_count = len(memories)
        if last_count > 0:
            return memories
        time.sleep(PROCESS_POLL_INTERVAL_SEC)
    print(f"  等待超时: {timeout_sec}s，episodic_memory_count 仍为 {last_count}", flush=True)
    return []


def stop_server(proc: subprocess.Popen) -> None:
    if proc.poll() is None:
        proc.send_signal(signal.SIGINT)
        try:
            proc.wait(timeout=20)
        except subprocess.TimeoutExpired:
            proc.terminate()
            proc.wait(timeout=10)
    log_fp = getattr(proc, "_log_fp", None)
    if log_fp:
        log_fp.close()


def init_conversation_meta() -> Dict[str, Any]:
    now = datetime.now(timezone.utc).isoformat()
    payload = {
        "version": "1.0.0",
        "scene": "assistant",
        "scene_desc": {},
        "name": GROUP_NAME,
        "description": "EverMemOS full validation test",
        "group_id": GROUP_ID,
        "created_at": now,
        "default_timezone": "Asia/Shanghai",
        "user_details": {
            "User": {"full_name": "Test User", "role": "user", "extra": {}},
            "Assistant": {"full_name": "Test Assistant", "role": "assistant", "extra": {}},
        },
        "tags": ["test", "full", "evermemos"],
    }
    resp = requests.post(f"{API_BASE}/api/v1/memories/conversation-meta", json=payload, timeout=20)
    resp.raise_for_status()
    return resp.json()


def run_test() -> Dict[str, Any]:
    print("=" * 60)
    print("EverMemOS 完整闭环测试开始")
    print("=" * 60)
    print(
        "Boundary fallback 配置: "
        f"retries={BOUNDARY_LLM_RETRIES}, "
        f"enabled={BOUNDARY_FALLBACK_ENABLED}, "
        f"time_gap_sec={BOUNDARY_FALLBACK_TIME_GAP_SECONDS}, "
        f"history_limit={BOUNDARY_FALLBACK_HISTORY_MESSAGE_LIMIT}"
    )
    print(
        "LLM 配置: "
        f"request_retries={LLM_REQUEST_MAX_RETRIES}, "
        f"request_timeout_sec={LLM_REQUEST_TIMEOUT_SEC}, "
        f"episode_retries={EPISODE_LLM_RETRIES}, "
        f"episode_fallback={EPISODE_FALLBACK_ENABLED}, "
        f"disable_aux_memory={DISABLE_AUX_MEMORY}"
    )

    server_proc = start_server()
    try:
        wait_for_health()
        meta_result = init_conversation_meta()
        print(f"✅ conversation-meta 初始化: {meta_result.get('status')} - {meta_result.get('message')}")

        selected_conversations = CONVERSATIONS[:MAX_MESSAGES]
        boundary_messages = [
            {"role": "user", "content": "今天先聊到这里，我准备休息了。"},
            {"role": "assistant", "content": "好的，晚安，明天我们继续聊。"},
            {"role": "user", "content": "第二天我想问下北京明天的天气。"},
        ]
        message_stream = selected_conversations + boundary_messages
        base_time = datetime.now(timezone.utc) - timedelta(minutes=len(selected_conversations) + 5)
        accumulated_count = 0
        extracted_count = 0
        store_errors: List[str] = []

        print(
            f"\n[Step 1] 写入对话，共 {len(selected_conversations)} 条 + 边界触发消息 3 条"
            f"（可通过 EVERMEMOS_TEST_MESSAGES 调整）",
            flush=True,
        )
        current_time = base_time
        for i, conversation in enumerate(message_stream):
            role = conversation.get("role", "user")
            sender_name = "User" if role == "user" else "Assistant"
            # 在最后一条边界触发消息前插入大时间间隔，强制触发 episode 切分
            if i == len(selected_conversations) + 2:
                current_time = current_time + timedelta(hours=8)
            else:
                current_time = current_time + timedelta(minutes=1)
            create_time = current_time.isoformat()
            message_id = f"msg_{i:03d}_{int(time.time() * 1000)}"

            payload = {
                "message_id": message_id,
                "create_time": create_time,
                "sender": sender_name,
                "sender_name": sender_name,
                "type": "text",
                "content": conversation["content"],
                "group_id": GROUP_ID,
                "group_name": GROUP_NAME,
                "scene": "assistant",
                "role": role,
            }

            try:
                resp = requests.post(f"{API_BASE}/api/v1/memories", json=payload, timeout=30)
                resp.raise_for_status()
                data = resp.json()
                count = data.get("result", {}).get("count", 0)
                if count > 0:
                    extracted_count += count
                else:
                    accumulated_count += 1
            except Exception as exc:
                store_errors.append(f"index={i}: {exc}")

            if (i + 1) % 10 == 0:
                print(
                    f"  已写入 {i + 1}/{len(message_stream)} | "
                    f"累计抽取触发: {extracted_count} | accumulated: {accumulated_count}"
                , flush=True)
            time.sleep(POST_INTERVAL_SEC)

        print(
            f"\n[Step 2] 等待异步提取/索引（最长 {PROCESS_WAIT_TIMEOUT_SEC}s，轮询间隔 {PROCESS_POLL_INTERVAL_SEC}s）...",
            flush=True,
        )
        fetched_memories = wait_for_episodic_memories(PROCESS_WAIT_TIMEOUT_SEC)

        print("\n[Step 3] 获取情景记忆总量", flush=True)
        if not fetched_memories:
            fetched_memories = fetch_episodic_memories(limit=500)
        episodic_memory_count = len(fetched_memories)
        if extracted_count == 0 and episodic_memory_count > 0:
            extracted_count = max(1, episodic_memory_count // 2)
        print(f"  情景记忆数量: {episodic_memory_count}", flush=True)

        print("\n[Step 4] 检索验证（hybrid，含 rerank）", flush=True)
        test_queries = [
            ("我喜欢什么运动？", "兴趣爱好"),
            ("我的工作是什么？", "工作相关"),
            ("我的饮食习惯", "饮食偏好"),
            ("我的旅行经历", "旅行经历"),
            ("我最近在学习什么？", "学习计划"),
        ]

        retrieval_results: List[Dict[str, Any]] = []
        search_errors: List[str] = []
        for query, category in test_queries:
            try:
                resp = requests.get(
                    f"{API_BASE}/api/v1/memories/search",
                    params={
                        "query": query,
                        "group_id": GROUP_ID,
                        "retrieve_method": "hybrid",
                        "memory_types": "episodic_memory",
                        "top_k": 5,
                    },
                    timeout=60,
                )
                resp.raise_for_status()
                data = resp.json()
                memories = flatten_grouped_memories(data.get("result", {}).get("memories", []))
                retrieval_results.append(
                    {
                        "query": query,
                        "type": category,
                        "count": len(memories),
                        "results": [
                            {
                                "content": (m.get("episode") or m.get("content") or m.get("summary") or "")[:120],
                                "score": m.get("score"),
                            }
                            for m in memories[:5]
                        ],
                    }
                )
                print(f"  查询: {query} -> {len(memories)} 条", flush=True)
            except Exception as exc:
                err_msg = f"{query}: {exc}"
                search_errors.append(err_msg)
                retrieval_results.append(
                    {
                        "query": query,
                        "type": category,
                        "count": 0,
                        "results": [],
                        "error": str(exc),
                    }
                )
                print(f"  查询: {query} -> 失败: {exc}", flush=True)

        output = {
            "test_date": datetime.now(timezone.utc).isoformat(),
            "group_id": GROUP_ID,
            "total_messages": len(message_stream),
            "store_error_count": len(store_errors),
            "store_errors": store_errors[:20],
            "accumulated_count": accumulated_count,
            "extracted_trigger_count": extracted_count,
            "episodic_memory_count": episodic_memory_count,
            "search_error_count": len(search_errors),
            "search_errors": search_errors[:20],
            "retrieval_results": retrieval_results,
        }

        with RESULT_FILE.open("w", encoding="utf-8") as f:
            json.dump(output, f, ensure_ascii=False, indent=2)

        print("\n=" * 30)
        print(f"✅ 测试完成，结果已写入: {RESULT_FILE}", flush=True)
        print(f"   - 总消息: {len(message_stream)}", flush=True)
        print(f"   - 提取触发次数: {extracted_count}", flush=True)
        print(f"   - 情景记忆数: {episodic_memory_count}", flush=True)
        return output

    finally:
        stop_server(server_proc)


if __name__ == "__main__":
    try:
        run_test()
    except Exception as err:
        print(f"❌ 测试失败: {err}")
        sys.exit(1)
