import json


def test_build_fixed_concurrency_plan_writes_only_plan_json(tmp_path):
    from benchmark_core.prepare.plan_templates import build_plan_template

    plan_dir = build_plan_template(
        output_dir=tmp_path / "inputs",
        plan_id="fixed_concurrency_c8",
        mode="fixed_concurrency",
        fixed_concurrency=8,
    )

    plan_path = plan_dir / "plan.json"
    plan_data = json.loads(plan_path.read_text(encoding="utf-8"))

    assert plan_path.exists()
    assert not (plan_dir / "requests.jsonl").exists()
    assert plan_data["plan_id"] == "fixed_concurrency_c8"
    assert "request_file" not in plan_data
    assert "dataset_id" not in plan_data
    assert plan_data["schedule_config"]["concurrency"] == 8


def test_build_timeline_plan_writes_only_plan_json(tmp_path):
    from benchmark_core.prepare.plan_templates import build_plan_template

    plan_dir = build_plan_template(
        output_dir=tmp_path / "inputs",
        plan_id="timeline_10_per_1000ms",
        mode="timeline",
        timeline_batch_size=10,
        timeline_batch_interval_ms=1000,
    )

    plan_data = json.loads((plan_dir / "plan.json").read_text(encoding="utf-8"))

    assert plan_data["plan_id"] == "timeline_10_per_1000ms"
    assert plan_data["schedule_config"] == {"batch_size": 10, "interval_ms": 1000}
