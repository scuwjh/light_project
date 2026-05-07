import json


def test_run_artifacts_writer_creates_run_directory(tmp_path):
    from benchmark_core.executor.artifacts import RunArtifactsWriter
    from benchmark_core.executor.models import RunMetadata

    writer = RunArtifactsWriter(base_dir=tmp_path, run_id="run_001")
    metadata = RunMetadata(
        run_id="run_001",
        plan_id="plan_001",
        plan_version="v1",
        dataset_id="ws101",
        started_at="2026-03-13T00:00:00Z",
        finished_at=None,
        server_base_url="http://127.0.0.1:9090/v1",
        model_info=[],
        mode="fixed_concurrency",
        output_files={},
        tags={},
        server_config={"port": 9090},
    )

    writer.initialize(metadata)

    run_dir = tmp_path / "run_id_run_001"
    assert run_dir.exists()
    assert (run_dir / "run.json").exists()
    assert (run_dir / "responses").exists()
    assert (run_dir / "gpu_metrics.jsonl").exists()


def test_run_artifacts_writer_writes_results_and_summary(tmp_path):
    from benchmark_core.executor.artifacts import RunArtifactsWriter
    from benchmark_core.executor.models import (
        RequestResult,
        RunMetadata,
        SummaryMetrics,
    )

    writer = RunArtifactsWriter(base_dir=tmp_path, run_id="run_001")
    metadata = RunMetadata(
        run_id="run_001",
        plan_id="plan_001",
        plan_version="v1",
        dataset_id="ws101",
        started_at="2026-03-13T00:00:00Z",
        finished_at=None,
        server_base_url="http://127.0.0.1:9090/v1",
        model_info=[],
        mode="fixed_concurrency",
        output_files={},
        tags={},
        server_config={
            "port": 9090,
            "extra_args": ["--max-num-seqs", "32"],
        },
    )
    writer.initialize(metadata)

    writer.append_result(
        RequestResult(
            request_id="req_001",
            data_id="data_001",
            profile_id="default",
            scheduled_at=0,
            sent_at="2026-03-13T00:00:01Z",
            finished_at="2026-03-13T00:00:02Z",
            latency=1.0,
            ttft=0.1,
            status_code=200,
            success=True,
            error_type=None,
            error_message=None,
            prompt_tokens=10,
            completion_tokens=20,
            response_ref=None,
            output_text="hello world",
            raw_response={
                "id": "cmpl-001",
                "choices": [{"text": "hello world"}],
            },
        )
    )
    writer.write_summary(
        SummaryMetrics(
            request_count=1,
            success_count=1,
            failure_count=0,
            avg_latency=1.0,
            p50_latency=1.0,
            p90_latency=1.0,
            p99_latency=1.0,
            avg_ttft=0.1,
            p50_ttft=0.1,
            p90_ttft=0.1,
            p99_ttft=0.1,
            request_throughput=1.0,
            token_throughput=20.0,
            gpu_summary={"available": True, "sample_count": 1},
        )
    )

    results_path = tmp_path / "run_id_run_001" / "results.jsonl"
    summary_path = tmp_path / "run_id_run_001" / "summary.json"
    run_path = tmp_path / "run_id_run_001" / "run.json"
    response_path = tmp_path / "run_id_run_001" / "responses" / "req_001.json"

    assert results_path.exists()
    assert summary_path.exists()
    assert response_path.exists()

    result_data = json.loads(results_path.read_text(encoding="utf-8").strip())
    summary_data = json.loads(summary_path.read_text(encoding="utf-8"))
    run_data = json.loads(run_path.read_text(encoding="utf-8"))
    response_data = json.loads(response_path.read_text(encoding="utf-8"))

    assert result_data["request_id"] == "req_001"
    assert result_data["output_text"] == "hello world"
    assert result_data["response_ref"] == "responses/req_001.json"
    assert summary_data["request_count"] == 1
    assert summary_data["gpu_summary"]["sample_count"] == 1
    assert run_data["server_config"]["extra_args"] == ["--max-num-seqs", "32"]
    assert run_data["output_files"]["responses_dir"].endswith("/responses")
    assert run_data["output_files"]["gpu_metrics_jsonl"].endswith("/gpu_metrics.jsonl")
    assert response_data["choices"][0]["text"] == "hello world"
