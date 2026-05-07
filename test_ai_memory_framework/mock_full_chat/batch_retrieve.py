"""
批量检索脚本：对所有 session × 所有 user 消息 cursor 跑检索，结果存到 batch_retrieve_results.jsonl。

用法：
    python batch_retrieve.py [--modes single prefixed window_generic] [--workers 4] [--no-resume]

说明：
    - 读取 ingest_state.json 获取所有 session
    - 每个 session 最多取 total_messages 条标准化消息
    - 对每条 user 消息位置（msg_cursor），调 memory retrieve API
    - 结果增量写入 batch_retrieve_results.jsonl（每条一行 JSON）
    - 默认开启 resume（跳过已处理的条目），--no-resume 强制重跑所有
"""

from __future__ import annotations

import argparse
import json
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

import sys

import requests
from tqdm import tqdm

# ── 路径 ──────────────────────────────────────────────────────────────────────
MOCK_DIR = Path(__file__).parent
REPO_DIR = MOCK_DIR.parent
STATE_FILE = MOCK_DIR / "ingest_state.json"
OUTPUT_FILE = MOCK_DIR / "batch_retrieve_results.jsonl"

if str(MOCK_DIR) not in sys.path:
    sys.path.insert(0, str(MOCK_DIR))
from ingest import _normalize_message_hibae, _normalize_message_chaiting  # noqa: E402

MEMORY_API_TIMEOUT = 60
WINDOW_SIZE = 10  # window_generic 模式使用

_write_lock = threading.Lock()


# ── 数据加载 ──────────────────────────────────────────────────────────────────

def load_state() -> dict:
    return json.loads(STATE_FILE.read_text(encoding="utf-8"))


def load_normalized_messages(session_file: str, row_index: int, limit: int) -> list[dict]:
    """加载并标准化指定 session 的消息（与 server.py 逻辑完全一致）。"""
    path = REPO_DIR / session_file
    payload = None
    with open(path, encoding="utf-8") as fh:
        for i, line in enumerate(fh):
            if i == row_index:
                stripped = line.strip()
                if stripped:
                    payload = json.loads(stripped)
                break

    if payload is None:
        raise RuntimeError(f"row {row_index} not found in {path}")

    is_chaiting = "messages" in payload and "conversation" not in payload
    normalize_fn = _normalize_message_chaiting if is_chaiting else _normalize_message_hibae
    raw_messages: list[dict] = list(payload.get("messages" if is_chaiting else "conversation") or [])
    messages: list[dict] = []
    for idx, raw in enumerate(raw_messages, start=1):
        msg = normalize_fn(raw, idx)
        if msg is None:
            continue
        messages.append({"index": idx, "role": msg["role"], "content": msg["content"]})
        if len(messages) >= limit:
            break

    return messages


# ── 检索 ──────────────────────────────────────────────────────────────────────

def build_query(mode: str, cursor_msg: dict, window_msgs: list[dict]) -> str:
    if mode == "single":
        return cursor_msg["content"]
    if mode == "prefixed":
        return f"User: {cursor_msg['content']}"
    if mode in ("window_generic", "window_named"):
        lines = []
        for m in window_msgs:
            label = "User" if m["role"] == "user" else "Assistant"
            lines.append(f"{label}: {m['content']}")
        lines.append(f"User: {cursor_msg['content']}")
        return "\n".join(lines) if lines else cursor_msg["content"]
    return cursor_msg["content"]


def retrieve_once(
    *,
    memory_api_base: str,
    user_id: str,
    assistant_id: str,
    group_id: str,
    query: str,
    msg_cursor: int,
) -> dict:
    payload = {
        "user_id": user_id,
        "assistant_id": assistant_id,
        "product": "hibae",
        "group_id": group_id,
        "retrieve_range": "session",
        "retrieve_type": "fact",
        "query": query,
        "top_k": 10,
        "max_extract_msg_cursor": msg_cursor,
    }
    resp = requests.post(
        f"{memory_api_base.rstrip('/')}/memory/retrieve",
        json=payload,
        timeout=MEMORY_API_TIMEOUT,
    )
    resp.raise_for_status()
    return resp.json()


# ── 写结果 ────────────────────────────────────────────────────────────────────

def append_result(record: dict) -> None:
    with _write_lock:
        with OUTPUT_FILE.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(record, ensure_ascii=False) + "\n")


# ── 单任务 ────────────────────────────────────────────────────────────────────

