from __future__ import annotations

import json
import logging
import os
import re
import sys
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import requests
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s", datefmt="%H:%M:%S")
logger = logging.getLogger("memory_demo")

MOCK_DIR = Path(__file__).parent

# Allow importing from same directory (memory_follow.py)
if str(MOCK_DIR) not in sys.path:
    sys.path.insert(0, str(MOCK_DIR))
from memory_follow import build_export_text  # noqa: E402
from ingest import _extract_content_chaiting, _normalize_message_chaiting, _cache_file_path  # noqa: E402
STATE_FILE = MOCK_DIR / "ingest_state.json"
PROMPT_CONFIG_FILE = MOCK_DIR / "prompt_config.json"
LLM_LOG_FILE = MOCK_DIR / "logs" / "llm_debug.jsonl"

# 消息缓存：session_key -> list of normalized messages（首次访问时按需加载）
_msg_cache: dict[str, list[dict[str, Any]]] = {}
_msg_cache_loaded_files: set[str] = set()


def _ensure_msg_cache(session_file_str: str) -> None:
    """按需加载对应 session_file 的消息缓存文件（加载一次后常驻内存）。"""
    if session_file_str in _msg_cache_loaded_files:
        return
    cache_path = _cache_file_path(Path(session_file_str))
    if not cache_path.exists():
        return  # 不标记，下次请求时如果文件已生成还能重新检测
    _msg_cache_loaded_files.add(session_file_str)
    with cache_path.open(encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if not line:
                continue
            try:
                record = json.loads(line)
                _msg_cache[record["session_key"]] = record["messages"]
            except Exception:  # noqa: BLE001
                pass
    logger.info("MSG_CACHE | loaded %s (%d sessions)", cache_path.name, sum(1 for k in _msg_cache))


def _load_prompt_config() -> dict[str, dict[str, str]]:
    """Load prompt_config.json and index by user_id. Only includes status=ok entries."""
    if not PROMPT_CONFIG_FILE.exists():
        return {}
    rows = json.loads(PROMPT_CONFIG_FILE.read_text(encoding="utf-8"))
    return {
        r["user_id"]: r
        for r in rows
        if isinstance(r, dict) and r.get("status") == "ok"
    }
STATIC_DIR = MOCK_DIR / "static"

MEMORY_API_TIMEOUT = 60
LLM_API_TIMEOUT = 120

app = FastAPI(title="Full-Chain Memory Demo")


# ---------------------------------------------------------------------------
# State and config helpers
# ---------------------------------------------------------------------------


def _load_state() -> dict[str, Any]:
    if not STATE_FILE.exists():
        return {"sessions": {}}
    return json.loads(STATE_FILE.read_text(encoding="utf-8"))


def _load_session_info(session_key: str) -> dict[str, Any]:
    state = _load_state()
    info = state.get("sessions", {}).get(session_key)
    if not info:
        raise HTTPException(status_code=404, detail=f"Session {session_key!r} not found in ingest_state.json")
    return info


def _load_raw_messages(session_key: str) -> list[dict[str, Any]]:
    """Return normalized messages for a session (preserves ts_ms and index)."""
    info = _load_session_info(session_key)
    session_file = Path(info["session_file"])

    # 优先走消息缓存（避免读大型原始 JSONL）
    _ensure_msg_cache(info["session_file"])
    if session_key in _msg_cache:
        return _msg_cache[session_key]
    row_index: int = info["row_index"]

    if not session_file.exists():
        raise HTTPException(status_code=404, detail=f"Session file not found: {session_file}")

    payload: dict[str, Any] | None = None
    with session_file.open("r", encoding="utf-8") as fh:
        for i, line in enumerate(fh):
            if i == row_index:
                stripped = line.strip()
                if stripped:
                    payload = json.loads(stripped)
                break

    if payload is None:
        raise HTTPException(status_code=404, detail=f"Row {row_index} not found in {session_file}")

    # 格式检测：chaiting 用 "messages" 字段，hibae 用 "conversation"
    is_chaiting = "messages" in payload and "conversation" not in payload
    raw_messages: list[dict[str, Any]] = list(
        payload.get("messages" if is_chaiting else "conversation") or []
    )
    messages: list[dict[str, Any]] = []
    for idx, raw in enumerate(raw_messages, start=1):
        if is_chaiting:
            msg = _normalize_message_chaiting(raw, idx)
            if msg is None:
                continue
            messages.append(
                {
                    "index": idx,
                    "role": msg["role"],
                    "content": msg["content"],
                    "ts_ms": msg.get("ts_ms"),
                }
            )
            continue
        text = str(raw.get("text") or "").strip()
        if not text:
            continue
        role = "user" if raw.get("from_user") is True else "assistant"
        messages.append(
            {
                "index": idx,
                "role": role,
                "content": text,
                "ts_ms": raw.get("ts_ms"),
            }
        )
    return messages


def _load_config(config_file: str) -> dict[str, Any]:
    config_path = MOCK_DIR / config_file
    if not config_path.exists():
        raise HTTPException(status_code=404, detail=f"Config file not found: {config_file}")
    config_vars: dict[str, Any] = {}
    exec(config_path.read_text(encoding="utf-8"), config_vars)  # noqa: S102
    for key in ("system_prompt", "model_name", "model_api_key_env_name"):
        if key not in config_vars:
            raise HTTPException(status_code=400, detail=f"Missing {key!r} in config file")
    return {
        "system_prompt": str(config_vars["system_prompt"]),
        "model_name": str(config_vars["model_name"]),
        "model_api_key_env_name": str(config_vars["model_api_key_env_name"]),
        "model_api_base": config_vars.get("model_api_base"),
    }


def _fill_template(prompt: str, bae_name: str, user_name: str, extra: dict[str, str] | None = None) -> str:
    """Replace template variables; fall back to empty string for unknowns.

    extra keys from prompt_config: user_gender, bae_gender, personality, backstory, relationship
    """
    prompt = prompt.replace("{{.bae_name}}", bae_name)
    prompt = prompt.replace("{{.user_name}}", user_name)
    if extra:
        for key, val in extra.items():
            prompt = prompt.replace(f"{{{{.{key}}}}}", val)
    prompt = re.sub(r"\{\{\.\w+\}\}", "", prompt)
    return prompt


# ---------------------------------------------------------------------------
# light_memory retrieval
# ---------------------------------------------------------------------------


def _retrieve_memories(
    *,
    memory_api_base: str,
    user_id: str,
    assistant_id: str,
    group_id: str,
    query: str,
    max_extract_msg_cursor: int,
) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "user_id": user_id,
        "assistant_id": assistant_id,
        "product": "hibae",
        "group_id": group_id,
        "retrieve_range": "session",
        "retrieve_type": "fact",
        "query": query,
        "top_k": 10,
        "max_extract_msg_cursor": max_extract_msg_cursor,
    }
    response = requests.post(
        f"{memory_api_base.rstrip('/')}/memory/retrieve",
        json=payload,
        timeout=MEMORY_API_TIMEOUT,
    )
    response.raise_for_status()
    return response.json()


