import json
from pathlib import Path

import pytest
from aiohttp.test_utils import TestClient, TestServer


def write_json(path: Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")


def create_sample_outputs(outputs_dir: Path) -> None:
    matrix_dir = outputs_dir / "matrix_runs" / "matrix_20260318T010203Z"
    write_json(
        matrix_dir / "matrix.json",
        {
            "matrix_id": "20260318T010203Z",
            "started_at": "2026-03-18T01:02:03+00:00",
            "serve_list_file": "configs/serve/compressor_models_matrix.txt",
            "serve_files": ["configs/serve/compressor_fsft_w8a8_fp8_dp2.args"],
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
            "total_cases": 1,
            "success_cases": 1,
            "failed_cases": 0,
        },
    )
    (matrix_dir / "cases.jsonl").write_text(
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
            "model_info": [
                {
                    "id": "/data3/public/compressor_models/fsft..._w8a8_fp8",
                    "root": "/data3/public/compressor_models/fsft..._w8a8_fp8",
                }
            ],
            "server_config": {
                "serve_name": "compressor_fsft_w8a8_fp8_dp2",
                "dataset_name": "ws11_ws101_r7_3_n5000",
                "serve_file": "configs/serve/compressor_fsft_w8a8_fp8_dp2.args",
                "plan_name": "fixed_concurrency_c16",
                "vllm_version": "0.17.1",
                "resolved_args": ["--data-parallel-size", "2"],
            },
            "output_files": {
                "run_json": str(run_dir / "run.json"),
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
                "overall": {"avg_gpu_utilization": 78.0},
                "per_gpu": [
                    {"index": 0, "avg_gpu_utilization": 81.0},
                    {"index": 1, "avg_gpu_utilization": 75.0},
                ],
            },
        },
    )


@pytest.mark.asyncio
async def test_dashboard_api_exposes_snapshot_matrix_and_run(tmp_path):
    outputs_dir = tmp_path / "outputs"
    create_sample_outputs(outputs_dir)

    from dashboard_api.main import create_app

    app = create_app(outputs_dir=outputs_dir)
    server = TestServer(app)
    client = TestClient(server)
    await client.start_server()
    try:
        snapshot_response = await client.get("/api/snapshot")
        assert snapshot_response.status == 200
        snapshot_payload = await snapshot_response.json()
        assert snapshot_payload["overview"]["recommended_case_id"]

        matrices_response = await client.get("/api/matrices")
        assert matrices_response.status == 200
        matrices_payload = await matrices_response.json()
        assert matrices_payload["items"][0]["matrix_id"] == "20260318T010203Z"

        matrix_response = await client.get("/api/matrix/20260318T010203Z")
        assert matrix_response.status == 200
        matrix_payload = await matrix_response.json()
        assert matrix_payload["matrix"]["matrix_id"] == "20260318T010203Z"
        assert len(matrix_payload["cases"]) == 1

        run_response = await client.get("/api/run/run_id_good")
        assert run_response.status == 200
        run_payload = await run_response.json()
        assert run_payload["run"]["run_id"] == "run_id_good"
        assert run_payload["run"]["parallel_mode"] == "dp2"

        rescan_response = await client.post("/api/rescan")
        assert rescan_response.status == 200
        rescan_payload = await rescan_response.json()
        assert rescan_payload["snapshot"]["meta"]["run_count"] == 1
    finally:
        await client.close()


@pytest.mark.asyncio
async def test_dashboard_snapshot_prefers_existing_snapshot_file(tmp_path):
    outputs_dir = tmp_path / "outputs"
    create_sample_outputs(outputs_dir)
    snapshot_path = outputs_dir / "dashboard_data" / "latest_snapshot.json"
    snapshot_path.parent.mkdir(parents=True, exist_ok=True)
    snapshot_path.write_text(
        json.dumps(
            {
                "meta": {
                    "generated_at": "2026-03-18T02:00:00+00:00",
                    "outputs_dir": str(outputs_dir),
                    "matrix_count": 99,
                    "run_count": 77,
                    "schema_version": "dashboard_snapshot_v1",
                },
                "overview": {
                    "recommended_case_id": None,
                    "highest_risk_case_id": None,
                },
                "matrices": [],
                "cases": [],
                "runs": [],
                "dimensions": {
                    "parallel_modes": [],
                    "quant_schemes": [],
                    "dataset_names": [],
                    "plan_names": [],
                    "serve_names": [],
                },
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    from dashboard_api.main import create_app

    app = create_app(outputs_dir=outputs_dir, snapshot_path=snapshot_path)
    server = TestServer(app)
    client = TestClient(server)
    await client.start_server()
    try:
        snapshot_response = await client.get("/api/snapshot")
        assert snapshot_response.status == 200
        snapshot_payload = await snapshot_response.json()
        assert snapshot_payload["meta"]["run_count"] == 77

        rescan_response = await client.post("/api/rescan")
        assert rescan_response.status == 200
        rescan_payload = await rescan_response.json()
        assert rescan_payload["snapshot"]["meta"]["run_count"] == 1
    finally:
        await client.close()