def process_one(
    *,
    session_key: str,
    info: dict,
    messages: list[dict],
    cursor_idx: int,   # 1-indexed，在 messages 列表中的位置
    mode: str,
) -> dict:
    """对单个 (session, cursor, mode) 执行检索，返回结果 dict。"""
    # cursor_idx 是 1-based 原始 index 字段，过滤后列表的位置可能不同，需要按 index 查找
    cursor_pos = next((i for i, m in enumerate(messages) if m["index"] == cursor_idx), None)
    if cursor_pos is None:
        return {
            "session_key": f"{info['group_id']}_{info['user_id']}",
            "user_id": info["user_id"],
            "msg_cursor": cursor_idx,
            "query_mode": mode,
            "msg_content": "",
            "query": "",
            "context_window": [],
            "memory_count": 0,
            "memories": [],
            "summary": None,
            "duration_ms": 0,
            "error": f"cursor_idx {cursor_idx} not found in filtered messages",
        }
    cursor_msg = messages[cursor_pos]

    preceding = messages[:cursor_pos]
    window_msgs = preceding[-WINDOW_SIZE:] if WINDOW_SIZE > 0 else []

    query = build_query(mode, cursor_msg, window_msgs)

    t0 = time.perf_counter()
    error: str | None = None
    memories: list[dict] = []
    summary: str | None = None

    try:
        resp = retrieve_once(
            memory_api_base=info["memory_api_base"],
            user_id=info["user_id"],
            assistant_id=info["assistant_id"],
            group_id=info["group_id"],
            query=query,
            msg_cursor=cursor_idx,
        )
        memories = [
            {
                "content": m.get("content", ""),
                "score": m.get("score", 0.0),
                "memory_layer": m.get("memory_layer", ""),
            }
            for m in (resp.get("memories") or [])
        ]
        summary = resp.get("summary") or None
    except Exception as exc:  # noqa: BLE001
        error = str(exc)

    duration_ms = round((time.perf_counter() - t0) * 1000, 1)

    # 上下文窗口：cursor 前 20 条（不含 cursor 本身，cursor 已存在 msg_content 中）
    ctx_start = max(0, cursor_pos - 20)
    context_window = [
        {"role": m["role"], "content": m["content"]}
        for m in messages[ctx_start : cursor_pos]
    ]

    return {
        "session_key": session_key,
        "user_id": info["user_id"],
        "msg_cursor": cursor_idx,
        "query_mode": mode,
        "msg_content": cursor_msg["content"],
        "query": query,
        "context_window": context_window,
        "memory_count": len(memories),
        "memories": memories,
        "summary": summary,
        "duration_ms": duration_ms,
        "error": error,
    }


# ── 主流程 ────────────────────────────────────────────────────────────────────

def load_done_keys() -> set[tuple[str, int, str]]:
    """读取已完成的 (session_key, msg_cursor, query_mode) 集合（用于 resume）。"""
    done: set[tuple[str, int, str]] = set()
    if not OUTPUT_FILE.exists():
        return done
    with OUTPUT_FILE.open(encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if not line:
                continue
            try:
                r = json.loads(line)
                done.add((r["session_key"], r["msg_cursor"], r["query_mode"]))
            except Exception:  # noqa: BLE001
                pass
    return done


def run(
    modes: list[str] | None = None,
    workers: int = 4,
    resume: bool = True,
    limit: int = 0,
    max_size: int = 0,
) -> None:
    """批量检索入口，供 pipeline.py 直接调用。"""
    if modes is None:
        modes = ["single"]

    state = load_state()
    all_sessions = state.get("sessions", {})
    sessions = dict(list(all_sessions.items())[:max_size] if max_size > 0 else all_sessions.items())

    done_keys: set[tuple[str, int, str]] = set()
    if resume:
        done_keys = load_done_keys()
        print(f"[resume] 已完成 {len(done_keys)} 条，跳过")

    # 构建所有任务
    tasks: list[dict] = []
    session_messages: dict[str, list[dict]] = {}

    for session_key, info in sessions.items():
        total = info.get("total_messages", 200)
        print(f"  加载 {session_key} (total_messages={total}) ...", end=" ", flush=True)
        try:
            msgs = load_normalized_messages(info["session_file"], info["row_index"], total)
        except Exception as exc:
            print(f"ERROR: {exc}")
            continue
        session_messages[session_key] = msgs
        print(f"共 {len(msgs)} 条标准化消息")

        user_cursors = [m["index"] for m in msgs if m["role"] == "user"]
        if limit > 0:
            user_cursors = user_cursors[:limit]

        for cursor in user_cursors:
            for mode in modes:
                if (session_key, cursor, mode) in done_keys:
                    continue
                tasks.append(
                    {
                        "session_key": session_key,
                        "info": info,
                        "messages": msgs,
                        "cursor_idx": cursor,
                        "mode": mode,
                    }
                )

    total_tasks = len(tasks)
    print(f"\n共 {total_tasks} 个检索任务，使用 {workers} 个线程，模式={modes}")
    print(f"结果写入：{OUTPUT_FILE}\n")

    if total_tasks == 0:
        print("没有待处理任务。")
        return

    error_count = 0

    def _run(task: dict) -> dict:
        return process_one(
            session_key=task["session_key"],
            info=task["info"],
            messages=task["messages"],
            cursor_idx=task["cursor_idx"],
            mode=task["mode"],
        )

    with ThreadPoolExecutor(max_workers=workers) as executor:
        futures = {executor.submit(_run, t): t for t in tasks}
        with tqdm(total=total_tasks, desc="batch retrieve", unit="条") as pbar:
            for future in as_completed(futures):
                result = future.result()
                append_result(result)
                if result.get("error"):
                    error_count += 1
                pbar.update(1)
                pbar.set_postfix(errors=error_count)

    print(f"\n✅ 完成！共 {total_tasks} 条，错误 {error_count} 条")
    print(f"结果文件：{OUTPUT_FILE}")


def main() -> None:
    parser = argparse.ArgumentParser(description="批量检索所有 session 的所有 user 消息")
    parser.add_argument("--modes", nargs="+", default=["single"],
                        choices=["single", "prefixed", "window_generic"],
                        help="检索模式（可多选），默认 single")
    parser.add_argument("--workers", type=int, default=4, help="并发线程数，默认 4")
    parser.add_argument("--no-resume", action="store_false", dest="resume", default=True,
                        help="强制重跑已完成的检索点（默认自动跳过）")
    parser.add_argument("--limit", type=int, default=0,
                        help="每个 session 最多处理前 N 个 user 消息（0=不限）")
    parser.add_argument("--max-size", type=int, default=0, dest="max_size",
                        help="最多处理前 N 个 session（0=不限）")
    args = parser.parse_args()
    run(modes=args.modes, workers=args.workers, resume=args.resume,
        limit=args.limit, max_size=args.max_size)


if __name__ == "__main__":
    main()
