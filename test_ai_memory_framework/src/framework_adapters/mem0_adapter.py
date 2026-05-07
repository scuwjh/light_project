from __future__ import annotations

import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import requests

from src.experiment_protocol.io import write_json
from src.framework_adapters.base import BaseBenchmarkAdapter


MEM0_MAIN_LLM_CONFIG = {
    "temperature": 1.0,
    "max_tokens": 8192,
    "top_p": 0.95,
    "presence_penalty": 1.5,
}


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


class Mem0Adapter(BaseBenchmarkAdapter):
    def __init__(
        self,
        args: Any,
        env_map: dict[str, str],
        model_name: str,
        ingest_mode: str,
        source_file: str | None = None,
        requests_module: Any = requests,
    ) -> None:
        super().__init__(framework="mem0", model_name=model_name, ingest_mode=ingest_mode)
        self.args = args
        self.env_map = env_map
        self.source_file = source_file
        self.requests = requests_module
        self._configured = False

    @property
    def base_url(self) -> str:
        explicit = getattr(self.args, "mem0_api_base", None)
        if explicit:
            return str(explicit).rstrip("/")
        port = int(getattr(self.args, "mem0_api_port", 8000))
        return f"http://localhost:{port}"

    def build_config(self) -> dict[str, Any]:
        llm_key = self.env_map.get("LLM_API_KEY", "")
        llm_base = self.env_map.get("LLM_BASE_URL", "")
        emb_key = self.env_map.get("VECTORIZE_API_KEY", "")
        emb_base = self.env_map.get("VECTORIZE_BASE_URL", "")
        missing_items: list[str] = []
        if not llm_key:
            missing_items.append("LLM_API_KEY")
        if not llm_base:
            missing_items.append("LLM_BASE_URL")
        if not emb_key:
            missing_items.append("VECTORIZE_API_KEY")
        if not emb_base:
            missing_items.append("VECTORIZE_BASE_URL")
        if missing_items:
            raise RuntimeError(f"缺少配置，无法初始化 Mem0: {', '.join(missing_items)}")
        config = {
            "version": "v1.1",
            "vector_store": {
                "provider": "pgvector",
                "config": {
                    "host": self.args.mem0_pg_host,
                    "port": self.args.mem0_pg_port,
                    "dbname": self.args.mem0_pg_dbname,
                    "user": self.args.mem0_pg_user,
                    "password": self.args.mem0_pg_password,
                    "collection_name": self.args.mem0_collection_name,
                    "embedding_model_dims": getattr(self.args, "mem0_embedding_dims", 1024),
                },
            },
            "llm": {
                "provider": "openai",
                "config": {
                    "model": getattr(self.args, "mem0_llm_model", None) or self.model_name,
                    "api_key": llm_key,
                    "openai_base_url": llm_base,
                    **MEM0_MAIN_LLM_CONFIG,
                },
            },
            "embedder": {
                "provider": "dashscope",
                "config": {
                    "model": self.args.mem0_embedding_model,
                    "api_key": emb_key,
                    "base_url": emb_base,
                    "request_timeout": getattr(self.args, "mem0_embedding_timeout_sec", 30),
                    "embedding_dims": getattr(self.args, "mem0_embedding_dims", 1024),
                },
            },
            "reranker": {
                "provider": "llm_reranker",
                "config": {
                    "provider": "openai",
                    "model": self.args.mem0_reranker_model,
                    "api_key": llm_key,
                    "top_k": self.args.mem0_reranker_top_k,
                    "temperature": 0.0,
                    "max_tokens": self.args.mem0_reranker_max_tokens,
                },
            },
        }
        fact_prompt = getattr(self.args, "mem0_fact_prompt", None)
        update_prompt = getattr(self.args, "mem0_update_prompt", None)
        enable_thinking = getattr(self.args, "mem0_enable_thinking", None)
        if fact_prompt:
            config["custom_fact_extraction_prompt"] = fact_prompt
        if update_prompt:
            config["custom_update_memory_prompt"] = update_prompt
        if enable_thinking is not None:
            config["llm"]["config"]["enable_thinking"] = bool(enable_thinking)
        return config

    def check_ready(self) -> None:
        response = self.requests.get(f"{self.base_url}/health", timeout=5)
        response.raise_for_status()

    def prepare_write(self) -> None:
        self._ensure_configured()

    def _ensure_configured(self) -> None:
        if self._configured:
            return
        response = self.requests.post(f"{self.base_url}/configure", json=self.build_config(), timeout=20)
        response.raise_for_status()
        self._configured = True

    def _build_payloads(self, conversation: dict[str, Any]) -> list[list[dict[str, str]]]:
        train_turns = conversation.get("train_turns", [])
        if self.ingest_mode == "user_only":
            return [
                [{"role": "user", "content": turn["content"]}]
                for turn in train_turns
                if turn.get("role") == "user"
            ]
        if self.ingest_mode == "window_10":
            payloads: list[list[dict[str, str]]] = []
            current_window: list[dict[str, str]] = []
            for turn in train_turns:
                current_window.append({"role": turn["role"], "content": turn["content"]})
                if len(current_window) == 10:
                    payloads.append(current_window)
                    current_window = []
            if current_window:
                payloads.append(current_window)
            return payloads

        payloads = []
        pending_user: dict[str, Any] | None = None
        for turn in train_turns:
            if turn.get("role") == "user":
                pending_user = turn
                continue
            if pending_user is None or turn.get("role") != "assistant":
                continue
            payloads.append(
                [
                    {"role": "user", "content": pending_user["content"]},
                    {"role": "assistant", "content": turn["content"]},
                ]
            )
            pending_user = None
        return payloads

    def _build_runtime_user_id(self, conversation: dict[str, Any]) -> str:
        run_prefix = safe_slug(str(getattr(self, "run_prefix", "") or "run"), "run")
        key_source = str(
            conversation.get("dataset_unique_id")
            or conversation.get("conversation_id")
            or conversation.get("row_index")
            or conversation.get("source_row_index")
            or "conversation"
        )
        return (
            f"chatjsonl_mem0_{run_prefix}_{safe_slug(self.model_name, 'model')}_{self.ingest_mode}_"
            f"{safe_slug(key_source, 'case')}_{int(time.time())}"
        )

    def write_conversation(self, conversation: dict[str, Any]) -> dict[str, Any]:
        self._ensure_configured()
        payloads = self._build_payloads(conversation)
        runtime_user_id = self._build_runtime_user_id(conversation)
        errors: list[str] = []
        added_count = 0
        write_events: list[dict[str, Any]] = []
        for index, payload in enumerate(payloads, start=1):
            event = {
                "sequence": index,
                "messages": payload,
            }
            try:
                response = self.requests.post(
                    f"{self.base_url}/memories",
                    json={
                        "messages": payload,
                        "user_id": runtime_user_id,
                        "metadata": {
                            "conversation_id": conversation.get("conversation_id"),
                            "source_row_index": conversation.get("source_row_index"),
                        },
                    },
                    timeout=90,
                )
                response.raise_for_status()
                event["response"] = response.json()
                event["status"] = "ok"
                added_count += 1
            except Exception as exc:  # noqa: BLE001
                errors.append(f"#{index}:{exc}")
                event["status"] = "error"
                event["error"] = str(exc)
            write_events.append(event)
        return {
            "row_index": conversation.get("row_index", conversation.get("source_row_index")),
            "conversation_id": conversation.get("conversation_id"),
            "dataset_unique_id": conversation.get("dataset_unique_id"),
            "runtime_user_id": runtime_user_id,
            "input_count": len(payloads),
            "added_count": added_count,
            "error_count": len(errors),
            "errors": errors[:50],
            "write_events": write_events,
        }

    def capture_write_result(self, runtime_record: dict[str, Any]) -> dict[str, Any]:
        self._ensure_configured()
        try:
            response = self.requests.get(
                f"{self.base_url}/memories",
                params={"user_id": runtime_record["runtime_user_id"]},
                timeout=30,
            )
            response.raise_for_status()
            rows = response.json().get("results", response.json())
            return {"stored_memory_snapshot": rows, "stored_memory_snapshot_status": "ok"}
        except Exception as exc:  # noqa: BLE001
            return {
                "stored_memory_snapshot": [],
                "stored_memory_snapshot_status": "error",
                "post_error_count": 1,
                "post_errors": [f"capture_write_result:{type(exc).__name__}:{exc}"],
            }

    def retrieve(self, runtime_record: dict[str, Any], request_payload: dict[str, Any]) -> dict[str, Any]:
        self._ensure_configured()
        payload = dict(request_payload)
        payload.setdefault("user_id", runtime_record["runtime_user_id"])
        response = self.requests.post(f"{self.base_url}/search", json=payload, timeout=30)
        response.raise_for_status()
        return response.json()

    def export_raw_storage(self, runtime_records: list[dict[str, Any]], output_dir: Path) -> Path:
        self._ensure_configured()
        cases: list[dict[str, Any]] = []
        for runtime_record in runtime_records:
            runtime_user_id = runtime_record.get("runtime_user_id")
            if not runtime_user_id:
                cases.append({**runtime_record, "rows": [], "storage_export_error": "missing runtime_user_id"})
                continue
            try:
                response = self.requests.get(
                    f"{self.base_url}/memories",
                    params={"user_id": runtime_user_id},
                    timeout=30,
                )
                response.raise_for_status()
                rows = response.json().get("results", response.json())
                cases.append({**runtime_record, "rows": rows})
            except Exception as exc:  # noqa: BLE001
                cases.append({**runtime_record, "rows": [], "storage_export_error": f"{type(exc).__name__}:{exc}"})

        path = output_dir / f"mem0_raw_storage_{self.ingest_mode}_{safe_slug(self.model_name, 'model')}.json"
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