# ---------------------------------------------------------------------------
# LLM debug logging
# ---------------------------------------------------------------------------


def _log_llm_call(
    *,
    stage: str,
    model: str,
    base_url: str | None,
    messages: list[dict[str, Any]],
    response_content: str | None,
    usage: dict[str, Any] | None,
    duration_ms: float,
    status: str,
    error_info: dict[str, Any] | None = None,
    log_context: dict[str, Any] | None = None,
) -> None:
    """Append one LLM call record to logs/llm_debug.jsonl (aligned with light_memory format)."""
    LLM_LOG_FILE.parent.mkdir(parents=True, exist_ok=True)
    record: dict[str, Any] = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "log_id": str(uuid.uuid4()),
        "status": status,
        "stage": stage,
        "model": model,
        "base_url": base_url or "",
        "duration_ms": round(duration_ms, 2),
        "context": log_context or {},
        "request": {"messages": messages},
        "response": {
            "content": response_content or "",
            "usage": usage or {},
        },
    }
    if error_info:
        record["error"] = error_info
    try:
        with LLM_LOG_FILE.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(record, ensure_ascii=False) + "\n")
    except Exception as exc:  # noqa: BLE001
        logger.warning("LLM_LOG | failed to write log: %s", exc)


# ---------------------------------------------------------------------------
# LLM call (OpenAI-compatible REST)
# ---------------------------------------------------------------------------


