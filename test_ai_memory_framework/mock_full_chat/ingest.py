from __future__ import annotations

import json
import threading
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime
from pathlib import Path
from typing import Any

import click
import requests
from rich.console import Console
from tqdm import tqdm

PRODUCT = "hibae"
DEFAULT_WINDOW_SIZE = 20
DEFAULT_MAX_WORKERS = 4
DEFAULT_MEMORY_API_TIMEOUT = 180

console = Console()

MOCK_DIR = Path(__file__).parent
STATE_FILE = MOCK_DIR / "ingest_state.json"
_state_lock = threading.Lock()


# ---------------------------------------------------------------------------
# State helpers (all state writes must hold _state_lock)
# ---------------------------------------------------------------------------


def _load_state() -> dict[str, Any]:
    if STATE_FILE.exists():
        return json.loads(STATE_FILE.read_text(encoding="utf-8"))
    return {"sessions": {}}


def _save_state(state: dict[str, Any]) -> None:
    STATE_FILE.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")


# ---------------------------------------------------------------------------
# JSONL parsing (hibae format)
# ---------------------------------------------------------------------------


def _normalize_message_hibae(raw: dict[str, Any], idx: int) -> dict[str, Any] | None:
    text = str(raw.get("text") or "").strip()
    if not text:
        return None
    role = "user" if raw.get("from_user") is True else "assistant"
    return {"idx": idx, "role": role, "content": text, "ts_ms": int(raw.get("ts_ms") or 0)}


def _load_sessions_hibae(
    session_file: Path, fh: Any, max_session_size: int | None
) -> list[dict[str, Any]]:
    sessions: list[dict[str, Any]] = []
    for row_index, line in enumerate(fh):
        if max_session_size is not None and len(sessions) >= max_session_size:
            break
        stripped = line.strip()
        if not stripped:
            continue
        payload = json.loads(stripped)
        info: dict[str, Any] = payload.get("info") if isinstance(payload.get("info"), dict) else {}
        bot_name = str(info.get("bot_name") or "bae").strip() or "bae"
        user_id = str(info.get("user_id") or "").strip()
        sessions.append(
            {
                "row_index": row_index,
                "fmt": "hibae",
                "user_id": user_id,
                "session_key_suffix": user_id,
                "assistant_id": bot_name,
                "bot_name": bot_name,
                "user_name": "user",
                "bot_prompt": "",
                "raw_messages": list(payload.get("conversation") or []),
            }
        )
    return sessions


# ---------------------------------------------------------------------------
# JSONL parsing (chaiting format)
# ---------------------------------------------------------------------------


def _extract_bot_prompt(system_prompt: str) -> str:
    """从 chaiting system_prompt 字段中提取 bot persona 部分。

    数据中存在三种格式：
      Format A (ChatML):  <|im_start|>system\\n[persona]<|im_end|>...
      Format B (Llama):   <|start_header_id|>system<|end_header_id|>\\n\\n[persona]<|eot_id|>...
      Format C (bare):    直接是 persona 文本，无 token 包裹
    """
    # Format A: ChatML
    tag_a = "<|im_start|>system\n"
    pos = system_prompt.find(tag_a)
    if pos != -1:
        cs = pos + len(tag_a)
        end = system_prompt.find("<|im_end|>", cs)
        return system_prompt[cs:end].strip() if end != -1 else system_prompt[cs:].strip()

    # Format B: Llama
    tag_b = "<|start_header_id|>system<|end_header_id|>"
    pos = system_prompt.find(tag_b)
    if pos != -1:
        cs = pos + len(tag_b)
        end_eot = system_prompt.find("<|eot_id|>", cs)
        end_next = system_prompt.find("<|start_header_id|>", cs)
        ends = [e for e in (end_eot, end_next) if e != -1]
        end = min(ends) if ends else -1
        return system_prompt[cs:end].strip() if end != -1 else system_prompt[cs:].strip()

    # Format C: bare persona text
    return system_prompt.strip()


def _extract_content_chaiting(raw: dict[str, Any]) -> str:
    """提取 chaiting 消息的文本内容。

    content_type=4 的消息内容是 JSON 字符串，需要解析取嵌套的 content/text 字段。
    "customBreak" 是特殊占位符，应跳过。
    """
    content = raw.get("content")
    stripped = str(content or "").strip() if isinstance(content, str) else str(content or "").strip()

    if not stripped or stripped == "customBreak":
        return ""

    # content_type=4：JSON 嵌套，提取真实文本
    if str(raw.get("content_type") or "") == "4":
        try:
            payload = json.loads(stripped)
            if isinstance(payload, dict):
                for key in ("content", "text"):
                    nested = payload.get(key)
                    if nested and str(nested).strip():
                        return str(nested).strip()
        except (json.JSONDecodeError, ValueError):
            pass

    return stripped


