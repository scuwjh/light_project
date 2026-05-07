import json


def _build_record(prompt: str, chosen: str, rejected: str, data_id: str) -> dict:
    return {
        "data_id": data_id,
        "chosen": chosen,
        "rejected": rejected,
        "conversations": [
            {
                "role": "user",
                "content": prompt,
                "chatml_prompt": (
                    f"<|im_start|>user\n{prompt}\n<|im_end|>\n"
                    "<|im_start|>assistant\n"
                ),
            }
        ],
    }


def test_mix_window_sources_dedup_prefers_ws101_and_tracks_manifest(tmp_path):
    from benchmark_core.prepare.mix_window_sources import build_mixed_dataset

    ws11_path = tmp_path / "sample.ws11.jsonl"
    ws101_path = tmp_path / "sample.ws101.jsonl"
    ws11_path.write_text(
        "\n".join(
            [
                json.dumps(_build_record("dup", "chosen-a", "rejected-a", "ws11_dup")),
                json.dumps(
                    _build_record("ws11 only", "chosen-b", "rejected-b", "ws11_only")
                ),
                json.dumps(
                    _build_record("ws11 extra", "chosen-c", "rejected-c", "ws11_extra")
                ),
            ]
        ),
        encoding="utf-8",
    )
    ws101_path.write_text(
        "\n".join(
            [
                json.dumps(
                    _build_record("dup", "chosen-a", "rejected-a", "ws101_dup")
                ),
                json.dumps(
                    _build_record(
                        "ws101 only", "chosen-d", "rejected-d", "ws101_only"
                    )
                ),
                json.dumps(
                    _build_record(
                        "ws101 extra", "chosen-e", "rejected-e", "ws101_extra"
                    )
                ),
            ]
        ),
        encoding="utf-8",
    )

    output_dir = tmp_path / "inputs"
    dataset_dir = build_mixed_dataset(
        source_a=ws11_path,
        source_b=ws101_path,
        source_a_name="ws11",
        source_b_name="ws101",
        output_dir=output_dir,
        request_count=4,
        ratio_a=1,
        ratio_b=1,
    )

    manifest = json.loads((dataset_dir / "manifest.json").read_text(encoding="utf-8"))
    rows = [
        json.loads(line)
        for line in (dataset_dir / "source_mix.jsonl")
        .read_text(encoding="utf-8")
        .splitlines()
    ]

    assert manifest["dataset_id"] == "ws11_ws101_r1_1_n4"
    assert manifest["dedup_stats"]["source_a_duplicates_removed"] == 1
    assert manifest["dedup_stats"]["source_b_duplicates_removed"] == 0
    assert manifest["actual_counts"] == {"ws11": 2, "ws101": 2}
    assert rows[0]["source_tag"] == "ws11"
    assert rows[1]["source_tag"] == "ws101"
    assert {row["data_id"] for row in rows} == {
        "ws11_only",
        "ws11_extra",
        "ws101_dup",
        "ws101_only",
    }


def test_mix_window_sources_supports_multiple_mix_targets(tmp_path):
    from benchmark_core.prepare.mix_window_sources import build_mixed_datasets

    ws11_path = tmp_path / "sample.ws11.jsonl"
    ws101_path = tmp_path / "sample.ws101.jsonl"
    ws11_path.write_text(
        "\n".join(
            json.dumps(
                _build_record(
                    f"ws11-{idx}", f"chosen-a-{idx}", f"rejected-a-{idx}", f"a_{idx}"
                )
            )
            for idx in range(10)
        ),
        encoding="utf-8",
    )
    ws101_path.write_text(
        "\n".join(
            json.dumps(
                _build_record(
                    f"ws101-{idx}",
                    f"chosen-b-{idx}",
                    f"rejected-b-{idx}",
                    f"b_{idx}",
                )
            )
            for idx in range(10)
        ),
        encoding="utf-8",
    )

    output_dir = tmp_path / "inputs"
    dataset_dirs = build_mixed_datasets(
        source_a=ws11_path,
        source_b=ws101_path,
        source_a_name="ws11",
        source_b_name="ws101",
        output_dir=output_dir,
        request_count=10,
        mixes=[(8, 2), (7, 3), (5, 5)],
    )

    names = [path.name for path in dataset_dirs]
    manifests = [
        json.loads((path / "manifest.json").read_text(encoding="utf-8"))
        for path in dataset_dirs
    ]

    assert names == [
        "ws11_ws101_r8_2_n10",
        "ws11_ws101_r7_3_n10",
        "ws11_ws101_r5_5_n10",
    ]
    assert [manifest["actual_counts"] for manifest in manifests] == [
        {"ws11": 8, "ws101": 2},
        {"ws11": 7, "ws101": 3},
        {"ws11": 5, "ws101": 5},
    ]