def _call_llm(
    *,
    model_name: str,
    api_base: str | None,
    api_key: str,
    system_prompt: str,
    history: list[dict[str, str]],
    user_message: str,
    stage: str = "chat_generation",
    log_context: dict[str, Any] | None = None,
) -> str:
    if not api_base:
        raise RuntimeError("model_api_base is not set in config file")

    chat_messages: list[dict[str, Any]] = []
    if system_prompt:
        chat_messages.append({"role": "system", "content": system_prompt})
    chat_messages.extend(history)
    chat_messages.append({"role": "user", "content": user_message})

    t0 = time.perf_counter()
    status = "success"
    error_info: dict[str, Any] | None = None
    response_content: str | None = None
    usage: dict[str, Any] | None = None

    try:
        response = requests.post(
            f"{api_base.rstrip('/')}/chat/completions",
            headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
            json={"model": model_name, "messages": chat_messages},
            timeout=LLM_API_TIMEOUT,
        )
        response.raise_for_status()
        data = response.json()
        response_content = str(data["choices"][0]["message"]["content"] or "")
        usage = data.get("usage")
        return response_content
    except Exception as exc:  # noqa: BLE001
        status = "error"
        error_info = {"type": type(exc).__name__, "message": str(exc)}
        raise
    finally:
        _log_llm_call(
            stage=stage,
            model=model_name,
            base_url=api_base,
            messages=chat_messages,
            response_content=response_content,
            usage=usage,
            duration_ms=(time.perf_counter() - t0) * 1000,
            status=status,
            error_info=error_info,
            log_context=log_context,
        )


# ---------------------------------------------------------------------------
# API endpoints
# ---------------------------------------------------------------------------


@app.get("/api/sessions")
def get_sessions() -> list[dict[str, Any]]:
    """List all sessions that have been ingested."""
    state = _load_state()
    result: list[dict[str, Any]] = []
    for key, info in state.get("sessions", {}).items():
        result.append(
            {
                "key": key,
                "user_id": info.get("user_id", ""),
                "bot_name": info.get("assistant_id", ""),
                "group_id": info.get("group_id", ""),
                "status": info.get("status", ""),
                "ingested_rounds": info.get("ingested_rounds", 0),
                "total_chunks": info.get("total_chunks", 0),
                "total_messages": info.get("total_messages", 0),
            }
        )
    return result


@app.get("/api/sessions/{session_key:path}/messages")
def get_session_messages(session_key: str) -> list[dict[str, Any]]:
    """Return the normalized message list for a session."""
    return _load_raw_messages(session_key)


DEFAULT_LLM_QUERY_PROMPT = """\
You are a memory retrieval assistant. Given the recent conversation messages below, decide whether retrieving long-term memories would be helpful for generating the next response.

Output a JSON object with exactly two fields:
- "should_retrieve": true if memory retrieval would help, false otherwise
- "query_content": a concise search query summarizing what to look up (even if should_retrieve is false, provide a best-effort query)

Conversation:
{messages}"""


def _build_query(
    mode: str,
    cursor_msg: dict[str, Any],
    window_msgs: list[dict[str, Any]],
) -> str:
    """Construct the retrieval query string based on query_mode."""
    if mode == "single":
        return cursor_msg["content"]
    if mode == "prefixed":
        return f"User: {cursor_msg['content']}"
    if mode in ("window_generic", "window_named"):
        # Both use same generic labels since current data has no specific names
        lines: list[str] = []
        for m in window_msgs:
            label = "User" if m["role"] == "user" else "Assistant"
            lines.append(f"{label}: {m['content']}")
        return "\n".join(lines) if lines else cursor_msg["content"]
    # llm_generated — caller handles this separately
    return cursor_msg["content"]


