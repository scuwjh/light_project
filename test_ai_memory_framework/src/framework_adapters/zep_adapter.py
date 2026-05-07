from __future__ import annotations

import os
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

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


class ZepAdapter(BaseBenchmarkAdapter):
    max_messages_per_request = 30

    def __init__(
        self,
        args: Any,
        model_name: str,
        ingest_mode: str,
        source_file: str | None = None,
        requests_module: Any = requests,
    ) -> None:
        super().__init__(framework="zep", model_name=model_name, ingest_mode=ingest_mode)
        self.args = args
        self.source_file = source_file
        self.requests = requests_module
        self._settled_sessions: set[str] = set()

    @property
    def base_url(self) -> str:
        explicit = getattr(self.args, "zep_api_base", None)
        if explicit:
            return self._normalize_api_base(str(explicit))
        port = int(getattr(self.args, "zep_api_port", 18002))
        return f"http://localhost:{port}/api/v2"

    @property
    def auth_headers(self) -> dict[str, str]:
        api_secret = (
            getattr(self.args, "zep_api_secret", None)
            or os.environ.get("ZEP_API_SECRET")
            or "zep-local-dev-secret"
        )
        if not api_secret:
            raise RuntimeError("缺少 ZEP_API_SECRET，无法访问 Zep CE API")
        return {"Authorization": f"Api-Key {api_secret}"}

    @property
    def poll_interval_sec(self) -> float:
        value = getattr(self.args, "zep_poll_interval_sec", None)
        return max(float(1.0 if value is None else value), 0.0)

    @property
    def snapshot_timeout_sec(self) -> float:
        value = getattr(self.args, "zep_snapshot_timeout_sec", None)
        return max(float(5.0 if value is None else value), 0.0)

    @property
    def retrieve_settle_sec(self) -> float:
        value = getattr(self.args, "zep_retrieve_settle_sec", None)
        return max(float(15.0 if value is None else value), 0.0)

    def _normalize_api_base(self, value: str) -> str:
        trimmed = value.rstrip("/")
        if trimmed.endswith("/api/v2"):
            return trimmed
        return f"{trimmed}/api/v2"

    def check_ready(self) -> None:
        response = self.requests.get(f"{self.base_url}/sessions", headers=self.auth_headers, timeout=5)
        response.raise_for_status()

    def _build_stream(self, conversation: dict[str, Any]) -> list[dict[str, Any]]:
        train_turns = conversation.get("train_turns", [])
        if self.ingest_mode == "user_only":
            return [
                {"role": turn["role"], "content": turn["content"]}
                for turn in train_turns
                if turn.get("role") == "user"
            ]
        return [{"role": turn["role"], "content": turn["content"]} for turn in train_turns]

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
        runtime_user_id = f"chatjsonl_zep_user_{run_prefix}_{suffix}"
        session_id = (
            f"chatjsonl_zep_{run_prefix}_{safe_slug(self.model_name, 'model')}_{self.ingest_mode}_{suffix}_{int(time.time())}"
        )
        return runtime_user_id, session_id

    def _create_session(self, session_id: str, conversation: dict[str, Any]) -> dict[str, Any]:
        payload = {
            "session_id": session_id,
            "metadata": {
                "conversation_id": conversation.get("conversation_id"),
                "source_row_index": conversation.get("source_row_index"),
            },
        }
        response = self.requests.post(f"{self.base_url}/sessions", json=payload, headers=self.auth_headers, timeout=30)
        response.raise_for_status()
        return response.json()

    def _fetch_memory(self, session_id: str) -> dict[str, Any]:
        response = self.requests.get(
            f"{self.base_url}/sessions/{session_id}/memory",
            headers=self.auth_headers,
            timeout=60,
        )
        response.raise_for_status()
        return response.json()

    def _fetch_memory_best_effort(self, session_id: str) -> dict[str, Any] | None:
        deadline = time.monotonic() + self.snapshot_timeout_sec
        last_snapshot: dict[str, Any] | None = None
        while True:
            try:
                snapshot = self._fetch_memory(session_id)
                last_snapshot = snapshot
                return last_snapshot
            except Exception:  # noqa: BLE001
                pass
            if time.monotonic() >= deadline:
                return last_snapshot
            if self.poll_interval_sec > 0:
                time.sleep(self.poll_interval_sec)

    def _settle_before_retrieve(self, session_id: str) -> None:
        if session_id in self._settled_sessions:
            return
        if self.retrieve_settle_sec > 0:
            time.sleep(self.retrieve_settle_sec)
        self._settled_sessions.add(session_id)

    def _build_message_payload(self, stream: list[dict[str, Any]]) -> list[dict[str, str]]:
        messages: list[dict[str, str]] = []
        for item in stream:
            role = str(item["role"])
            messages.append(
                {
                    "role": role,
                    "role_type": role,
                    "content": str(item["content"]),
                }
            )
        return messages

    def _split_batches(self, messages: list[dict[str, str]]) -> list[list[dict[str, str]]]:
        if not messages:
            return [[]]
        step = self.max_messages_per_request
        return [messages[index : index + step] for index in range(0, len(messages), step)]

    def write_conversation(self, conversation: dict[str, Any]) -> dict[str, Any]:
        runtime_user_id, session_id = self._build_runtime_ids(conversation)
        stream = self._build_stream(conversation)
        session_payload = self._create_session(session_id, conversation)
        messages = self._build_message_payload(stream)
        write_events: list[dict[str, Any]] = []
        for batch in self._split_batches(messages):
            memory_payload = {"messages": batch}
            response = self.requests.post(
                f"{self.base_url}/sessions/{session_id}/memory",
                json=memory_payload,
                headers=self.auth_headers,
                timeout=120,
            )
            response.raise_for_status()
            try:
                add_response = response.json()
            except Exception:  # noqa: BLE001
                add_response = {}
            write_events.append(
                {
                    "message_count": len(batch),
                    "messages": batch,
                    "session_request": session_payload,
                    "response": add_response,
                }
            )
        return {
            "row_index": conversation.get("row_index", conversation.get("source_row_index")),
            "conversation_id": conversation.get("conversation_id"),
            "dataset_unique_id": conversation.get("dataset_unique_id"),
            "runtime_user_id": runtime_user_id,
            "session_id": session_id,
            "input_message_count": len(messages),
            "error_count": 0,
            "errors": [],
            "write_events": write_events,
        }

    def capture_write_result(self, runtime_record: dict[str, Any]) -> dict[str, Any]:
        snapshot = self._fetch_memory_best_effort(runtime_record["session_id"])
        status = "fetched" if snapshot is not None else "unavailable"
        return {
            "stored_memory_snapshot": snapshot,
            "stored_memory_snapshot_status": status,
        }

    def retrieve(self, runtime_record: dict[str, Any], request_payload: dict[str, Any]) -> dict[str, Any]:
        self._settle_before_retrieve(runtime_record["session_id"])
        payload = {
            "text": request_payload["query"],
            "session_ids": [runtime_record["session_id"]],
        }
        response = self.requests.post(
            f"{self.base_url}/sessions/search?limit=5",
            json=payload,
            headers=self.auth_headers,
            timeout=60,
        )
        response.raise_for_status()
        raw_payload = response.json()
        candidates = raw_payload.get("results", [])
        results: list[dict[str, Any]] = []
        for item in candidates:
            if not isinstance(item, dict):
                continue
            fact = item.get("fact")
            if isinstance(fact, dict):
                results.append(
                    {
                        **fact,
                        "title": "fact",
                        "content": fact.get("fact", ""),
                        "memory_type": "fact",
                        "score": fact.get("score") or item.get("score"),
                    }
                )
                continue
            message = item.get("message")
            if isinstance(message, dict):
                results.append(
                    {
                        **message,
                        "title": message.get("role") or "message",
                        "content": message.get("content", ""),
                        "memory_type": "message",
                        "score": item.get("score"),
                    }
                )
        return {
            "results": results,
            "request_scope": {
                "user_id": runtime_record["runtime_user_id"],
                "session_id": runtime_record["session_id"],
            },
            "raw_response": raw_payload,
        }

    def export_raw_storage(self, runtime_records: list[dict[str, Any]], output_dir: Path) -> Path:
        cases: list[dict[str, Any]] = []
        for runtime_record in runtime_records:
            memory_snapshot = self._fetch_memory_best_effort(runtime_record["session_id"])
            memory_snapshot_status = "fetched" if memory_snapshot is not None else "unavailable"
            cases.append(
                {
                    **runtime_record,
                    "memory_snapshot": memory_snapshot,
                    "memory_snapshot_status": memory_snapshot_status,
                }
            )

        path = output_dir / f"zep_raw_storage_{self.ingest_mode}_{safe_slug(self.model_name, 'model')}.json"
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