def test_mix_window_sources_accepts_system_only_records_with_chatml_prompt(tmp_path):
    from benchmark_core.prepare.mix_window_sources import build_mixed_dataset

    ws11_path = tmp_path / "sample.ws11.jsonl"
    ws101_path = tmp_path / "sample.ws101.jsonl"
    ws11_path.write_text(
        json.dumps(
            {
                "data_id": "ws11_001",
                "chosen": "chosen-a",
                "rejected": "rejected-a",
                "conversations": [
                    {
                        "role": "system",
                        "content": "system prompt",
                        "chatml_prompt": (
                            "<|im_start|>system\nsystem prompt\n<|im_end|>\n"
                            "<|im_start|>assistant\n"
                        ),
                    }
                ],
            }
        ),
        encoding="utf-8",
    )
    ws101_path.write_text(
        json.dumps(_build_record("hello", "chosen-b", "rejected-b", "ws101_001")),
        encoding="utf-8",
    )

    dataset_dir = build_mixed_dataset(
        source_a=ws11_path,
        source_b=ws101_path,
        source_a_name="ws11",
        source_b_name="ws101",
        output_dir=tmp_path / "inputs",
        request_count=2,
        ratio_a=1,
        ratio_b=1,
    )

    rows = [
        json.loads(line)
        for line in (dataset_dir / "source_mix.jsonl")
        .read_text(encoding="utf-8")
        .splitlines()
    ]

    assert rows[0]["prompt"].startswith("<|im_start|>system")


def test_mix_window_sources_keeps_same_content_with_different_prompt_windows(tmp_path):
    from benchmark_core.prepare.mix_window_sources import build_mixed_dataset

    ws11_path = tmp_path / "sample.ws11.jsonl"
    ws101_path = tmp_path / "sample.ws101.jsonl"
    ws11_path.write_text(
        json.dumps(
            {
                "data_id": "ws11_short",
                "chosen": "chosen-a",
                "rejected": "rejected-a",
                "conversations": [
                    {
                        "role": "user",
                        "content": "same content",
                        "chatml_prompt": (
                            "<|im_start|>user\nsame content\n<|im_end|>\n"
                            "<|im_start|>assistant\n"
                        ),
                    }
                ],
            }
        ),
        encoding="utf-8",
    )
    ws101_path.write_text(
        json.dumps(
            {
                "data_id": "ws101_long",
                "chosen": "chosen-a",
                "rejected": "rejected-a",
                "conversations": [
                    {
                        "role": "user",
                        "content": "same content",
                        "chatml_prompt": (
                            "<|im_start|>system\nhistory\n<|im_end|>\n"
                            "<|im_start|>user\nsame content\n<|im_end|>\n"
                            "<|im_start|>assistant\n"
                        ),
                    }
                ],
            }
        ),
        encoding="utf-8",
    )

    dataset_dir = build_mixed_dataset(
        source_a=ws11_path,
        source_b=ws101_path,
        source_a_name="ws11",
        source_b_name="ws101",
        output_dir=tmp_path / "inputs",
        request_count=2,
        ratio_a=1,
        ratio_b=1,
    )

    manifest = json.loads((dataset_dir / "manifest.json").read_text(encoding="utf-8"))
    rows = [
        json.loads(line)
        for line in (dataset_dir / "source_mix.jsonl")
        .read_text(encoding="utf-8")
        .splitlines()
    ]

    assert manifest["actual_counts"] == {"ws11": 1, "ws101": 1}
    assert rows[0]["data_id"] == "ws11_short"
    assert rows[1]["data_id"] == "ws101_long"