def _generate_llm_query(
    *,
    window_msgs: list[dict[str, Any]],
    llm_prompt: str | None,
    config_file: str = "config1.py",
    log_context: dict[str, Any] | None = None,
) -> tuple[dict[str, Any], str]:
    """Call LLM to generate a retrieval query. Returns (parsed_result, raw_response)."""
    config = _load_config(config_file)
    api_key = os.environ.get(config["model_api_key_env_name"], "")

    lines: list[str] = []
    for m in window_msgs:
        label = "User" if m["role"] == "user" else "Assistant"
        lines.append(f"{label}: {m['content']}")
    messages_text = "\n".join(lines)

    prompt_template = llm_prompt if llm_prompt else DEFAULT_LLM_QUERY_PROMPT
    user_message = prompt_template.replace("{messages}", messages_text)

    raw = _call_llm(
        model_name=config["model_name"],
        api_base=config["model_api_base"],
        api_key=api_key,
        system_prompt="",
        history=[],
        user_message=user_message,
        stage="query_generation",
        log_context=log_context,
    )

    # Parse JSON from response (handle markdown code fences)
    clean = raw.strip()
    if clean.startswith("```"):
        clean = "\n".join(clean.split("\n")[1:])
        clean = clean.rsplit("```", 1)[0].strip()
    parsed: dict[str, Any] = json.loads(clean)
    return parsed, raw


class RetrieveRequest(BaseModel):
    session_key: str
    msg_cursor: int  # 1-indexed; use as max_extract_msg_cursor
    query_mode: str = "single"  # single | prefixed | window_generic | window_named | llm_generated
    retrieve_window: int = 10   # number of messages to include for window/llm modes
    llm_prompt: str | None = None  # custom prompt for llm_generated mode


