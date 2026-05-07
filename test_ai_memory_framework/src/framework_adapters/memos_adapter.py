from __future__ import annotations

import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.parse import urlencode

import requests

from src.experiment_protocol.io import write_json
from src.framework_adapters.base import BaseBenchmarkAdapter


def safe_slug(value: str, default: str) -> str:
    chars = []
    for ch in value:
        if ch.isalnum():
            chars.append(ch.lower())
        elif ch in {"-", "_"}:
            chars.append(ch)
        else:
            chars.append("_")
    slug = "".join(chars).strip("_")
    return slug[:48] or default


def parse_iso_from_ts_ms(ts_ms: float | None, fallback: datetime) -> str:
    if ts_ms is not None:
        return datetime.fromtimestamp(float(ts_ms) / 1000, tz=timezone.utc).isoformat()
    return fallback.isoformat()


class MemOSAdapter(BaseBenchmarkAdapter):
    def __init__(
        self,
        args: Any,
        model_name: str,
        ingest_mode: str,
        source_file: str | None = None,
        requests_module: Any = requests,
    ) -> None:
        super().__init__(framework="memos", model_name=model_name, ingest_mode=ingest_mode)
        self.args = args
        self.source_file = source_file
        self.requests = requests_module

    @property
    def base_url(self) -> str:
        explicit = getattr(self.args, "memos_api_base", None)
        if explicit:
            return str(explicit).rstrip("/")
        port = int(getattr(self.args, "memos_api_port", 18001))
        return f"http://localhost:{port}"

    def check_ready(self) -> None:
        response = self.requests.get(f"{self.base_url}/openapi.json", timeout=5)
        response.raise_for_status()

    @property
    def add_mode(self) -> str:
        value = str(getattr(self.args, "memos_add_mode", "async") or "async").strip().lower()
        return "sync" if value == "sync" else "async"

    @property
    def add_timeout_sec(self) -> float:
        return float(getattr(self.args, "memos_add_timeout_sec", 30) or 30)

    @property
    def wait_timeout_sec(self) -> float:
        return float(getattr(self.args, "memos_wait_timeout_sec", 180) or 180)

    @property
    def poll_interval_sec(self) -> float:
        return float(getattr(self.args, "memos_poll_interval_sec", 0.5) or 0.5)

    @property
    def message_batch_size(self) -> int:
        value = int(getattr(self.args, "memos_message_batch_size", 20) or 20)
        return max(1, value)

    def _build_stream(self, conversation: dict[str, Any]) -> list[dict[str, Any]]:
        train_turns = conversation.get("train_turns", [])
        if self.ingest_mode == "user_only":
            return [
                {"role": turn["role"], "content": turn["content"], "ts_ms": turn.get("timestamp_ms")}
                for turn in train_turns
                if turn.get("role") == "user"
            ]
        return [
            {"role": turn["role"], "content": turn["content"], "ts_ms": turn.get("timestamp_ms")}
            for turn in train_turns
        ]

    def _build_runtime_ids(self, conversation: dict[str, Any]) -> tuple[str, str]:
        run_prefix = safe_slug(str(getattr(self, "run_prefix", "") or "run"), "run")
        key_source = str(
            conversation.get("dataset_unique_id")
            or conversation.get("conversation_id")
            or conversation.get("row_index")
            or conversation.get("source_row_index")
            or "conversation"
        )
        suffix = safe_slug(key_source, "case")
        runtime_user_id = (
            f"chatjsonl_memos_{run_prefix}_{safe_slug(self.model_name, 'model')}_{self.ingest_mode}_{suffix}_{int(time.time())}"
        )
        runtime_session_id = f"session_{run_prefix}_{suffix}"
        return runtime_user_id, runtime_session_id

    def _build_messages(self, stream: list[dict[str, Any]]) -> list[dict[str, Any]]:
        fallback_base = datetime.now(timezone.utc)
        messages = []
        for item in stream:
            message = {
                "role": item["role"],
                "content": item["content"],
            }
            chat_time = parse_iso_from_ts_ms(item.get("ts_ms"), fallback_base)
            if chat_time:
                message["chat_time"] = chat_time
            messages.append(message)
        return messages

    def _split_batches(self, messages: list[dict[str, Any]]) -> list[list[dict[str, Any]]]:
        batch_size = self.message_batch_size
        return [messages[index : index + batch_size] for index in range(0, len(messages), batch_size)] or [[]]

    def _wait_until_idle(self, runtime_user_id: str) -> dict[str, Any]:
        query = urlencode(
            {
                "user_name": runtime_user_id,
                "timeout_seconds": self.wait_timeout_sec,
                "poll_interval": self.poll_interval_sec,
            }
        )
        response = self.requests.post(
            f"{self.base_url}/product/scheduler/wait?{query}",
            timeout=max(self.wait_timeout_sec + 5, self.add_timeout_sec),
        )
        response.raise_for_status()
        return response.json()

    def _fetch_memories(self, runtime_record: dict[str, Any]) -> dict[str, Any]:
        payload = {
            "user_id": runtime_record["runtime_user_id"],
            "memory_type": "text_mem",
            "mem_cube_ids": [runtime_record["mem_cube_id"]],
        }
        response = self.requests.post(f"{self.base_url}/product/get_all", json=payload, timeout=60)
        response.raise_for_status()
        return response.json().get("data", response.json())

    def write_conversation(self, conversation: dict[str, Any]) -> dict[str, Any]:
        runtime_user_id, runtime_session_id = self._build_runtime_ids(conversation)
        stream = self._build_stream(conversation)
        messages = self._build_messages(stream)
        batches = self._split_batches(messages)
        mem_cube_id = str(getattr(self.args, "memos_mem_cube_id", "default_cube")).strip() or "default_cube"
        write_events: list[dict[str, Any]] = []
        for batch_index, batch_messages in enumerate(batches, start=1):
            payload = {
                "user_id": runtime_user_id,
                "session_id": runtime_session_id,
                "writable_cube_ids": [mem_cube_id],
                "async_mode": self.add_mode,
                "messages": batch_messages,
                "info": {
                    "conversation_id": conversation.get("conversation_id"),
                    "source_row_index": conversation.get("source_row_index"),
                    "batch_index": batch_index,
                    "batch_count": len(batches),
                },
            }
            response = self.requests.post(f"{self.base_url}/product/add", json=payload, timeout=self.add_timeout_sec)
            response.raise_for_status()
            response_payload = response.json()
            wait_payload = None
            if self.add_mode == "async":
                wait_payload = self._wait_until_idle(runtime_user_id)
            write_events.append(
                {
                    "batch_index": batch_index,
                    "batch_count": len(batches),
                    "message_count": len(batch_messages),
                    "messages": batch_messages,
                    "request_payload": payload,
                    "response": response_payload,
                    "wait_response": wait_payload,
                }
            )

        return {
            "row_index": conversation.get("row_index", conversation.get("source_row_index")),
            "conversation_id": conversation.get("conversation_id"),
            "dataset_unique_id": conversation.get("dataset_unique_id"),
            "runtime_user_id": runtime_user_id,
            "runtime_session_id": runtime_session_id,
            "mem_cube_id": mem_cube_id,
            "input_message_count": len(messages),
            "batch_count": len(batches),
            "error_count": 0,
            "errors": [],
            "write_events": write_events,
        }

    def capture_write_result(self, runtime_record: dict[str, Any]) -> dict[str, Any]:
        return {"stored_memory_snapshot": self._fetch_memories(runtime_record)}

    def retrieve(self, runtime_record: dict[str, Any], request_payload: dict[str, Any]) -> dict[str, Any]:
        payload = {
            "query": request_payload["query"],
            "user_id": runtime_record["runtime_user_id"],
            "session_id": runtime_record["runtime_session_id"],
            "readable_cube_ids": [runtime_record["mem_cube_id"]],
            "top_k": request_payload.get("limit", 5),
            "mode": getattr(self.args, "memos_search_mode", "fast"),
        }
        response = self.requests.post(f"{self.base_url}/product/search", json=payload, timeout=120)
        response.raise_for_status()
        raw_payload = response.json()
        data = raw_payload.get("data", raw_payload)

        candidates = data.get("memory_list") or data.get("memories") or data.get("results") or []
        if not candidates and isinstance(data, dict):
            text_mem_groups = data.get("text_mem") or []
            for group in text_mem_groups:
                if isinstance(group, dict):
                    candidates.extend(group.get("memories") or [])
        results: list[dict[str, Any]] = []
        for item in candidates:
            if not isinstance(item, dict):
                continue
            content = item.get("memory") or item.get("memory_value") or item.get("content") or ""
            metadata = item.get("metadata") if isinstance(item.get("metadata"), dict) else {}
            results.append(
                {
                    **item,
                    "title": item.get("memory_type") or metadata.get("memory_type") or "text_mem",
                    "content": content,
                    "memory_type": item.get("memory_type") or metadata.get("memory_type") or "text_mem",
                    "score": item.get("score") or item.get("relativity") or metadata.get("relativity"),
                }
            )
        return {
            "results": results,
            "request_scope": {
                "user_id": runtime_record["runtime_user_id"],
                "session_id": runtime_record["runtime_session_id"],
                "mem_cube_id": runtime_record["mem_cube_id"],
            },
            "raw_response": raw_payload,
        }

    def export_raw_storage(self, runtime_records: list[dict[str, Any]], output_dir: Path) -> Path:
        cases: list[dict[str, Any]] = []
        for runtime_record in runtime_records:
            memory_snapshot = self._fetch_memories(runtime_record)
            cases.append({**runtime_record, "memory_snapshot": memory_snapshot})

        path = output_dir / f"memos_raw_storage_{self.ingest_mode}_{safe_slug(self.model_name, 'model')}.json"
        write_json(
            path,
            {
                "framework": self.framework,
                "mode": self.ingest_mode,
                "model_variant": self.model_name,
                "source_file": self.source_file,
                "generated_at": datetime.now(timezone.utc).isoformat(),
                "cases": cases,
            },
        )
        return path
