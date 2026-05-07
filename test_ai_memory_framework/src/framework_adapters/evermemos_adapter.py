from __future__ import annotations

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


def parse_iso_from_ts_ms(ts_ms: float | None, fallback: datetime) -> str:
    if ts_ms:
        return datetime.fromtimestamp(float(ts_ms) / 1000, tz=timezone.utc).isoformat()
    return fallback.isoformat()


class EverMemOSAdapter(BaseBenchmarkAdapter):
    def __init__(
        self,
        args: Any,
        model_name: str,
        ingest_mode: str,
        source_file: str | None = None,
        requests_module: Any = requests,
    ) -> None:
        super().__init__(framework="evermemos", model_name=model_name, ingest_mode=ingest_mode)
        self.args = args
        self.source_file = source_file
        self.requests = requests_module
        self.scene = str(getattr(args, "ever_scene", "") or "").strip()
        if not self.scene:
            raise ValueError("ever_scene 不能为空")

    @property
    def base_url(self) -> str:
        explicit = getattr(self.args, "ever_api_base", None)
        if explicit:
            return str(explicit).rstrip("/")
        port = int(getattr(self.args, "ever_api_port", 8000))
        return f"http://localhost:{port}"

    def check_ready(self) -> None:
        response = self.requests.get(f"{self.base_url}/health", timeout=5)
        response.raise_for_status()

    def _init_meta(self, group_id: str, group_name: str) -> None:
        now = datetime.now(timezone.utc).isoformat()
        payload = {
            "version": "1.0.0",
            "scene": self.scene,
            "scene_desc": {},
            "name": group_name,
            "description": "chat jsonl benchmark",
            "group_id": group_id,
            "created_at": now,
            "default_timezone": "Asia/Shanghai",
            "user_details": {
                "User": {"full_name": "DatasetUser", "role": "user", "extra": {}},
                "Assistant": {"full_name": "DatasetAssistant", "role": "assistant", "extra": {}},
            },
        }
        response = self.requests.post(
            f"{self.base_url}/api/v1/memories/conversation-meta",
            json=payload,
            timeout=20,
        )
        response.raise_for_status()

    def _post_msg(self, group_id: str, group_name: str, index: int, role: str, content: str, create_time: str) -> int:
        sender = "User" if role == "user" else "Assistant"
        payload = {
            "message_id": f"chat_jsonl_{group_id}_{index}",
            "create_time": create_time,
            "sender": sender,
            "sender_name": sender,
            "type": "text",
            "content": content,
            "group_id": group_id,
            "group_name": group_name,
            "scene": self.scene,
            "role": role,
        }
        response = self.requests.post(
            f"{self.base_url}/api/v1/memories",
            params={"sync_mode": "false"},
            json=payload,
            timeout=90,
        )
        response.raise_for_status()
        return int(response.json().get("result", {}).get("count", 0))

    def _fetch_memories(self, group_id: str) -> dict[str, Any]:
        response = self.requests.get(
            f"{self.base_url}/api/v1/memories",
            params={"group_id": group_id, "limit": 500},
            timeout=30,
        )
        response.raise_for_status()
        return response.json()

    def _build_stream(self, conversation: dict[str, Any]) -> list[dict[str, Any]]:
        train_turns = conversation.get("train_turns", [])
        if self.ingest_mode == "user_only":
            return [
                {"role": "user", "content": turn["content"], "ts_ms": turn.get("timestamp_ms")}
                for turn in train_turns
                if turn.get("role") == "user"
            ]
        return [
            {"role": turn["role"], "content": turn["content"], "ts_ms": turn.get("timestamp_ms")}
            for turn in train_turns
        ]

    def write_conversation(self, conversation: dict[str, Any]) -> dict[str, Any]:
        run_prefix = safe_slug(str(getattr(self, "run_prefix", "") or "run"), "run")
        key_source = str(
            conversation.get("dataset_unique_id")
            or conversation.get("conversation_id")
            or conversation.get("row_index")
            or conversation.get("source_row_index")
            or "conversation"
        )
        group_id = (
            f"chatjsonl_ever_{run_prefix}_{safe_slug(self.model_name, 'model')}_{self.ingest_mode}_"
            f"{safe_slug(key_source, 'case')}_{int(time.time())}"
        )
        group_name = f"Chat JSONL {self.ingest_mode} {conversation.get('row_index', conversation.get('source_row_index', 0)):03d}"
        stream = self._build_stream(conversation)
        errors: list[str] = []
        trigger_count = 0
        write_events: list[dict[str, Any]] = []
        self._init_meta(group_id, group_name)
        fallback_base = datetime.now(timezone.utc)
        for index, item in enumerate(stream, start=1):
            create_time = parse_iso_from_ts_ms(item.get("ts_ms"), fallback_base)
            event = {
                "sequence": index,
                "role": item["role"],
                "content": item["content"],
                "create_time": create_time,
            }
            try:
                count = self._post_msg(group_id, group_name, index, item["role"], item["content"], create_time)
                trigger_count += count
                event["status"] = "ok"
                event["trigger_count"] = count
            except Exception as exc:  # noqa: BLE001
                errors.append(f"#{index}:{exc}")
                event["status"] = "error"
                event["error"] = str(exc)
            write_events.append(event)
            sleep_sec = float(getattr(self.args, "ever_post_sleep_sec", 0) or 0)
            if sleep_sec > 0:
                time.sleep(sleep_sec)
        return {
            "row_index": conversation.get("row_index", conversation.get("source_row_index")),
            "conversation_id": conversation.get("conversation_id"),
            "dataset_unique_id": conversation.get("dataset_unique_id"),
            "group_id": group_id,
            "input_message_count": len(stream),
            "post_error_count": len(errors),
            "post_errors": errors[:50],
            "extracted_trigger_count": trigger_count,
            "scene": self.scene,
            "write_events": write_events,
        }

    def capture_write_result(self, runtime_record: dict[str, Any]) -> dict[str, Any]:
        return {"stored_memory_snapshot": self._fetch_memories(runtime_record["group_id"])}

    def retrieve(self, runtime_record: dict[str, Any], request_payload: dict[str, Any]) -> dict[str, Any]:
        params = dict(request_payload)
        params.setdefault("group_id", runtime_record["group_id"])
        response = self.requests.get(f"{self.base_url}/api/v1/memories/search", params=params, timeout=30)
        response.raise_for_status()
        return response.json()

    def export_raw_storage(self, runtime_records: list[dict[str, Any]], output_dir: Path) -> Path:
        cases: list[dict[str, Any]] = []
        for runtime_record in runtime_records:
            raw_response = self._fetch_memories(runtime_record["group_id"])
            cases.append({**runtime_record, "raw_response": raw_response})

        path = output_dir / f"evermemos_raw_storage_{self.ingest_mode}_{safe_slug(self.model_name, 'model')}.json"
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
