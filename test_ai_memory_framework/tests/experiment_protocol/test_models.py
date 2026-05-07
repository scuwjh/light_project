from __future__ import annotations

from src.experiment_protocol.models import ConversationSplit, TurnRecord, WriteRunRecord


def test_protocol_models_can_be_instantiated() -> None:
    turn = TurnRecord(turn_id="turn-1", turn_index=0, role="user", content="hello")
    split = ConversationSplit(
        conversation_id="conv-1",
        source_row_index=1,
        turns=[turn],
        train_turns=[turn],
        retrieval_pool_turns=[],
        query_turns=[],
        split_mode="adaptive_ratio",
        stats={"turn_count": 1},
    )
    run = WriteRunRecord(
        experiment_unit="mem0__gpt-4o-mini__user_only",
        framework="mem0",
        model_name="gpt-4o-mini",
        ingest_mode="user_only",
        dataset_manifest_path="dataset_manifest.json",
        conversation_count=1,
        raw_storage_path="outputs/raw.json",
        errors=[],
    )

    assert split.turns[0].role == "user"
    assert run.experiment_unit == "mem0__gpt-4o-mini__user_only"