def _normalize_message_chaiting(raw: dict[str, Any], idx: int) -> dict[str, Any] | None:
    text = _extract_content_chaiting(raw)
    if not text:
        return None
    identify = str(raw.get("identify") or "").strip().lower()
    role = "user" if identify == "user" else "assistant"
    return {"idx": idx, "role": role, "content": text, "ts_ms": int(raw.get("send_time") or 0)}


def _load_sessions_chaiting(
    session_file: Path, fh: Any, max_session_size: int | None
) -> list[dict[str, Any]]:
    sessions: list[dict[str, Any]] = []
    for row_index, line in enumerate(fh):
        if max_session_size is not None and len(sessions) >= max_session_size:
            break
        stripped = line.strip()
        if not stripped:
            continue
        payload = json.loads(stripped)
        bot_name = str(payload.get("bot_name") or "bae").strip() or "bae"
        bot_prompt = _extract_bot_prompt(str(payload.get("system_prompt") or ""))
        user_id = str(payload.get("user_id") or "").strip()
        bot_id = str(payload.get("bot_id") or bot_name).strip()
        sessions.append(
            {
                "row_index": row_index,
                "fmt": "chaiting",
                "user_id": user_id,
                "session_key_suffix": f"{user_id}_{bot_id}",  # user 与多个 bot 对话时唯一区分
                "assistant_id": bot_id,
                "bot_name": bot_name,
                "user_name": str(payload.get("user_name") or "user").strip() or "user",
                "bot_prompt": bot_prompt,
                "raw_messages": list(payload.get("messages") or []),
            }
        )
    return sessions


# ---------------------------------------------------------------------------
# Format detection & unified session loader
# ---------------------------------------------------------------------------


def _detect_format(session_file: Path) -> str:
    """读取第一条非空记录，根据字段特征判断格式。"""
    with session_file.open(encoding="utf-8") as fh:
        for line in fh:
            stripped = line.strip()
            if not stripped:
                continue
            payload = json.loads(stripped)
            if "messages" in payload and "info" not in payload:
                return "chaiting"
            return "hibae"
    return "hibae"


def _load_sessions(
    session_file: Path, max_session_size: int | None, fmt: str = "auto"
) -> list[dict[str, Any]]:
    if fmt == "auto":
        fmt = _detect_format(session_file)
        console.print(f"[dim]Auto-detected format: {fmt}[/dim]")

    with session_file.open(encoding="utf-8") as fh:
        if fmt == "chaiting":
            return _load_sessions_chaiting(session_file, fh, max_session_size)
        return _load_sessions_hibae(session_file, fh, max_session_size)


def _build_chunks(
    raw_messages: list[dict[str, Any]],
    window_size: int,
    max_chunk_size: int | None,
    fmt: str = "hibae",
) -> list[list[dict[str, Any]]]:
    normalize_fn = _normalize_message_chaiting if fmt == "chaiting" else _normalize_message_hibae
    normalized: list[dict[str, Any]] = []
    for idx, raw in enumerate(raw_messages, start=1):
        msg = normalize_fn(raw, idx)
        if msg is not None:
            normalized.append(msg)

    chunks: list[list[dict[str, Any]]] = []
    for start in range(0, len(normalized), window_size):
        chunk = normalized[start : start + window_size]
        if chunk:
            chunks.append(chunk)

    return chunks[:max_chunk_size] if max_chunk_size is not None else chunks


# ---------------------------------------------------------------------------
# Message cache (避免 server 直接读大型原始 JSONL)
# ---------------------------------------------------------------------------


def _cache_file_path(session_file: Path) -> Path:
    """缓存文件路径约定：MOCK_DIR/{session_file.stem}.msg_cache.jsonl"""
    return MOCK_DIR / f"{session_file.stem}.msg_cache.jsonl"


def cmd_rebuild_msg_index(
    session_file: Path,
    group_id: str,
    fmt: str,
    max_session_size: int | None,
) -> None:
    """重建消息缓存文件，不调用 memory API。"""
    sessions = _load_sessions(session_file, max_session_size, fmt=fmt)
    cache_path = _cache_file_path(session_file)

    console.print(f"[cyan]重建消息缓存：{len(sessions)} 个 session → {cache_path}[/cyan]")

    written = 0
    with cache_path.open("w", encoding="utf-8") as out:
        for s in tqdm(sessions, desc="building msg cache", unit="session"):
            session_key = f"{group_id}_{s.get('session_key_suffix', s['user_id'])}"
            normalize_fn = (
                _normalize_message_chaiting if s.get("fmt") == "chaiting"
                else _normalize_message_hibae
            )
            messages: list[dict[str, Any]] = []
            for idx, raw in enumerate(s["raw_messages"], start=1):
                msg = normalize_fn(raw, idx)
                if msg:
                    messages.append({
                        "index": idx,
                        "role": msg["role"],
                        "content": msg["content"],
                        "ts_ms": msg.get("ts_ms"),
                    })
            out.write(json.dumps({"session_key": session_key, "messages": messages}, ensure_ascii=False) + "\n")
            written += 1

    console.print(f"[green]完成：{cache_path}（{written} 个 session）[/green]")


