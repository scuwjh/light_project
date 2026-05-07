import json


def test_request_jsonl_round_trip(tmp_path):
    from benchmark_core.plan.io import read_requests_jsonl, write_requests_jsonl
    from benchmark_core.plan.models import PlannedRequest

    path = tmp_path / "requests.jsonl"
    requests = [
        PlannedRequest(
            request_id="req_001",
            profile_id="default",
            data_id="data_001",
            prompt="hello",
        )
    ]

    write_requests_jsonl(path, requests)
    loaded = list(read_requests_jsonl(path))

    assert loaded[0].request_id == "req_001"
    assert loaded[0].profile_id == "default"
    assert loaded[0].prompt == "hello"


def test_dataset_jsonl_can_be_loaded_as_planned_requests(tmp_path):
    from benchmark_core.plan.io import read_dataset_jsonl

    path = tmp_path / "source_mix.jsonl"
    path.write_text(
        "\n".join(
            [
                json.dumps(
                    {
                        "data_id": "row_001",
                        "prompt": "<|im_start|>user\nhello 1\n<|im_end|>\n",
                    }
                ),
                json.dumps(
                    {
                        "data_id": "row_002",
                        "prompt": "<|im_start|>user\nhello 2\n<|im_end|>\n",
                    }
                ),
            ]
        ),
        encoding="utf-8",
    )

    loaded = list(read_dataset_jsonl(path))

    assert loaded[0].request_id == "req_000001"
    assert loaded[0].profile_id == "default"
    assert loaded[1].data_id == "row_002"


def test_plan_json_round_trip(tmp_path):
    from benchmark_core.plan.io import load_plan_json, write_plan_json
    from benchmark_core.plan.models import PlanMetadata, RequestProfile

    path = tmp_path / "plan.json"
    plan = PlanMetadata(
        plan_id="plan_minimal",
        plan_version="v1",
        created_at="2026-03-13T00:00:00Z",
        mode="fixed_concurrency",
        schedule_config={"concurrency": 16},
        request_profiles={
            "default": RequestProfile(
                max_tokens=64,
                temperature=1.0,
                top_p=0.9,
                top_k=50,
                min_p=0.05,
                repetition_penalty=1.0,
                stop=["<|im_end|>"],
                stream=False,
                skip_special_tokens=False,
            )
        },
    )

    write_plan_json(path, plan)
    loaded = load_plan_json(path)

    assert loaded.plan_id == "plan_minimal"
    assert "default" in loaded.request_profiles
    assert loaded.request_file is None
    assert loaded.schedule_config["concurrency"] == 16


def test_plan_json_round_trip_with_optional_fields(tmp_path):
    from benchmark_core.plan.io import load_plan_json, write_plan_json
    from benchmark_core.plan.models import PlanMetadata, RequestProfile

    path = tmp_path / "plan.json"
    plan = PlanMetadata(
        plan_id="fixed_concurrency_c16",
        plan_version="v1",
        created_at="2026-03-14T00:00:00Z",
        mode="fixed_concurrency",
        request_file=None,
        dataset_id=None,
        schedule_config={"concurrency": 16},
        request_profiles={
            "default": RequestProfile(
                max_tokens=64,
                temperature=1.0,
                top_p=0.9,
                top_k=50,
                min_p=0.05,
                repetition_penalty=1.0,
                stop=["<|im_end|>"],
                stream=False,
                skip_special_tokens=False,
            )
        },
    )

    write_plan_json(path, plan)
    plan_data = json.loads(path.read_text(encoding="utf-8"))
    loaded = load_plan_json(path)

    assert "request_file" not in plan_data
    assert "dataset_id" not in plan_data
    assert loaded.request_file is None
    assert loaded.dataset_id is None
