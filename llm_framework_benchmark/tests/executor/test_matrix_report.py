import json


def test_matrix_report_records_case_and_summary(tmp_path):
    from benchmark_core.executor.matrix_report import (
        append_case_result,
        create_matrix_run,
        finalize_matrix_run,
    )

    matrix_dir = create_matrix_run(
        base_dir=tmp_path,
        serve_list_file="configs/serve/default_matrix.txt",
        serve_files=["configs/serve/tp2.args", "configs/serve/pp2.args"],
        dataset_list_file="configs/datasets/default_matrix.txt",
        dataset_names=["dataset_a", "dataset_b"],
        plan_list_file="configs/plans/default_matrix.txt",
        plan_names=["plan_a", "plan_b"],
    )

    append_case_result(
        matrix_dir=matrix_dir,
        case_result={
            "serve_name": "tp2",
            "dataset_name": "dataset_a",
            "plan_name": "plan_a",
            "status": "failed",
            "stage": "serve_startup",
            "message": "oom",
        },
    )
    append_case_result(
        matrix_dir=matrix_dir,
        case_result={
            "serve_name": "pp2",
            "dataset_name": "dataset_a",
            "plan_name": "plan_a",
            "status": "success",
            "stage": "completed",
            "run_dir": "outputs/run_id_001",
        },
    )

    summary = finalize_matrix_run(matrix_dir)
    matrix_data = json.loads((matrix_dir / "matrix.json").read_text(encoding="utf-8"))
    summary_data = json.loads((matrix_dir / "summary.json").read_text(encoding="utf-8"))
    case_lines = (matrix_dir / "cases.jsonl").read_text(encoding="utf-8").splitlines()

    assert matrix_data["serve_list_file"] == "configs/serve/default_matrix.txt"
    assert summary["total_cases"] == 2
    assert summary["success_cases"] == 1
    assert summary["failed_cases"] == 1
    assert summary_data["failed_cases"] == 1
    assert len(case_lines) == 2
