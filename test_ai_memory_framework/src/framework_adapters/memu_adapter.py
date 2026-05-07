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


def format_created_at(ts_ms: float | None, fallback: datetime) -> str:
    timestamp = fallback
    if ts_ms is not None:
        timestamp = datetime.fromtimestamp(float(ts_ms) / 1000, tz=timezone.utc)
    return timestamp.strftime("%Y-%m-%d %H:%M:%S")


class MemUAdapter(BaseBenchmarkAdapter):
    def __init__(
        self,
        args: Any,
        model_name: str,
        ingest_mode: str,
        source_file: str | None = None,
        requests_module: Any = requests,
    ) -> None:
        super().__init__(framework="memu", model_name=model_name, ingest_mode=ingest_mode)
        self.args = args
        self.source_file = source_file
        self.requests = requests_module

    @property
    def base_url(self) -> str:
        explicit = getattr(self.args, "memu_api_base", None)
        if explicit:
            return str(explicit).rstrip("/")
        port = int(getattr(self.args, "memu_api_port", 18100))
        return f"http://localhost:{port}"

    def check_ready(self) -> None:
        response = self.requests.get(f"{self.base_url}/", timeout=5)
        response.raise_for_status()

    @property
    def poll_interval_sec(self) -> float:
        return float(getattr(self.args, "memu_poll_interval_sec", 1) or 1)

    @property
    def task_timeout_sec(self) -> float:
        return float(getattr(self.args, "memu_task_timeout_sec", 120) or 120)

    @property
    def task_timeout_per_message_sec(self) -> float:
        return float(getattr(self.args, "memu_task_timeout_per_message_sec", 3) or 3)

    @property
    def message_batch_size(self) -> int:
        value = int(getattr(self.args, "memu_message_batch_size", 20) or 20)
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
        user_id = (
            f"chatjsonl_memu_{run_prefix}_{safe_slug(self.model_name, 'model')}_{self.ingest_mode}_"
            f"{safe_slug(key_source, 'case')}"
        )
        return user_id, ""

    def _submit_memorize(self, runtime_user_id: str, runtime_agent_id: str, messages: list[dict[str, Any]]) -> dict[str, Any]:
        payload = {
            "conversation": messages,
            "user_id": runtime_user_id,
            "agent_id": runtime_agent_id,
        }
        response = self.requests.post(f"{self.base_url}/memorize", json=payload, timeout=30)
        response.raise_for_status()
        return response.json()

    def _split_batches(self, messages: list[dict[str, Any]]) -> list[list[dict[str, Any]]]:
        batch_size = self.message_batch_size
        return [messages[index : index + batch_size] for index in range(0, len(messages), batch_size)] or [[]]

    def _resolve_timeout_sec(self, message_count: int) -> float:
        adaptive_timeout = message_count * self.task_timeout_per_message_sec
        return max(self.task_timeout_sec, adaptive_timeout)

    def _fetch_task_status(self, task_id: str) -> dict[str, Any]:
        response = self.requests.get(f"{self.base_url}/memorize/status/{task_id}", timeout=15)
        response.raise_for_status()
        return response.json()

    def _wait_task(self, task_id: str, message_count: int) -> dict[str, Any]:
        timeout_sec = self._resolve_timeout_sec(message_count)
        poll_interval = self.poll_interval_sec
        deadline = time.monotonic() + timeout_sec
        while time.monotonic() <= deadline:
            payload = self._fetch_task_status(task_id)
            status = str(payload.get("result", {}).get("status", "")).upper()
            if status in {"COMPLETED", "FAILED", "TERMINATED", "CANCELED"}:
                return payload
            if poll_interval > 0:
                time.sleep(poll_interval)
        payload = self._fetch_task_status(task_id)
        status = str(payload.get("result", {}).get("status", "")).upper()
        if status in {"COMPLETED", "FAILED", "TERMINATED", "CANCELED"}:
            return payload
        raise TimeoutError(f"MemU memorize task timeout: {task_id}")

    def _list_categories(self, runtime_user_id: str, runtime_agent_id: str) -> dict[str, Any]:
        payload = {"user_id": runtime_user_id}
        if runtime_agent_id:
            payload["agent_id"] = runtime_agent_id
        response = self.requests.post(f"{self.base_url}/categories", json=payload, timeout=30)
        response.raise_for_status()
        return response.json()

    def write_conversation(self, conversation: dict[str, Any]) -> dict[str, Any]:
        runtime_user_id, runtime_agent_id = self._build_runtime_ids(conversation)
        stream = self._build_stream(conversation)
        fallback_base = datetime.now(timezone.utc)
        messages = [
            {
                "role": item["role"],
                "content": {"text": item["content"]},
                "created_at": format_created_at(item.get("ts_ms"), fallback_base),
            }
            for item in stream
        ]
        batches = self._split_batches(messages)
        errors: list[str] = []
        write_events: list[dict[str, Any]] = []
        memorize_tasks: list[dict[str, Any]] = []
        last_task: dict[str, Any] = {}
        for batch_index, batch_messages in enumerate(batches, start=1):
            submit_payload = self._submit_memorize(runtime_user_id, runtime_agent_id, batch_messages)
            task_id = str(submit_payload.get("result", {}).get("task_id", "")).strip()
            if not task_id:
                raise RuntimeError("MemU memorize response missing task_id")
            status_payload = self._wait_task(task_id, len(batch_messages))
            final_status = str(status_payload.get("result", {}).get("status", "")).upper()
            task_record = {
                "batch_index": batch_index,
                "batch_count": len(batches),
                "task_id": task_id,
                "submit_response": submit_payload,
                "status_response": status_payload,
                "final_status": final_status or "UNKNOWN",
            }
            if final_status != "COMPLETED":
                errors.append(f"batch_{batch_index}_task_status={final_status or 'UNKNOWN'}")
            memorize_tasks.append(task_record)
            write_events.append(
                {
                    "batch_index": batch_index,
                    "batch_count": len(batches),
                    "message_count": len(batch_messages),
                    "messages": batch_messages,
                    "submit_response": submit_payload,
                    "status_response": status_payload,
                }
            )
            last_task = task_record
        return {
            "row_index": conversation.get("row_index", conversation.get("source_row_index")),
            "conversation_id": conversation.get("conversation_id"),
            "dataset_unique_id": conversation.get("dataset_unique_id"),
            "runtime_user_id": runtime_user_id,
            "runtime_agent_id": runtime_agent_id,
            "input_message_count": len(stream),
            "batch_count": len(batches),
            "error_count": len(errors),
            "errors": errors,
            "memorize_task": last_task,
            "memorize_tasks": memorize_tasks,
            "write_events": write_events,
        }

    def capture_write_result(self, runtime_record: dict[str, Any]) -> dict[str, Any]:
        categories_payload = self._list_categories(
            runtime_record["runtime_user_id"],
            runtime_record.get("runtime_agent_id", ""),
        )
        return {
            "stored_memory_snapshot": {
                "task": runtime_record.get("memorize_task", {}),
                "tasks": runtime_record.get("memorize_tasks", []),
                "categories": categories_payload.get("result", {}).get("categories", []),
            }
        }

    def retrieve(self, runtime_record: dict[str, Any], request_payload: dict[str, Any]) -> dict[str, Any]:
        payload = {
            "query": request_payload["query"],
            "user_id": runtime_record["runtime_user_id"],
        }
        runtime_agent_id = runtime_record.get("runtime_agent_id", "")
        if runtime_agent_id:
            payload["agent_id"] = runtime_agent_id
        response = self.requests.post(f"{self.base_url}/retrieve", json=payload, timeout=60)
        response.raise_for_status()
        raw_payload = response.json()
        result = raw_payload.get("result", {})
        flattened: list[dict[str, Any]] = []
        for category in result.get("categories", []) or []:
            if isinstance(category, dict):
                flattened.append(
                    {
                        **category,
                        "memory_type": "category",
                        "title": category.get("name") or "category",
                        "content": category.get("summary") or category.get("description") or "",
                    }
                )
        for item in result.get("items", []) or []:
            if isinstance(item, dict):
                flattened.append(
                    {
                        **item,
                        "memory_type": "item",
                        "title": item.get("name") or item.get("category_name") or "item",
                        "content": item.get("content") or item.get("memory") or item.get("text") or "",
                    }
                )
        for resource in result.get("resources", []) or []:
            if isinstance(resource, dict):
                flattened.append(
                    {
                        **resource,
                        "memory_type": "resource",
                        "title": resource.get("resource_url") or resource.get("name") or "resource",
                        "content": resource.get("content") or resource.get("caption") or resource.get("text") or "",
                    }
                )
        return {
            "results": flattened,
            "request_scope": {
                "user_id": runtime_record["runtime_user_id"],
                "agent_id": runtime_agent_id,
            },
            "raw_response": raw_payload,
        }

    def export_raw_storage(self, runtime_records: list[dict[str, Any]], output_dir: Path) -> Path:
        cases: list[dict[str, Any]] = []
        for runtime_record in runtime_records:
            categories_payload = self._list_categories(
                runtime_record["runtime_user_id"],
                runtime_record.get("runtime_agent_id", ""),
            )
            cases.append({**runtime_record, "category_snapshot": categories_payload.get("result", {})})

        path = output_dir / f"memu_raw_storage_{self.ingest_mode}_{safe_slug(self.model_name, 'model')}.json"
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
