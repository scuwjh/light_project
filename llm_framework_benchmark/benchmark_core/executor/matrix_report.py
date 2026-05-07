import json
from datetime import datetime, timezone
from pathlib import Path


def create_matrix_run(
    base_dir: str | Path,
    serve_list_file: str,
    serve_files: list[str],
    dataset_list_file: str,
    dataset_names: list[str],
    plan_list_file: str,
    plan_names: list[str],
) -> Path:
    matrix_root = Path(base_dir) / "matrix_runs"
    matrix_root.mkdir(parents=True, exist_ok=True)
    matrix_id = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    matrix_dir = matrix_root / f"matrix_{matrix_id}"
    matrix_dir.mkdir(parents=True, exist_ok=True)

    metadata = {
        "matrix_id": matrix_id,
        "started_at": datetime.now(timezone.utc).isoformat(),
        "serve_list_file": serve_list_file,
        "serve_files": serve_files,
        "dataset_list_file": dataset_list_file,
        "dataset_names": dataset_names,
        "plan_list_file": plan_list_file,
        "plan_names": plan_names,
    }
    (matrix_dir / "matrix.json").write_text(
        json.dumps(metadata, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    (matrix_dir / "cases.jsonl").write_text("", encoding="utf-8")
    return matrix_dir


def append_case_result(matrix_dir: str | Path, case_result: dict) -> None:
    cases_path = Path(matrix_dir) / "cases.jsonl"
    with cases_path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(case_result, ensure_ascii=False) + "\n")


def finalize_matrix_run(matrix_dir: str | Path) -> dict:
    matrix_path = Path(matrix_dir)
    cases_path = matrix_path / "cases.jsonl"
    case_results = []
    with cases_path.open("r", encoding="utf-8") as handle:
        for line in handle:
            line = line.strip()
            if not line:
                continue
            case_results.append(json.loads(line))

    summary = {
        "finished_at": datetime.now(timezone.utc).isoformat(),
        "total_cases": len(case_results),
        "success_cases": sum(
            1 for case_result in case_results if case_result["status"] == "success"
        ),
        "failed_cases": sum(
            1 for case_result in case_results if case_result["status"] != "success"
        ),
    }
    (matrix_path / "summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    return summary
