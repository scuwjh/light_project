def test_plan_metadata_supports_fixed_concurrency_mode():
    from benchmark_core.plan.models import PlanMetadata, RequestProfile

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

    assert plan.mode == "fixed_concurrency"
    assert plan.schedule_config["concurrency"] == 16


def test_plan_metadata_supports_timeline_mode():
    from benchmark_core.plan.models import PlanMetadata, RequestProfile

    plan = PlanMetadata(
        plan_id="plan_timeline",
        plan_version="v1",
        created_at="2026-03-13T00:00:00Z",
        mode="timeline",
        schedule_config={"batch_size": 10, "interval_ms": 1000},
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

    assert plan.mode == "timeline"
    assert plan.schedule_config["interval_ms"] == 1000


def test_plan_metadata_allows_optional_dataset_and_request_file():
    from benchmark_core.plan.models import PlanMetadata, RequestProfile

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

    assert plan.request_file is None
    assert plan.dataset_id is None
