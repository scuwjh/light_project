from __future__ import annotations

import json
from pathlib import Path

from src.data_prep.build_dataset import build_dataset_bundle


def test_build_dataset_bundle_returns_manifest_and_splits(tmp_path) -> None:
    input_path = tmp_path / "sample.jsonl"
    row = {
        "info": {"user_id": "u1", "pair_id": "p1", "unique_id": "u1-p1"},
        "conversation": [
            {"from_user": True, "text": "hello", "ts_ms": 1000, "is_del": False, "is_fold": False},
            {"from_user": True, "text": "again", "ts_ms": 1100, "is_del": False, "is_fold": False},
            {"from_user": False, "text": "hi", "ts_ms": 1200, "is_del": False, "is_fold": False},
            {"from_user": True, "text": "question", "ts_ms": 1300, "is_del": False, "is_fold": False},
        ],
    }
    input_path.write_text(json.dumps(row, ensure_ascii=False) + "\n", encoding="utf-8")

    bundle = build_dataset_bundle(input_path, seed=11, query_ratio=0.5)

    assert bundle["dataset_manifest"]["seed"] == 11
    assert len(bundle["conversation_splits"]["conversations"]) == 1
    conversation = bundle["conversation_splits"]["conversations"][0]
    assert conversation["split_mode"] == "adaptive_ratio"
    assert conversation["stats"]["turn_count"] == 3


def write_sample_dataset(input_path: Path) -> None:
    rows = [
        {
            "info": {"user_id": "u1", "pair_id": "p1", "unique_id": "u1-p1"},
            "conversation": [
                {
                    "from_user": True,
                    "text": "easy kept",
                    "ts_ms": 1000,
                    "is_easy": True,
                    "is_del": False,
                    "is_fold": False,
                },
                {
                    "from_user": False,
                    "text": "deleted kept when enabled",
                    "ts_ms": 1100,
                    "is_easy": True,
                    "is_del": True,
                    "is_fold": False,
                },
                {
                    "from_user": True,
                    "text": "folded kept when enabled",
                    "ts_ms": 1200,
                    "is_easy": True,
                    "is_del": False,
                    "is_fold": True,
                },
                {
                    "from_user": False,
                    "text": "non easy filtered out",
                    "ts_ms": 1300,
                    "is_easy": False,
                    "is_del": False,
                    "is_fold": False,
                },
            ],
        },
        {
            "info": {"user_id": "u2", "pair_id": "p2", "unique_id": "u2-p2"},
            "conversation": [
                {"from_user": True, "text": "hello", "ts_ms": 2000, "is_easy": False, "is_del": False, "is_fold": False},
                {"from_user": False, "text": "hi", "ts_ms": 2100, "is_easy": False, "is_del": False, "is_fold": False},
            ],
        },
        {
            "info": {"user_id": "u3", "pair_id": "p3", "unique_id": "u3-p3"},
            "conversation": [
                {"from_user": True, "text": "one", "ts_ms": 3000, "is_easy": False, "is_del": False, "is_fold": False},
                {"from_user": False, "text": "two", "ts_ms": 3100, "is_easy": False, "is_del": False, "is_fold": False},
            ],
        },
    ]
    input_path.write_text("\n".join(json.dumps(row, ensure_ascii=False) for row in rows) + "\n", encoding="utf-8")


def test_build_dataset_bundle_supports_max_users_and_filters(tmp_path) -> None:
    input_path = tmp_path / "sample.jsonl"
    write_sample_dataset(input_path)

    bundle = build_dataset_bundle(
        input_path,
        seed=7,
        query_ratio=0.3,
        max_users=2,
        include_deleted=False,
        include_folded=False,
        easy_only=False,
    )

    assert bundle["dataset_manifest"]["conversation_count"] == 2