@app.post("/api/retrieve")
def retrieve_only(req: RetrieveRequest) -> dict[str, Any]:
    """Lightweight endpoint: only retrieve memories, no LLM call."""
    info = _load_session_info(req.session_key)
    memory_api_base: str = info.get("memory_api_base", "")

    all_messages = _load_raw_messages(req.session_key)
    if req.msg_cursor < 1 or req.msg_cursor > len(all_messages):
        raise HTTPException(status_code=400, detail=f"msg_cursor {req.msg_cursor} out of range")

    cursor_msg = all_messages[req.msg_cursor - 1]
    # Window: messages strictly before cursor, capped to retrieve_window
    preceding = all_messages[: req.msg_cursor - 1]
    window_msgs = preceding[-req.retrieve_window :] if req.retrieve_window > 0 else []

    # ── Build query ─────────────────────────────────────────────────────────
    llm_result: dict[str, Any] | None = None
    llm_raw_response: str | None = None
    constructed_query: str = ""
    skip_retrieve = False

    if req.query_mode == "llm_generated":
        try:
            llm_result, llm_raw_response = _generate_llm_query(
                window_msgs=window_msgs,
                llm_prompt=req.llm_prompt,
                log_context={
                    "session_key": req.session_key,
                    "user_id": info.get("user_id", ""),
                    "assistant_id": info.get("assistant_id", ""),
                    "msg_cursor": req.msg_cursor,
                    "query_mode": req.query_mode,
                },
            )
            if llm_result.get("should_retrieve"):
                constructed_query = str(llm_result.get("query_content") or "")
            else:
                skip_retrieve = True
                constructed_query = str(llm_result.get("query_content") or "")
        except Exception as exc:  # noqa: BLE001
            llm_raw_response = str(exc)
            constructed_query = cursor_msg["content"]
    else:
        constructed_query = _build_query(req.query_mode, cursor_msg, window_msgs)

    logger.info(
        "RETRIEVE | session=%s cursor=%d mode=%s user_id=%s query=%r",
        req.session_key,
        req.msg_cursor,
        req.query_mode,
        info.get("user_id", ""),
        constructed_query[:80],
    )

    memories: list[dict[str, Any]] = []
    formatted_prompt = ""
    summary: str | None = None
    error: str | None = None

    if skip_retrieve:
        logger.info("RETRIEVE | skipped by llm_generated (should_retrieve=false)")
    elif memory_api_base:
        t0 = time.perf_counter()
        try:
            resp = _retrieve_memories(
                memory_api_base=memory_api_base,
                user_id=info["user_id"],
                assistant_id=info["assistant_id"],
                group_id=info["group_id"],
                query=constructed_query,
                max_extract_msg_cursor=req.msg_cursor,
            )
            memories = list(resp.get("memories") or [])
            formatted_prompt = str(resp.get("formatted_prompt") or "")
            summary = resp.get("summary") or None
            logger.info(
                "RETRIEVE | done  hits=%d duration=%.2fs payload=%s",
                len(memories),
                time.perf_counter() - t0,
                json.dumps(
                    {
                        "user_id": info["user_id"],
                        "assistant_id": info["assistant_id"],
                        "group_id": info["group_id"],
                        "max_extract_msg_cursor": req.msg_cursor,
                        "query": constructed_query[:80],
                        "retrieve_type": "fact",
                        "top_k": 10,
                    },
                    ensure_ascii=False,
                ),
            )
        except Exception as exc:  # noqa: BLE001
            error = str(exc)
            logger.error("RETRIEVE | error duration=%.2fs err=%s", time.perf_counter() - t0, exc)
    else:
        logger.warning("RETRIEVE | skipped — memory_api_base not set for session %s", req.session_key)

    return {
        "msg_cursor": req.msg_cursor,
        "query_mode": req.query_mode,
        "query_message": cursor_msg["content"],
        "constructed_query": constructed_query,
        "memories": [
            {
                "content": m.get("content", ""),
                "score": m.get("score", 0.0),
                "memory_layer": m.get("memory_layer", ""),
                "formatted": m.get("formatted", ""),
            }
            for m in memories
        ],
        "formatted_prompt": formatted_prompt,
        "summary": summary,
        "llm_result": llm_result,
        "llm_raw_response": llm_raw_response,
        "skip_retrieve": skip_retrieve,
        "error": error,
    }


class RawListRequest(BaseModel):
    session_key: str
    msg_cursor: int  # 1-indexed; used as max_extract_msg_cursor
    top_k: int = 50


@app.post("/api/raw-list")
def raw_list(req: RawListRequest) -> dict[str, Any]:
    """Return all stored memories up to msg_cursor (no semantic search)."""
    info = _load_session_info(req.session_key)
    memory_api_base: str = info.get("memory_api_base", "")

    all_messages = _load_raw_messages(req.session_key)
    if req.msg_cursor < 1 or req.msg_cursor > len(all_messages):
        raise HTTPException(status_code=400, detail=f"msg_cursor {req.msg_cursor} out of range")

    memories: list[dict[str, Any]] = []
    error: str | None = None

    if memory_api_base:
        payload: dict[str, Any] = {
            "user_id": info["user_id"],
            "assistant_id": info["assistant_id"],
            "product": "hibae",
            "group_id": info["group_id"],
            "retrieve_range": "session",
            "retrieve_type": "fact",
            "query": "",
            "msgs": [],
            "top_k": req.top_k,
            "max_extract_msg_cursor": req.msg_cursor,
        }
        t0 = time.perf_counter()
        try:
            resp = requests.post(
                f"{memory_api_base.rstrip('/')}/memory/raw-list",
                json=payload,
                timeout=MEMORY_API_TIMEOUT,
            )
            resp.raise_for_status()
            data = resp.json()
            memories = list(data.get("memories") or [])
            logger.info(
                "RAW-LIST | session=%s cursor=%d hits=%d duration=%.2fs",
                req.session_key, req.msg_cursor, len(memories), time.perf_counter() - t0,
            )
        except Exception as exc:  # noqa: BLE001
            error = str(exc)
            logger.error("RAW-LIST | error duration=%.2fs err=%s", time.perf_counter() - t0, exc)
    else:
        logger.warning("RAW-LIST | skipped — memory_api_base not set for session %s", req.session_key)

    return {
        "msg_cursor": req.msg_cursor,
        "memories": [
            {
                "content": m.get("content", ""),
                "score": m.get("score", 0.0),
                "memory_layer": m.get("memory_layer", ""),
            }
            for m in memories
        ],
        "error": error,
    }