# ---------------------------------------------------------------------------
# API helpers
# ---------------------------------------------------------------------------


def _post_memory_write(
    *,
    memory_api_base: str,
    payload: dict[str, Any],
    timeout: int = DEFAULT_MEMORY_API_TIMEOUT,
) -> dict[str, Any]:
    response = requests.post(
        f"{memory_api_base.rstrip('/')}/memory/write",
        json=payload,
        timeout=timeout,
    )
    response.raise_for_status()
    data = response.json()
    if not isinstance(data, dict):
        raise RuntimeError(f"memory/write returned non-dict: {type(data)}")
    return data


# ---------------------------------------------------------------------------
# Per-session ingest (runs inside a thread; chunks are sequential within session)
# ---------------------------------------------------------------------------


def _ingest_session(
    session: dict[str, Any],
    *,
    memory_api_base: str,
    group_id: str,
    window_size: int,
    max_chunk_size: int | None,
    force: bool,
    state: dict[str, Any],
    pbar: tqdm,  # type: ignore[type-arg]
) -> dict[str, Any]:
    """Ingest one session sequentially.  Called concurrently across sessions.

    Chunks within a session must remain ordered (memory state evolves round-by-round).
    Returns a result dict with session_key, errors, and skipped flag.
    """
    user_id = session["user_id"]
    bot_name = session["bot_name"]
    assistant_id = session["assistant_id"]
    user_name = session.get("user_name", "user")
    bot_prompt = session.get("bot_prompt", "")
    fmt = session.get("fmt", "hibae")
    product = "flipped" if fmt == "chaiting" else PRODUCT
    session_key = f"{group_id}_{session.get('session_key_suffix', user_id)}"

    chunks = _build_chunks(session["raw_messages"], window_size, max_chunk_size, fmt=fmt)
    total_chunks = len(chunks)
    total_messages = sum(len(c) for c in chunks)

    with _state_lock:
        existing = state["sessions"].get(session_key, {})
        already_done = existing.get("ingested_rounds", 0)

        if not force and existing.get("status") == "completed" and already_done >= total_chunks:
            # Advance the progress bar for already-done chunks so total stays consistent
            pbar.update(total_chunks)
            return {"session_key": session_key, "skipped": True, "errors": []}

        state["sessions"][session_key] = {
            **existing,
            "session_file": str(session["_session_file"]),
            "row_index": session["row_index"],
            "user_id": user_id,
            "assistant_id": assistant_id,
            "group_id": group_id,
            "memory_api_base": memory_api_base,
            "total_messages": total_messages,
            "total_chunks": total_chunks,
            "ingested_rounds": already_done,
            "ingested_messages": existing.get("ingested_messages", 0),
            "status": "in_progress",
            "last_updated": datetime.now().isoformat(),
        }
        _save_state(state)
        # Advance bar for already-completed chunks from a previous run
        if already_done:
            pbar.update(already_done)

    errors: list[str] = []

    for chunk_idx, chunk in enumerate(chunks[already_done:], start=already_done):
        round_num = chunk_idx + 1
        payload: dict[str, Any] = {
            "log_id": f"{group_id}_{user_id}_r{round_num}",
            "user_id": user_id,
            "assistant_id": assistant_id,
            "group_id": group_id,
            "product": product,
            "user_name": user_name,
            "bot_name": bot_name,
            "bot_prompt": bot_prompt,
            "msgs": [
                {"role": m["role"], "text": m["content"], "ts_ms": m.get("ts_ms") or 0}
                for m in chunk
            ],
        }

        try:
            _post_memory_write(memory_api_base=memory_api_base, payload=payload)
            cumulative_msgs = sum(len(c) for c in chunks[:round_num])
            with _state_lock:
                state["sessions"][session_key]["ingested_rounds"] = round_num
                state["sessions"][session_key]["ingested_messages"] = cumulative_msgs
                state["sessions"][session_key]["last_updated"] = datetime.now().isoformat()
                _save_state(state)
        except Exception as exc:  # noqa: BLE001
            errors.append(f"chunk #{round_num}: {exc}")

        pbar.update(1)  # tqdm.update() is thread-safe

    with _state_lock:
        done_rounds = state["sessions"][session_key]["ingested_rounds"]
        if errors:
            state["sessions"][session_key]["status"] = "error"
            state["sessions"][session_key]["errors"] = errors[:20]
        elif done_rounds >= total_chunks:
            state["sessions"][session_key]["status"] = "completed"
        else:
            state["sessions"][session_key]["status"] = "partial"
        _save_state(state)

    return {"session_key": session_key, "skipped": False, "errors": errors}


