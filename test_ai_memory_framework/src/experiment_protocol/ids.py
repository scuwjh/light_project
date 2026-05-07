from __future__ import annotations

import hashlib


def _short_sha1(raw: str) -> str:
    return hashlib.sha1(raw.encode("utf-8")).hexdigest()[:16]


def build_conversation_id(dataset_user_id: str, dataset_pair_id: str) -> str:
    return f"conv_{_short_sha1(f'{dataset_user_id}|{dataset_pair_id}')}"


def build_turn_id(conversation_id: str, turn_index: int) -> str:
    return f"turn_{_short_sha1(f'{conversation_id}|{turn_index}')}"


def build_query_id(conversation_id: str, strategy_id: str, turn_index: int, role: str) -> str:
    return f"query_{_short_sha1(f'{conversation_id}|{strategy_id}|{turn_index}|{role}')}"


def build_experiment_unit(framework: str, model_name: str, ingest_mode: str) -> str:
    return f"{framework}__{model_name}__{ingest_mode}"
