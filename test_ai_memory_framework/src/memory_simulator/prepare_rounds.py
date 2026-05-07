from __future__ import annotations

from typing import Any

from src.fact_prompt_lab.renderer import render_official_messages
from src.memory_simulator.schema import SimulationCase, SimulationRound


def build_simulation_cases_from_prepared_bundle(
    bundle: dict[str, Any],
    *,
    max_cases: int | None = None,
    max_rounds: int | None = None,
    window_size: int = 10,
) -> list[SimulationCase]:
    cases: list[SimulationCase] = []
    for item in bundle.get("cases", []):
        conversation_id = str(item.get("conversation_id", "")).strip()
        if not conversation_id:
            continue
        rounds = _build_rounds(list(item.get("train_turns", [])), window_size=window_size, max_rounds=max_rounds)
        if not rounds:
            continue
        cases.append(
            SimulationCase(
                case_id=conversation_id,
                conversation_id=conversation_id,
                source_row_index=int(item.get("source_row_index", 0)),
                ingest_mode="window_10",
                rounds=rounds,
            )
        )
        if max_cases is not None and len(cases) >= max_cases:
            return cases
    return cases


def _build_rounds(
    train_turns: list[dict[str, Any]],
    *,
    window_size: int,
    max_rounds: int | None,
) -> list[SimulationRound]:
    normalized_turns = [
        {"role": str(turn.get("role", "")).strip(), "content": str(turn.get("content", ""))}
        for turn in train_turns
        if str(turn.get("role", "")).strip() and turn.get("content") is not None
    ]
    rounds: list[SimulationRound] = []
    for index in range(0, len(normalized_turns), window_size):
        messages = normalized_turns[index : index + window_size]
        if not messages:
            continue
        rounds.append(
            SimulationRound(
                round_index=len(rounds) + 1,
                messages=messages,
                input_text=render_official_messages(messages),
            )
        )
        if max_rounds is not None and len(rounds) >= max_rounds:
            break
    return rounds

