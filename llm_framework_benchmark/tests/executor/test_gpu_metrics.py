import json


def test_aggregate_gpu_metrics_builds_overall_and_per_gpu_summary():
    from benchmark_core.executor.gpu_metrics import aggregate_gpu_metrics

    records = [
        {
            "sampled_at": "2026-03-13T12:00:00+00:00",
            "index": 0,
            "uuid": "gpu-0",
            "name": "GPU0",
            "utilization_gpu": 10.0,
            "utilization_memory": 20.0,
            "memory_used_mb": 1000.0,
            "memory_total_mb": 2000.0,
        },
        {
            "sampled_at": "2026-03-13T12:00:01+00:00",
            "index": 0,
            "uuid": "gpu-0",
            "name": "GPU0",
            "utilization_gpu": 30.0,
            "utilization_memory": 40.0,
            "memory_used_mb": 1200.0,
            "memory_total_mb": 2000.0,
        },
        {
            "sampled_at": "2026-03-13T12:00:00+00:00",
            "index": 1,
            "uuid": "gpu-1",
            "name": "GPU1",
            "utilization_gpu": 50.0,
            "utilization_memory": 60.0,
            "memory_used_mb": 1500.0,
            "memory_total_mb": 3000.0,
        },
    ]

    summary = aggregate_gpu_metrics(records)

    assert summary["available"] is True
    assert summary["sample_count"] == 3
    assert summary["overall"]["max_gpu_utilization"] == 50.0
    assert summary["overall"]["avg_gpu_utilization"] == 30.0
    assert summary["per_gpu"][0]["avg_memory_utilization"] == 30.0
    assert summary["per_gpu"][1]["max_memory_used_mb"] == 1500.0


def test_load_gpu_metrics_jsonl_reads_records(tmp_path):
    from benchmark_core.executor.gpu_metrics import load_gpu_metrics_jsonl

    path = tmp_path / "gpu_metrics.jsonl"
    path.write_text(
        "\n".join(
            [
                json.dumps({"index": 0, "uuid": "gpu-0"}),
                json.dumps({"index": 1, "uuid": "gpu-1"}),
            ]
        ),
        encoding="utf-8",
    )

    records = load_gpu_metrics_jsonl(path)

    assert len(records) == 2
    assert records[1]["uuid"] == "gpu-1"
