from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from src.data_prep.query_sampler import sample_query_turns
from src.data_prep.splitter import split_turns
from src.data_prep.turns import merge_consecutive_messages
from src.experiment_protocol.ids import (
    build_conversation_id,
    build_experiment_unit,
    build_turn_id,
)
from src.experiment_protocol.models import ConversationSplit, TurnRecord


DEFAULT_FRAMEWORKS = ("mem0", "evermemos", "memu")
DEFAULT_MODELS = ("gpt-4o-mini", "gpt-5-mini")
DEFAULT_INGEST_MODES = ("user_only", "pair_slice", "window_10")


def compact_text(text: str) -> str:
    return "\n".join(line.rstrip() for line in text.strip().splitlines()).strip()


def unwrap_message_text(raw: dict[str, Any]) -> str:
    if raw.get("text") is not None:
        return compact_text(str(raw.get("text") or ""))

    content = raw.get("content")
    if isinstance(content, str):
        stripped = content.strip()
        if stripped.startswith("{") and stripped.endswith("}"):
            try:
                payload = json.loads(stripped)
            except json.JSONDecodeError:
                return compact_text(stripped)
            nested_content = payload.get("content")
            if nested_content is not None:
                return compact_text(str(nested_content))
            return compact_text(stripped)
        return compact_text(stripped)
    return ""


def normalize_message(raw: dict[str, Any], idx: int) -> dict[str, Any] | None:
    text = unwrap_message_text(raw)
    if not text:
        return None
    role = "assistant"
    if raw.get("from_user") is True or str(raw.get("identify") or "").strip().lower() == "user":
        role = "user"
    return {
        "idx": idx,
        "role": role,
        "content": text,
        "ts_ms": raw.get("ts_ms", raw.get("send_time")),
        "is_easy": bool(raw.get("is_easy", False)),
        "is_del": bool(raw.get("is_del", False)),
        "is_fold": bool(raw.get("is_fold", False)),
    }


def build_turn_records(conversation_id: str, merged_turns: list[dict[str, Any]]) -> list[TurnRecord]:
    records: list[TurnRecord] = []
    for turn_index, turn in enumerate(merged_turns):
        records.append(
            TurnRecord(
                turn_id=build_turn_id(conversation_id, turn_index),
                turn_index=turn_index,
                role=turn["role"],
                content=turn["content"],
                start_message_index=turn.get("idx"),
                end_message_index=turn.get("end_idx"),
                timestamp_ms=turn.get("ts_ms"),
                end_timestamp_ms=turn.get("end_ts_ms"),
                metadata={
                    "is_easy": bool(turn.get("is_easy", False)),
                    "is_del": bool(turn.get("is_del", False)),
                    "is_fold": bool(turn.get("is_fold", False)),
                },
            )
        )
    return records


def list_experiment_units(
    frameworks: tuple[str, ...] = DEFAULT_FRAMEWORKS,
    models: tuple[str, ...] = DEFAULT_MODELS,
    ingest_modes: tuple[str, ...] = DEFAULT_INGEST_MODES,
) -> list[str]:
    return [
        build_experiment_unit(framework, model_name, ingest_mode)
        for framework in frameworks
        for model_name in models
        for ingest_mode in ingest_modes
    ]


def build_dataset_bundle(
    input_jsonl: Path,
    seed: int = 7,
    query_ratio: float = 0.3,
    max_users: int | None = None,
    max_messages_per_conversation: int | None = None,
    include_deleted: bool = False,
    include_folded: bool = False,
    easy_only: bool = False,
) -> dict[str, Any]:
    conversations: list[dict[str, Any]] = []
    selected_users: set[str] = set()
    with input_jsonl.open(encoding="utf-8") as handle:
        for row_index, line in enumerate(handle, start=1):
            payload = json.loads(line)
            info = payload.get("info") or {}
            if not info:
                info = {
                    "user_id": payload.get("user_id"),
                    "pair_id": payload.get("bot_id"),
                    "unique_id": f'{payload.get("user_id") or "unknown"}-{payload.get("bot_id") or row_index}',
                }
            user_id = str(info.get("user_id") or "")
            if max_users is not None and user_id and user_id not in selected_users and len(selected_users) >= max_users:
                continue
            normalized = []
            raw_messages = list(payload.get("conversation") or payload.get("messages") or [])
            if max_messages_per_conversation is not None:
                raw_messages = raw_messages[:max_messages_per_conversation]
            for message_index, raw_message in enumerate(raw_messages, start=1):
                message = normalize_message(raw_message, message_index)
                if message is None:
                    continue
                if not include_deleted and message["is_del"]:
                    continue
                if not include_folded and message["is_fold"]:
                    continue
                if easy_only and not message["is_easy"]:
                    continue
                normalized.append(message)
            if not normalized:
                continue

            conversation_key = str(info.get("unique_id") or info.get("pair_id") or row_index)
            conversation_id = build_conversation_id(str(info.get("user_id") or ""), conversation_key)
            turns = build_turn_records(conversation_id, merge_consecutive_messages(normalized))
            split_result = split_turns([turn.model_dump(mode="json") for turn in turns])
            query_result = sample_query_turns(split_result.retrieval_pool_turns, ratio=query_ratio, seed=seed)
            split_record = ConversationSplit(
                conversation_id=conversation_id,
                source_row_index=row_index,
                turns=turns,
                train_turns=[TurnRecord.model_validate(turn) for turn in split_result.train_turns],
                retrieval_pool_turns=[TurnRecord.model_validate(turn) for turn in split_result.retrieval_pool_turns],
                query_turns=[TurnRecord.model_validate(turn) for turn in query_result.query_turns],
                split_mode=split_result.split_mode,
                stats={
                    "message_count": len(normalized),
                    "turn_count": len(turns),
                    "train_turn_count": len(split_result.train_turns),
                    "retrieval_pool_turn_count": len(split_result.retrieval_pool_turns),
                    "query_turn_count": len(query_result.query_turns),
                },
            )
            conversations.append(split_record.model_dump(mode="json"))
            if user_id:
                selected_users.add(user_id)

    generated_at = datetime.now(timezone.utc).isoformat()
    return {
        "dataset_manifest": {
            "source_file": str(input_jsonl),
            "generated_at": generated_at,
            "rules_version": "memory_ingestion_v1",
            "seed": seed,
            "query_ratio": query_ratio,
            "max_users": max_users,
            "max_messages_per_conversation": max_messages_per_conversation,
            "include_deleted": include_deleted,
            "include_folded": include_folded,
            "easy_only": easy_only,
            "experiment_units": list_experiment_units(),
            "retrieval_strategies": [],
            "directory_version": "v1",
            "conversation_count": len(conversations),
        },
        "conversation_splits": {
            "generated_at": generated_at,
            "source_file": str(input_jsonl),
            "seed": seed,
            "query_ratio": query_ratio,
            "max_users": max_users,
            "max_messages_per_conversation": max_messages_per_conversation,
            "include_deleted": include_deleted,
            "include_folded": include_folded,
            "easy_only": easy_only,
            "conversations": conversations,
        },
    }
