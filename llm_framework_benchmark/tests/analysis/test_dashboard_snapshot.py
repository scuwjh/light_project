import json
from pathlib import Path


def write_json(path: Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")


def test_normalize_model_name_strips_path_and_quant_suffix():
    from benchmark_core.analysis.dashboard_snapshot import normalize_model_name

    assert (
        normalize_model_name(
            "/data3/public/compressor_models/model_a_w8a8_fp8",
            "/data3/public/models/ignored_model_root",
        )
        == "model_a"
    )
    assert (
        normalize_model_name(
            "/data3/public/models/model_b",
            "/data3/public/models/ignored_model_root",
        )
        == "model_b"
    )
    assert (
        normalize_model_name(
            None,
            "/data3/public/compressor_models/model_c_w4a16_awq",
        )
        == "model_c"
    )


def test_build_dashboard_snapshot_aggregates_matrix_run_and_overview(tmp_path):
    outputs_dir = tmp_path / "outputs"

    matrix_dir = outputs_dir / "matrix_runs" / "matrix_20260318T010203Z"
    write_json(
        matrix_dir / "matrix.json",
        {
            "matrix_id": "20260318T010203Z",
            "started_at": "2026-03-18T01:02:03+00:00",
            "serve_list_file": "configs/serve/compressor_models_matrix.txt",
            "serve_files": [
                "configs/serve/compressor_fsft_w8a8_fp8_dp2.args",
                "configs/serve/compressor_fsft_w4a16_awq_tp2.args",
            ],
            "dataset_list_file": "configs/datasets/default_matrix.txt",
            "dataset_names": ["ws11_ws101_r7_3_n5000"],
            "plan_list_file": "configs/plans/default_matrix.txt",
            "plan_names": ["fixed_concurrency_c16"],
        },
    )
    write_json(
        matrix_dir / "summary.json",
        {
            "finished_at": "2026-03-18T01:30:00+00:00",
            "total_cases": 2,
            "success_cases": 1,
            "failed_cases": 1,
        },
    )
    (matrix_dir / "cases.jsonl").write_text(
        "\n".join(
            [
                json.dumps(
                    {
                        "recorded_at": "2026-03-18T01:30:00+00:00",
                        "serve_name": "compressor_fsft_w8a8_fp8_dp2",
                        "dataset_name": "ws11_ws101_r7_3_n5000",
                        "plan_name": "fixed_concurrency_c16",
                        "status": "success",
                        "stage": "completed",
                        "run_dir": str(outputs_dir / "run_id_good"),
                        "log_file": "/tmp/good.log",
                        "message": None,
                    },
                    ensure_ascii=False,
                ),
                json.dumps(
                    {
                        "recorded_at": "2026-03-18T01:31:00+00:00",
                        "serve_name": "compressor_fsft_w4a16_awq_tp2",
                        "dataset_name": "ws11_ws101_r7_3_n5000",
                        "plan_name": "fixed_concurrency_c16",
                        "status": "failed",
                        "stage": "serve_startup",
                        "run_dir": None,
                        "log_file": "/tmp/bad.log",
                        "message": "torch.OutOfMemoryError: CUDA out of memory",
                    },
                    ensure_ascii=False,
                ),
            ]
        )
        + "\n",
        encoding="utf-8",
    )

    run_dir = outputs_dir / "run_id_good"
    write_json(
        run_dir / "run.json",
        {
            "run_id": "run_id_good",
            "plan_id": "fixed_concurrency_c16",
            "dataset_id": "ws11_ws101_r7_3_n5000",
            "started_at": "2026-03-18T01:05:00+00:00",
            "finished_at": "2026-03-18T01:15:00+00:00",
            "server_base_url": "http://127.0.0.1:9131/v1",
            "model_info": [
                {
                    "id": "/data3/public/compressor_models/fsft..._w8a8_fp8",
                    "root": "/data3/public/compressor_models/fsft..._w8a8_fp8",
                }
            ],
            "mode": "fixed_concurrency",
            "output_files": {
                "run_json": str(run_dir / "run.json"),
                "results_jsonl": str(run_dir / "results.jsonl"),
                "summary_json": str(run_dir / "summary.json"),
                "errors_jsonl": str(run_dir / "errors.jsonl"),
                "gpu_metrics_jsonl": str(run_dir / "gpu_metrics.jsonl"),
                "responses_dir": str(run_dir / "responses"),
            },
            "server_config": {
                "serve_name": "compressor_fsft_w8a8_fp8_dp2",
                "dataset_name": "ws11_ws101_r7_3_n5000",
                "serve_file": "configs/serve/compressor_fsft_w8a8_fp8_dp2.args",
                "plan_name": "fixed_concurrency_c16",
                "vllm_version": "0.17.1",
                "log_file": "/tmp/good.log",
                "original_args": [
                    "--model",
                    "/data3/public/compressor_models/fsft..._w8a8_fp8",
                    "--max-model-len",
                    "8192",
                    "--data-parallel-size",
                    "2",
                ],
                "resolved_args": [
                    "--model",
                    "/data3/public/compressor_models/fsft..._w8a8_fp8",
                    "--max-model-len",
                    "8192",
                    "--data-parallel-size",
                    "2",
                ],
                "resolved_port": 9131,
            },
        },
    )
    write_json(
        run_dir / "analysis" / "summary.json",
        {
            "request_count": 5000,
            "success_count": 5000,
            "failure_count": 0,
            "avg_latency": 2.1,
            "p50_latency": 2.0,
            "p90_latency": 2.5,
            "p99_latency": 3.0,
            "request_throughput": 22.5,
            "token_throughput": 1500.0,
            "gpu_summary": {
                "available": True,
                "overall": {
                    "avg_gpu_utilization": 78.0,
                    "max_gpu_utilization": 99.0,
                    "avg_memory_utilization": 52.0,
                    "max_memory_utilization": 88.0,
                },
                "per_gpu": [
                    {"index": 0, "avg_gpu_utilization": 81.0},
                    {"index": 1, "avg_gpu_utilization": 75.0},
                ],
            },
        },
    )

    from benchmark_core.analysis.dashboard_snapshot import build_dashboard_snapshot

    snapshot = build_dashboard_snapshot(outputs_dir)

    assert snapshot["meta"]["matrix_count"] == 1
    assert snapshot["meta"]["run_count"] == 1
    assert snapshot["overview"]["recommended_case_id"] == (
        "compressor_fsft_w8a8_fp8_dp2::ws11_ws101_r7_3_n5000::fixed_concurrency_c16"
    )
    assert snapshot["overview"]["highest_risk_case_id"] == (
        "compressor_fsft_w4a16_awq_tp2::ws11_ws101_r7_3_n5000::fixed_concurrency_c16"
    )

    case_map = {case["case_id"]: case for case in snapshot["cases"]}
    good_case = case_map[
        "compressor_fsft_w8a8_fp8_dp2::ws11_ws101_r7_3_n5000::fixed_concurrency_c16"
    ]
    bad_case = case_map[
        "compressor_fsft_w4a16_awq_tp2::ws11_ws101_r7_3_n5000::fixed_concurrency_c16"
    ]

    assert good_case["parallel_mode"] == "dp2"
    assert good_case["quant_scheme"] == "w8a8_fp8"
    assert good_case["status"] == "success"
    assert good_case["success_rate"] == 1.0
    assert good_case["compare"]["request_mode"] == "fixed_concurrency"
    assert good_case["compare"]["concurrency"] == 16
    assert good_case["model_name"] == "fsft..."
    assert good_case["compare"]["model_name"] == "fsft..."
    assert good_case["compare"]["short_label"] == (
        "compressor_fsft_w8a8_fp8_dp2 | fixed_concurrency_c16"
    )
    assert "--data-parallel-size=2" in good_case["compare"]["full_label"]
    assert good_case["compare"]["server_args"]["data-parallel-size"] == "2"
    assert "balanced_gpu" in good_case["tags"]
    assert "recommended" in good_case["tags"]

    assert bad_case["status"] == "failed"
    assert "oom_risk" in bad_case["tags"]
    assert bad_case["failure_reason"] == "oom"

    assert snapshot["dimensions"]["parallel_modes"] == ["dp2", "tp2"]
    assert snapshot["compare"]["metrics"][0]["key"] == "request_throughput"
    assert snapshot["compare"]["filters"]["request_modes"] == ["fixed_concurrency"]
    assert snapshot["compare"]["filters"]["concurrency_values"] == [16]
    assert snapshot["compare"]["filters"]["model_names"] == ["fsft..."]
    assert snapshot["compare"]["filters"]["server_args"] == {
        "data-parallel-size": ["2"],
        "max-model-len": ["8192"],
    }
    assert snapshot["matrices"][0]["matrix_id"] == "20260318T010203Z"
    assert snapshot["runs"][0]["run_id"] == "run_id_good"


def test_build_dashboard_snapshot_supports_legacy_cases_without_dataset_name(
    tmp_path,
):
    outputs_dir = tmp_path / "outputs"
    matrix_dir = outputs_dir / "matrix_runs" / "matrix_20260313T133826Z"
    write_json(
        matrix_dir / "matrix.json",
        {
            "matrix_id": "20260313T133826Z",
            "started_at": "2026-03-13T13:38:26.265776+00:00",
            "serve_files": ["configs/serve/tp2.args"],
            "plan_names": ["ws101_fixed_concurrency_c4_256"],
        },
    )
    write_json(
        matrix_dir / "summary.json",
        {
            "finished_at": "2026-03-13T13:38:42.853765+00:00",
            "total_cases": 1,
            "success_cases": 0,
            "failed_cases": 1,
        },
    )
    (matrix_dir / "cases.jsonl").write_text(
        json.dumps(
            {
                "recorded_at": "2026-03-13T13:38:42.853765+00:00",
                "serve_name": "tp2",
                "plan_name": "ws101_fixed_concurrency_c4_256",
                "status": "failed",
                "stage": "serve_startup",
                "run_dir": None,
                "log_file": "/tmp/legacy.log",
                "message": "server startup failed",
            },
            ensure_ascii=False,
        )
        + "\n",
        encoding="utf-8",
    )

    from benchmark_core.analysis.dashboard_snapshot import build_dashboard_snapshot

    snapshot = build_dashboard_snapshot(outputs_dir)

    assert snapshot["cases"][0]["dataset_name"] == "ws101"
    assert snapshot["matrices"][0]["dataset_names"] == ["ws101"]
    assert snapshot["cases"][0]["case_id"] == (
        "tp2::ws101::ws101_fixed_concurrency_c4_256"
    )


def test_build_dashboard_snapshot_sorts_newest_matrix_first(tmp_path):
    outputs_dir = tmp_path / "outputs"
    older_dir = outputs_dir / "matrix_runs" / "matrix_20260313T133826Z"
    newer_dir = outputs_dir / "matrix_runs" / "matrix_20260317T054929Z"

    write_json(
        older_dir / "matrix.json",
        {
            "matrix_id": "20260313T133826Z",
            "started_at": "2026-03-13T13:38:26+00:00",
            "dataset_names": ["ws101"],
            "plan_names": ["ws101_fixed_concurrency_c4_256"],
        },
    )
    write_json(older_dir / "summary.json", {"total_cases": 1})
    (older_dir / "cases.jsonl").write_text("", encoding="utf-8")

    write_json(
        newer_dir / "matrix.json",
        {
            "matrix_id": "20260317T054929Z",
            "started_at": "2026-03-17T05:49:29+00:00",
            "dataset_names": ["ws11_ws101_r8_2_n5000"],
            "plan_names": ["fixed_concurrency_c64"],
        },
    )
    write_json(newer_dir / "summary.json", {"total_cases": 1})
    (newer_dir / "cases.jsonl").write_text("", encoding="utf-8")

    from benchmark_core.analysis.dashboard_snapshot import build_dashboard_snapshot

    snapshot = build_dashboard_snapshot(outputs_dir)

    assert [matrix["matrix_id"] for matrix in snapshot["matrices"]] == [
        "20260317T054929Z",
        "20260313T133826Z",
    ]


def test_build_dashboard_snapshot_builds_compare_filters_from_timeline_case(tmp_path):
    outputs_dir = tmp_path / "outputs"
    matrix_dir = outputs_dir / "matrix_runs" / "matrix_20260318T020304Z"
    write_json(
        matrix_dir / "matrix.json",
        {
            "matrix_id": "20260318T020304Z",
            "started_at": "2026-03-18T02:03:04+00:00",
            "dataset_names": ["ws11_ws101_r8_2_n1000"],
            "plan_names": ["timeline_b10_i1000"],
        },
    )
    write_json(
        matrix_dir / "summary.json",
        {"finished_at": "2026-03-18T02:30:00+00:00"},
    )
    (matrix_dir / "cases.jsonl").write_text(
        json.dumps(
            {
                "recorded_at": "2026-03-18T02:20:00+00:00",
                "serve_name": "compressor_fsft_w4a16_awq_pp2",
                "dataset_name": "ws11_ws101_r8_2_n1000",
                "plan_name": "timeline_b10_i1000",
                "status": "success",
                "stage": "completed",
                "run_dir": str(outputs_dir / "run_id_timeline"),
                "log_file": "/tmp/timeline.log",
                "message": None,
            },
            ensure_ascii=False,
        )
        + "\n",
        encoding="utf-8",
    )

    run_dir = outputs_dir / "run_id_timeline"
    write_json(
        run_dir / "run.json",
        {
            "run_id": "run_id_timeline",
            "plan_id": "timeline_b10_i1000",
            "dataset_id": "ws11_ws101_r8_2_n1000",
            "started_at": "2026-03-18T02:05:00+00:00",
            "finished_at": "2026-03-18T02:15:00+00:00",
            "mode": "timeline",
            "model_info": [{"id": "model_a", "root": "/tmp/model_a"}],
            "server_config": {
                "serve_name": "compressor_fsft_w4a16_awq_pp2",
                "dataset_name": "ws11_ws101_r8_2_n1000",
                "plan_name": "timeline_b10_i1000",
                "resolved_args": [
                    "--pipeline-parallel-size",
                    "2",
                    "--max-model-len",
                    "8192",
                ],
            },
            "output_files": {},
        },
    )
    write_json(
        run_dir / "analysis" / "summary.json",
        {
            "request_count": 1000,
            "success_count": 980,
            "failure_count": 20,
            "avg_latency": 3.2,
            "p50_latency": 2.9,
            "p90_latency": 4.4,
            "p99_latency": 5.1,
            "request_throughput": 10.5,
            "token_throughput": 800.0,
            "gpu_summary": {"available": False},
        },
    )

    from benchmark_core.analysis.dashboard_snapshot import build_dashboard_snapshot

    snapshot = build_dashboard_snapshot(outputs_dir)

    compare_case = snapshot["cases"][0]["compare"]
    assert compare_case["request_mode"] == "timeline"
    assert compare_case["concurrency"] == 10
    assert compare_case["model_name"] == "model_a"
    assert compare_case["plan_label"] == "timeline_b10_i1000"
    assert compare_case["server_args"]["pipeline-parallel-size"] == "2"
    assert snapshot["compare"]["filters"]["request_modes"] == ["timeline"]
    assert snapshot["compare"]["filters"]["concurrency_values"] == [10]
    assert snapshot["compare"]["filters"]["model_names"] == ["model_a"]
