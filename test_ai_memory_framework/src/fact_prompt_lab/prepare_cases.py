from __future__ import annotations

from typing import Any

from src.fact_prompt_lab.renderer import render_official_messages
from src.fact_prompt_lab.schema import FactCase


SUPPORTED_INGEST_MODES = {"pair_slice", "window_10"}


def build_fact_cases_from_prepared_bundle(
    bundle: dict[str, Any],
    *,
    ingest_mode: str = "pair_slice",
    max_cases: int | None = None,
) -> list[FactCase]:
    if ingest_mode not in SUPPORTED_INGEST_MODES:
        raise ValueError(f"unsupported ingest_mode: {ingest_mode}")

    fact_cases: list[FactCase] = []
    for case in bundle.get("cases", []):
        conversation_id = str(case.get("conversation_id", "")).strip()
        if not conversation_id:
            continue
        train_turns = list(case.get("train_turns", []))
        chunks = _build_chunks(train_turns, ingest_mode=ingest_mode)
        for chunk_index, messages in enumerate(chunks, start=1):
            fact_cases.append(
                FactCase(
                    case_id=f"{conversation_id}__chunk_{chunk_index:03d}",
                    conversation_id=conversation_id,
                    source_row_index=int(case.get("source_row_index", 0)),
                    ingest_mode=ingest_mode,
                    chunk_index=chunk_index,
                    messages=messages,
                    input_text=render_official_messages(messages),
                )
            )
            if max_cases is not None and len(fact_cases) >= max_cases:
                return fact_cases
    return fact_cases


def _build_chunks(train_turns: list[dict[str, Any]], *, ingest_mode: str) -> list[list[dict[str, str]]]:
    normalized_turns = [
        {"role": str(turn.get("role", "")).strip(), "content": str(turn.get("content", ""))}
        for turn in train_turns
        if str(turn.get("role", "")).strip() and turn.get("content") is not None
    ]
    if ingest_mode == "window_10":
        return [normalized_turns[index : index + 10] for index in range(0, len(normalized_turns), 10) if normalized_turns[index : index + 10]]

    payloads: list[list[dict[str, str]]] = []
    pending_user: dict[str, str] | None = None
    for turn in normalized_turns:
        if turn["role"] == "user":
            pending_user = turn
            continue
        if turn["role"] != "assistant" or pending_user is None:
            continue
        payloads.append([pending_user, turn])
        pending_user = None
    return payloads