# ---------------------------------------------------------------------------
# CLI entry point
# ---------------------------------------------------------------------------


@click.command()
@click.option(
    "--session-file",
    required=True,
    type=click.Path(exists=True, dir_okay=False, path_type=Path),
    help="Path to JSONL session file (hibae or chaiting format)",
)
@click.option("--memory-api-base", default="", help="light_memory API base URL, e.g. http://host:8047（--rebuild-msg-index 模式下可不传）")
@click.option("--group-id", required=True, help="Group ID for memory isolation")
@click.option(
    "--format", "fmt",
    type=click.Choice(["auto", "hibae", "chaiting"]),
    default="auto", show_default=True,
    help="Input file format (auto = detect from first record)",
)
@click.option("--max-session-size", type=int, default=None, help="Max sessions to process from the file")
@click.option("--max-chunk-size", type=int, default=None, help="每个 session 最多写入几个 chunk（每 chunk = window-size 条消息）。例如 --max-chunk-size 5 --window-size 20 = 只处理前 100 条消息")
@click.option("--window-size", type=int, default=DEFAULT_WINDOW_SIZE, show_default=True, help="每次 memory/write 调用包含的消息条数（chunk 大小），默认 20")
@click.option("--max-workers", type=int, default=DEFAULT_MAX_WORKERS, show_default=True, help="Concurrent session workers")
@click.option("--force", is_flag=True, default=False, help="Re-ingest even if session is marked completed")
@click.option("--rebuild-msg-index", is_flag=True, default=False,
              help="只重建消息缓存文件（不调用 memory API），用于 server 加速读取消息列表")
def main(
    session_file: Path,
    memory_api_base: str,
    group_id: str,
    fmt: str,
    max_session_size: int | None,
    max_chunk_size: int | None,
    window_size: int,
    max_workers: int,
    force: bool,
    rebuild_msg_index: bool,
) -> None:
    """Ingest session data into light_memory service. Supports hibae and chaiting formats.

    Sessions are processed concurrently (--max-workers).
    Chunks within each session are written sequentially to preserve ordering.
    Progress is tracked in ingest_state.json — safe to re-run.
    """
    if rebuild_msg_index:
        cmd_rebuild_msg_index(session_file, group_id, fmt, max_session_size)
        return

    if not memory_api_base:
        raise click.UsageError("--memory-api-base 为必填项（仅 --rebuild-msg-index 模式下可省略）")

    state = _load_state()
    sessions = _load_sessions(session_file, max_session_size, fmt=fmt)
    console.print(f"[cyan]Loaded {len(sessions)} session(s) from {session_file}[/cyan]")

    # Attach session_file path so worker threads can record it
    for s in sessions:
        s["_session_file"] = session_file

    # Pre-compute total chunks for the progress bar
    total_chunks_all = sum(
        len(_build_chunks(s["raw_messages"], window_size, max_chunk_size, fmt=s.get("fmt", "hibae")))
        for s in sessions
    )

    all_errors: list[str] = []
    skipped_count = 0

    with tqdm(total=total_chunks_all, desc="ingesting", unit="chunk") as pbar:
        with ThreadPoolExecutor(max_workers=max_workers) as executor:
            future_map = {
                executor.submit(
                    _ingest_session,
                    session,
                    memory_api_base=memory_api_base,
                    group_id=group_id,
                    window_size=window_size,
                    max_chunk_size=max_chunk_size,
                    force=force,
                    state=state,
                    pbar=pbar,
                ): session["user_id"]
                for session in sessions
            }
            for future in as_completed(future_map):
                result = future.result()
                if result["skipped"]:
                    skipped_count += 1
                    console.print(f"[yellow]  Skipped {result['session_key']} (already completed)[/yellow]")
                elif result["errors"]:
                    all_errors.extend(result["errors"])
                    console.print(f"[red]  {result['session_key']}: {len(result['errors'])} error(s)[/red]")
                else:
                    console.print(f"[green]  {result['session_key']}: done ✓[/green]")

    click.echo(f"state_file = {STATE_FILE.as_posix()}")
    click.echo(f"sessions_processed = {len(sessions)}")
    click.echo(f"sessions_skipped = {skipped_count}")
    click.echo(f"total_errors = {len(all_errors)}")
    if all_errors:
        click.echo("first_errors:")
        for err in all_errors[:5]:
            click.echo(f"  - {err}")


if __name__ == "__main__":
    main()