def _build_memory_prompt(memories: list[dict[str, Any]], summary: str | None = None) -> str:
    """Build English memory block from memories list (no Chinese header, no role prefix).

    If summary is provided, it is prepended as a [Context Summary] section.
    """
    parts: list[str] = []
    if summary and summary.strip():
        parts.append(f"[Context Summary]\n{summary.strip()}")
    lines = [m.get("content", "").strip() for m in memories if m.get("content", "").strip()]
    if lines:
        body = "\n".join(f"- {line}" for line in lines)
        parts.append(f"[Relevant memories from past conversations]\n{body}")
    return "\n\n".join(parts)


class FetchRequest(BaseModel):
    session_key: str
    msg_cursor: int  # 1-indexed position in the message list; must point to a user message
    config_file: str = "config1.py"
    bae_name: str = "Alice"
    user_name: str = "Bob"
    context_window: int = 20   # how many recent messages to include as multi-turn history
    query_mode: str = "single"  # which retrieve mode to use for memory injection
    retrieve_window: int = 10   # window size for window_generic/window_named/llm_generated modes


@app.post("/api/chat/fetch")
def fetch_comparison(req: FetchRequest) -> dict[str, Any]:
    """Core endpoint: fetch bot responses with and without memory injection.

    Parallel LLM calls:
      - left  (no memory): base system prompt
      - right (memory):    base prompt + memory block appended with \\n
    """
    # Load session info
    info = _load_session_info(req.session_key)
    memory_api_base: str = info.get("memory_api_base", "")

    # Load messages
    all_messages = _load_raw_messages(req.session_key)
    if req.msg_cursor < 1 or req.msg_cursor > len(all_messages):
        raise HTTPException(
            status_code=400,
            detail=f"msg_cursor {req.msg_cursor} out of range [1, {len(all_messages)}]",
        )

    # Context = messages up to and including the cursor position
    context_messages = all_messages[: req.msg_cursor]

    # The query is the last message in context
    query_msg = context_messages[-1]

    # LLM history = preceding messages, capped to context_window
    preceding = context_messages[:-1]
    windowed = preceding[-req.context_window :] if req.context_window > 0 else []
    llm_history = [{"role": m["role"], "content": m["content"]} for m in windowed]

    # Load chatbot config
    config = _load_config(req.config_file)
    api_key = os.environ.get(config["model_api_key_env_name"], "")

    # Load per-user profile fields from prompt_config.json
    prompt_cfg = _load_prompt_config()
    user_profile = prompt_cfg.get(info["user_id"], {})
    extra_vars = {k: str(user_profile.get(k) or "") for k in ("user_gender", "bae_gender", "personality", "backstory", "relationship")}
    if user_profile:
        logger.info("PROMPT_CONFIG | user_id=%s profile=%s", info["user_id"], extra_vars)
    else:
        logger.warning("PROMPT_CONFIG | user_id=%s not found in prompt_config, falling back to empty vars", info["user_id"])

    base_prompt = _fill_template(config["system_prompt"], req.bae_name, req.user_name, extra_vars)

    # Build retrieve query using selected query_mode
    preceding_for_window = context_messages[:-1]
    window_msgs_for_query = preceding_for_window[-req.retrieve_window :] if req.retrieve_window > 0 else []
    retrieve_query = _build_query(req.query_mode, query_msg, window_msgs_for_query)

    # Retrieve memories (only if memory_api_base is known)
    memories: list[dict[str, Any]] = []
    retrieve_summary: str | None = None
    retrieve_error: str | None = None

    if memory_api_base:
        try:
            retrieve_resp = _retrieve_memories(
                memory_api_base=memory_api_base,
                user_id=info["user_id"],
                assistant_id=info["assistant_id"],
                group_id=info["group_id"],
                query=retrieve_query,
                max_extract_msg_cursor=req.msg_cursor,
            )
            memories = list(retrieve_resp.get("memories") or [])
            retrieve_summary = retrieve_resp.get("summary") or None
        except Exception as exc:  # noqa: BLE001
            retrieve_error = str(exc)

    # Build system prompts (summary injected before memories)
    memory_block = _build_memory_prompt(memories, summary=retrieve_summary)
    prompt_without = base_prompt
    prompt_with = f"{base_prompt}\n{memory_block}" if memory_block else base_prompt

    # Parallel LLM calls
    errors: list[str] = []
    response_without = ""
    response_with = ""

    _base_log_ctx: dict[str, Any] = {
        "session_key": req.session_key,
        "user_id": info.get("user_id", ""),
        "assistant_id": info.get("assistant_id", ""),
        "msg_cursor": req.msg_cursor,
        "query_mode": req.query_mode,
    }

    def _call_without() -> str:
        return _call_llm(
            model_name=config["model_name"],
            api_base=config["model_api_base"],
            api_key=api_key,
            system_prompt=prompt_without,
            history=llm_history,
            user_message=query_msg["content"],
            stage="chat_generation",
            log_context={**_base_log_ctx, "with_memory": False},
        )

    def _call_with() -> str:
        return _call_llm(
            model_name=config["model_name"],
            api_base=config["model_api_base"],
            api_key=api_key,
            system_prompt=prompt_with,
            history=llm_history,
            user_message=query_msg["content"],
            stage="chat_generation",
            log_context={**_base_log_ctx, "with_memory": True},
        )

    with ThreadPoolExecutor(max_workers=2) as executor:
        future_without = executor.submit(_call_without)
        future_with = executor.submit(_call_with)

        try:
            response_without = future_without.result(timeout=LLM_API_TIMEOUT + 10)
        except Exception as exc:  # noqa: BLE001
            errors.append(f"without_memory: {exc}")
            response_without = f"[Error: {exc}]"

        try:
            response_with = future_with.result(timeout=LLM_API_TIMEOUT + 10)
        except Exception as exc:  # noqa: BLE001
            errors.append(f"with_memory: {exc}")
            response_with = f"[Error: {exc}]"

    if retrieve_error:
        errors.append(f"retrieve: {retrieve_error}")

    return {
        "query_message": query_msg["content"],
        "msg_cursor": req.msg_cursor,
        "memories": [
            {
                "content": m.get("content", ""),
                "score": m.get("score", 0.0),
                "memory_layer": m.get("memory_layer", ""),
                "formatted": m.get("formatted", ""),
            }
            for m in memories
        ],
        "formatted_prompt": memory_block,
        "summary": retrieve_summary,
        "query_mode": req.query_mode,
        "retrieve_query": retrieve_query,
        "context_window": req.context_window,
        "history_length": len(llm_history),
        "response_without_memory": response_without,
        "response_with_memory": response_with,
        "system_prompt_with_memory": prompt_with,
        "errors": errors,
    }


