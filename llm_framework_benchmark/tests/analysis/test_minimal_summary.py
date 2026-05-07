import json


def test_build_summary_from_results():
    from benchmark_core.analysis.minimal_summary import build_summary

    results = [
        {
            "success": True,
            "latency": 1.0,
            "ttft": 0.1,
            "prompt_tokens": 10,
            "completion_tokens": 20,
            "sent_at": "2026-03-13T12:00:00+00:00",
            "finished_at": "2026-03-13T12:00:01+00:00",
        },
        {
            "success": True,
            "latency": 2.0,
            "ttft": 0.2,
            "prompt_tokens": 12,
            "completion_tokens": 22,
            "sent_at": "2026-03-13T12:00:01+00:00",
            "finished_at": "2026-03-13T12:00:02+00:00",
        },
    ]

    summary = build_summary(results)

    assert summary["success_count"] == 2
    assert summary["request_count"] == 2
    assert summary["failure_count"] == 0
    assert summary["request_throughput"] == 1.0
    assert summary["token_throughput"] == 21.0


def test_build_summary_includes_gpu_summary(tmp_path):
    from benchmark_core.analysis.minimal_summary import build_summary

    gpu_metrics_path = tmp_path / "gpu_metrics.jsonl"
    gpu_metrics_path.write_text(
        "\n".join(
            [
                json.dumps(
                    {
                        "sampled_at": "2026-03-13T12:00:00+00:00",
                        "index": 0,
                        "uuid": "gpu-0",
                        "name": "GPU0",
                        "utilization_gpu": 10.0,
                        "utilization_memory": 20.0,
                        "memory_used_mb": 1000.0,
                        "memory_total_mb": 2000.0,
                    }
                ),
                json.dumps(
                    {
                        "sampled_at": "2026-03-13T12:00:01+00:00",
                        "index": 0,
                        "uuid": "gpu-0",
                        "name": "GPU0",
                        "utilization_gpu": 30.0,
                        "utilization_memory": 40.0,
                        "memory_used_mb": 1200.0,
                        "memory_total_mb": 2000.0,
                    }
                ),
            ]
        ),
        encoding="utf-8",
    )

    summary = build_summary(
        results=[
            {
                "success": True,
                "latency": 1.0,
                "ttft": 0.1,
                "completion_tokens": 20,
                "sent_at": "2026-03-13T12:00:00+00:00",
                "finished_at": "2026-03-13T12:00:01+00:00",
            }
        ],
        gpu_metrics_jsonl=gpu_metrics_path,
    )

    assert summary["gpu_summary"]["available"] is True
    assert summary["gpu_summary"]["overall"]["avg_gpu_utilization"] == 20.0