def test_build_dataset_bundle_honors_deleted_folded_and_easy_filters(tmp_path) -> None:
    input_path = tmp_path / "sample.jsonl"
    write_sample_dataset(input_path)

    bundle = build_dataset_bundle(
        input_path,
        include_deleted=True,
        include_folded=True,
        easy_only=True,
    )

    turns = bundle["conversation_splits"]["conversations"][0]["turns"]

    assert all(turn["metadata"]["is_easy"] is True for turn in turns)
    assert any(turn["metadata"]["is_del"] is True for turn in turns)
    assert any(turn["metadata"]["is_fold"] is True for turn in turns)


def test_build_dataset_bundle_can_limit_messages_per_conversation(tmp_path) -> None:
    input_path = tmp_path / "sample.jsonl"
    write_sample_dataset(input_path)

    bundle = build_dataset_bundle(input_path, max_messages_per_conversation=2)

    assert bundle["conversation_splits"]["conversations"][0]["stats"]["message_count"] <= 2


def test_build_dataset_bundle_supports_chaiting_message_format(tmp_path) -> None:
    input_path = tmp_path / "chaiting.jsonl"
    row = {
        "user_id": "u100",
        "bot_id": "b200",
        "user_name": "Alice",
        "bot_name": "Marcus",
        "messages": [
            {
                "message_id": "m1",
                "content": "hello there",
                "content_type": 1,
                "send_time": 1000,
                "identify": "user",
                "gpt_type": 175,
            },
            {
                "message_id": "m2",
                "content": json.dumps(
                    {
                        "sourceUrl": "https://cdn.test/audio.mp3",
                        "content": "I am here to check in on you",
                        "textMsg": True,
                    },
                    ensure_ascii=False,
                ),
                "content_type": 4,
                "send_time": 1100,
                "identify": "bot",
                "gpt_type": 175,
            },
            {
                "message_id": "m3",
                "content": "how are you",
                "content_type": 1,
                "send_time": 1200,
                "identify": "user",
                "gpt_type": 175,
            },
        ],
    }
    input_path.write_text(json.dumps(row, ensure_ascii=False) + "\n", encoding="utf-8")

    bundle = build_dataset_bundle(input_path, seed=11, query_ratio=0.5)

    assert bundle["dataset_manifest"]["conversation_count"] == 1
    conversation = bundle["conversation_splits"]["conversations"][0]
    assert conversation["conversation_id"].startswith("conv_")
    assert conversation["stats"]["message_count"] == 3
    assert [turn["role"] for turn in conversation["turns"]] == ["user", "assistant", "user"]
    assert conversation["turns"][1]["content"] == "I am here to check in on you"


def test_build_dataset_bundle_unwraps_media_json_for_user_without_duplication(tmp_path) -> None:
    input_path = tmp_path / "chaiting_media.jsonl"
    row = {
        "user_id": "u101",
        "bot_id": "b201",
        "messages": [
            {
                "message_id": "m1",
                "content": json.dumps(
                    {
                        "soundPath": "/tmp/a.mp4",
                        "content": "Can you use the place?",
                    },
                    ensure_ascii=False,
                ),
                "content_type": 4,
                "send_time": 2000,
                "identify": "user",
                "gpt_type": 175,
            },
            {
                "message_id": "m2",
                "content": json.dumps(
                    {
                        "sourceUrl": "https://cdn.test/audio.mp3",
                        "content": "Sure, I can use the place.",
                        "textMsg": True,
                    },
                    ensure_ascii=False,
                ),
                "content_type": 4,
                "send_time": 2100,
                "identify": "bot",
                "gpt_type": 175,
            },
        ],
    }
    input_path.write_text(json.dumps(row, ensure_ascii=False) + "\n", encoding="utf-8")

    bundle = build_dataset_bundle(input_path, seed=11, query_ratio=0.5)

    turns = bundle["conversation_splits"]["conversations"][0]["turns"]
    assert len(turns) == 2
    assert turns[0]["content"] == "Can you use the place?"
    assert turns[1]["content"] == "Sure, I can use the place."