# ---------------------------------------------------------------------------
# Memory Follow: pre-computed comparison results
# ---------------------------------------------------------------------------

def _valid_follow_file(name: str) -> bool:
    return (
        name.startswith("memory_follow_run_")
        and name.endswith(".jsonl")
        and "/" not in name
        and "\\" not in name
    )


@app.get("/api/ignore-list")
def get_ignore_list() -> list[str]:
    """返回 ignore_testcases.txt 中的 session_key 列表。"""
    ignore_file = MOCK_DIR / "ignore_testcases.txt"
    if not ignore_file.exists():
        return []
    keys = [line.strip() for line in ignore_file.read_text(encoding="utf-8").splitlines() if line.strip()]
    logger.info("IGNORE_LIST | loaded %d keys", len(keys))
    return keys


@app.get("/api/memory-follow/runs")
def list_memory_follow_runs() -> list[str]:
    """列出 mock_full_chat/ 下所有 memory_follow_run_*.jsonl 文件。"""
    files = sorted(MOCK_DIR.glob("memory_follow_run_*.jsonl"))
    result = [f.name for f in files]
    logger.info("MEMORY_FOLLOW | list_runs count=%d", len(result))
    return result


@app.get("/api/memory-follow/records")
def get_memory_follow_records(file: str) -> dict[str, Any]:
    """返回指定 run 文件的全部记录列表。"""
    if not _valid_follow_file(file):
        raise HTTPException(status_code=400, detail="Invalid file name")
    path = MOCK_DIR / file
    if not path.exists():
        raise HTTPException(status_code=404, detail=f"File not found: {file}")
    records: list[dict[str, Any]] = []
    with path.open(encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if line:
                try:
                    records.append(json.loads(line))
                except Exception:  # noqa: BLE001
                    pass
    logger.info("MEMORY_FOLLOW | records file=%s count=%d", file, len(records))
    return {"records": records, "total": len(records)}


class MemoryFollowExportRequest(BaseModel):
    file: str
    session_key: str
    cursor_from: int = 0   # 0 = 不限下界
    cursor_to: int = 0     # 0 = 不限上界
    query_mode: str = ""   # 空=不过滤，传值则只导出该 mode 的记录
    with_history: bool = False


@app.post("/api/memory-follow/export")
def export_memory_follow(req: MemoryFollowExportRequest) -> dict[str, Any]:
    """导出指定 session + cursor 范围的对比结果为 txt 文本。"""
    if not _valid_follow_file(req.file):
        raise HTTPException(status_code=400, detail="Invalid file name")
    path = MOCK_DIR / req.file
    if not path.exists():
        raise HTTPException(status_code=404, detail=f"File not found: {req.file}")

    # 用 dict 去重：同一 (session_key, msg_cursor, query_mode) 后来的覆盖前面的（与 web 端行为一致）
    deduped: dict[tuple, dict[str, Any]] = {}
    with path.open(encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if not line:
                continue
            try:
                rec = json.loads(line)
                if rec.get("session_key") != req.session_key:
                    continue
                if req.query_mode and rec.get("query_mode") != req.query_mode:
                    continue
                cursor = rec.get("msg_cursor", 0)
                if req.cursor_from > 0 and cursor < req.cursor_from:
                    continue
                if req.cursor_to > 0 and cursor > req.cursor_to:
                    continue
                key = (rec.get("session_key"), rec.get("msg_cursor"), rec.get("query_mode"))
                deduped[key] = rec  # 后来的覆盖前面的
            except Exception:  # noqa: BLE001
                pass

    records = list(deduped.values())
    cache = None
    if req.with_history:
        from memory_follow import _load_msg_cache
        cache = _load_msg_cache()
    text = build_export_text(records, req.with_history, msg_cache=cache)
    logger.info(
        "MEMORY_FOLLOW | export file=%s session=%s cursor=%s~%s query_mode=%s with_history=%s records=%d",
        req.file, req.session_key, req.cursor_from or "*", req.cursor_to or "*",
        req.query_mode or "*", req.with_history, len(records),
    )
    return {"text": text, "record_count": len(records)}


# ---------------------------------------------------------------------------
# Static file serving
# ---------------------------------------------------------------------------

if STATIC_DIR.exists():
    app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


@app.get("/")
def serve_index() -> FileResponse:
    index_file = STATIC_DIR / "index.html"
    if not index_file.exists():
        raise HTTPException(status_code=404, detail="index.html not found in static/")
    return FileResponse(str(index_file))


if __name__ == "__main__":
    import sys

    import uvicorn

    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8080
    uvicorn.run(app, host="0.0.0.0", port=port, reload=False)
