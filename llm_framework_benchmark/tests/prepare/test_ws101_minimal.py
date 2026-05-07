import json


def test_prepare_ws101_builds_fixed_concurrency_plan(tmp_path):
    from benchmark_core.prepare.ws101_minimal import build_minimal_plan

    source_jsonl = tmp_path / "sample.ws101.jsonl"
    source_jsonl.write_text(
        "\n".join(
            [
                json.dumps(
                    {
                        "conversations": [
                            {
                                "role": "user",
                                "chatml_prompt": (
                                    "<|im_start|>user\nhello 1\n<|im_end|>\n"
                                    "<|im_start|>assistant\n"
                                ),
                            }
                        ]
                    }
                ),
                json.dumps(
                    {
                        "conversations": [
                            {
                                "role": "user",
                                "chatml_prompt": (
                                    "<|im_start|>user\nhello 2\n<|im_end|>\n"
                                    "<|im_start|>assistant\n"
                                ),
                            }
                        ]
                    }
                ),
            ]
        ),
        encoding="utf-8",
    )

    output_dir = tmp_path / "inputs"
    plan_dir = build_minimal_plan(
        source_jsonl=source_jsonl,
        output_dir=output_dir,
        request_count=2,
        mode="fixed_concurrency",
    )

    plan_path = plan_dir / "plan.json"
    requests_path = plan_dir / "requests.jsonl"

    assert plan_path.exists()
    assert requests_path.exists()

    plan_data = json.loads(plan_path.read_text(encoding="utf-8"))
    assert plan_data["mode"] == "fixed_concurrency"
    assert plan_data["request_file"] == "requests.jsonl"
    assert plan_data["schedule_config"]["concurrency"] == 16
    assert "default" in plan_data["request_profiles"]

    request_lines = requests_path.read_text(encoding="utf-8").strip().splitlines()
    assert len(request_lines) == 2
    first_request = json.loads(request_lines[0])
    assert first_request["request_id"] == "req_000001"
    assert first_request["data_id"] == "data_000001"
    assert "scheduled_at" not in first_request


def test_prepare_ws101_builds_timeline_schedule(tmp_path):
    from benchmark_core.prepare.ws101_minimal import build_minimal_plan

    source_jsonl = tmp_path / "sample.ws101.jsonl"
    source_jsonl.write_text(
        "\n".join(
            [
                json.dumps(
                    {
                        "conversations": [
                            {
                                "role": "user",
                                "chatml_prompt": (
                                    f"<|im_start|>user\nhello {idx}\n<|im_end|>\n"
                                    "<|im_start|>assistant\n"
                                ),
                            }
                        ]
                    }
                )
                for idx in range(12)
            ]
        ),
        encoding="utf-8",
    )

    output_dir = tmp_path / "inputs"
    plan_dir = build_minimal_plan(
        source_jsonl=source_jsonl,
        output_dir=output_dir,
        request_count=12,
        mode="timeline",
    )

    requests_path = plan_dir / "requests.jsonl"
    request_lines = [
        json.loads(line)
        for line in requests_path.read_text(encoding="utf-8").strip().splitlines()
    ]

    plan_data = json.loads((plan_dir / "plan.json").read_text(encoding="utf-8"))

    assert plan_data["schedule_config"]["batch_size"] == 10
    assert plan_data["schedule_config"]["interval_ms"] == 1000
    assert all("scheduled_at" not in item for item in request_lines)


def test_prepare_ws101_supports_mixed_source_dataset_rows(tmp_path):
    from benchmark_core.prepare.ws101_minimal import build_minimal_plan

    dataset_dir = tmp_path / "mixed_source"
    dataset_dir.mkdir()
    source_jsonl = dataset_dir / "source_mix.jsonl"
    source_jsonl.write_text(
        "\n".join(
            [
                json.dumps(
                    {
                        "data_id": "ws11_001",
                        "source_tag": "ws11",
                        "prompt": (
                            "<|im_start|>user\nhello from mixed 1\n<|im_end|>\n"
                            "<|im_start|>assistant\n"
                        ),
                    }
                ),
                json.dumps(
                    {
                        "data_id": "ws101_002",
                        "source_tag": "ws101",
                        "prompt": (
                            "<|im_start|>user\nhello from mixed 2\n<|im_end|>\n"
                            "<|im_start|>assistant\n"
                        ),
                    }
                ),
            ]
        ),
        encoding="utf-8",
    )

    output_dir = tmp_path / "inputs"
    plan_dir = build_minimal_plan(
        source_jsonl=source_jsonl,
        output_dir=output_dir,
        request_count=2,
        mode="fixed_concurrency",
    )

    request_lines = [
        json.loads(line)
        for line in (plan_dir / "requests.jsonl")
        .read_text(encoding="utf-8")
        .strip()
        .splitlines()
    ]

    assert request_lines[0]["data_id"] == "ws11_001"
    assert request_lines[1]["data_id"] == "ws101_002"
    assert request_lines[0]["prompt"].startswith("<|im_start|>user")
    assert plan_dir.name == "mixed_source_fixed_concurrency_c16_2"


def test_prepare_ws101_accepts_system_only_record_with_chatml_prompt(tmp_path):
    from benchmark_core.prepare.ws101_minimal import build_minimal_plan

    source_jsonl = tmp_path / "sample.ws101.jsonl"
    source_jsonl.write_text(
        json.dumps(
            {
                "conversations": [
                    {
                        "role": "system",
                        "content": "system prompt",
                        "chatml_prompt": (
                            "<|im_start|>system\nsystem prompt\n<|im_end|>\n"
                            "<|im_start|>assistant\n"
                        ),
                    }
                ]
            }
        ),
        encoding="utf-8",
    )

    plan_dir = build_minimal_plan(
        source_jsonl=source_jsonl,
        output_dir=tmp_path / "inputs",
        request_count=1,
        mode="fixed_concurrency",
    )

    first_request = json.loads(
        (plan_dir / "requests.jsonl").read_text(encoding="utf-8").strip()
    )
    assert first_request["prompt"].startswith("<|im_start|>system")
