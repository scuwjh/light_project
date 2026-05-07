import argparse
import json
import re
from datetime import datetime, timezone
from pathlib import Path

MODEL_QUANT_SUFFIX_PATTERNS = (
    re.compile(r"_w\d+a\d+_[a-z0-9]+$", re.IGNORECASE),
    re.compile(r"_(?:fp8|int8|awq)$", re.IGNORECASE),
)


def load_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def load_jsonl(path: Path) -> list[dict]:
    records = []
    if not path.exists():
        return records
    with path.open(encoding="utf-8") as handle:
        for line in handle:
            line = line.strip()
            if not line:
                continue
            records.append(json.loads(line))
    return records


def infer_parallel_mode(serve_name: str) -> str:
    for suffix in ("single", "dp2", "tp2", "pp2"):
        if serve_name.endswith(f"_{suffix}"):
            return suffix
    return "unknown"


def infer_quant_scheme(serve_name: str) -> str:
    for marker in ("w4a16_awq", "w8a8_fp8", "w8a8_int8"):
        if marker in serve_name:
            return marker
    return "unknown"


def infer_dataset_name_from_plan(plan_name: str) -> str | None:
    if not plan_name:
        return None
    for marker in ("_fixed_concurrency", "_timeline"):
        if marker in plan_name:
            candidate = plan_name.split(marker, 1)[0]
            return candidate or None
    return None


def resolve_run_id_from_record(
    record: dict, run_map: dict[str, dict] | None = None
) -> str | None:
    run_dir = record.get("run_dir")
    if not run_dir:
        return None
    run_id = Path(run_dir).name
    if run_map and run_id in run_map:
        return run_id
    if run_id.startswith("run_id_"):
        normalized = run_id.replace("run_id_", "", 1)
        if run_map and normalized in run_map:
            return normalized
    return run_id


def resolve_dataset_name(
    record: dict, run_map: dict[str, dict], matrix_json: dict | None = None
) -> str:
    dataset_name = record.get("dataset_name")
    if dataset_name:
        return dataset_name

    run_id = resolve_run_id_from_record(record, run_map)
    if run_id and run_id in run_map:
        resolved = run_map[run_id].get("dataset_name")
        if resolved:
            return resolved

    if matrix_json is not None:
        matrix_dataset_names = matrix_json.get("dataset_names") or []
        if len(matrix_dataset_names) == 1:
            return matrix_dataset_names[0]

    inferred = infer_dataset_name_from_plan(record.get("plan_name", ""))
    if inferred:
        return inferred
    return "unknown"


def parse_cli_args(args: list[str] | None) -> dict[str, str]:
    if not args:
        return {}

    ignored_keys = {"model", "host", "port"}
    parsed: dict[str, str] = {}
    index = 0
    while index < len(args):
        token = args[index]
        if not isinstance(token, str) or not token.startswith("--"):
            index += 1
            continue

        key = token[2:]
        if key in ignored_keys:
            if index + 1 < len(args) and not str(args[index + 1]).startswith("--"):
                index += 2
                continue
            index += 1
            continue
        value = "true"
        if index + 1 < len(args) and not str(args[index + 1]).startswith("--"):
            value = str(args[index + 1])
            index += 1
        parsed[key] = value
        index += 1
    return parsed


def infer_request_mode(plan_name: str, run_mode: str | None = None) -> str:
    if run_mode in {"fixed_concurrency", "timeline"}:
        return run_mode
    if "timeline" in plan_name:
        return "timeline"
    if "fixed_concurrency" in plan_name:
        return "fixed_concurrency"
    return "unknown"


def infer_concurrency(plan_name: str, request_mode: str) -> int | None:
    if request_mode == "fixed_concurrency":
        match = re.search(r"(?:^|_)c(\d+)(?:_|$)", plan_name)
        return int(match.group(1)) if match else None
    if request_mode == "timeline":
        match = re.search(r"(?:^|_)b(\d+)(?:_|$)", plan_name)
        return int(match.group(1)) if match else None
    return None


def build_server_args_label(server_args: dict[str, str]) -> str:
    if not server_args:
        return "server_args=unknown"
    segments = [f"--{key}={value}" for key, value in sorted(server_args.items())]
    return ", ".join(segments)


def strip_model_quant_suffix(model_name: str) -> str:
    normalized_name = model_name
    while normalized_name:
        updated_name = normalized_name
        for pattern in MODEL_QUANT_SUFFIX_PATTERNS:
            updated_name = pattern.sub("", updated_name)
        if updated_name == normalized_name:
            break
        normalized_name = updated_name
    return normalized_name or model_name or "unknown"


def normalize_model_name(model_identifier: str | None, model_root: str | None) -> str:
    raw_value = model_identifier or model_root or "unknown"
    model_name = Path(str(raw_value)).name or str(raw_value)
    return strip_model_quant_suffix(model_name)


def build_compare_entry(
    *,
    serve_name: str,
    dataset_name: str,
    plan_name: str,
    model_name: str,
    latest_run: dict | None,
) -> dict:
    run_mode = latest_run.get("request_mode") if latest_run else None
    request_mode = infer_request_mode(plan_name, run_mode)
    concurrency = infer_concurrency(plan_name, request_mode)
    server_args = latest_run.get("resolved_server_args", {}) if latest_run else {}
    short_label = f"{serve_name} | {plan_name}"
    full_label = " | ".join(
        [
            f"serve={serve_name}",
            f"model={model_name}",
            f"dataset={dataset_name}",
            f"plan={plan_name}",
            f"mode={request_mode}",
            (
                f"concurrency={concurrency}"
                if concurrency is not None
                else "concurrency=unknown"
            ),
            build_server_args_label(server_args),
        ]
    )
    return {
        "request_mode": request_mode,
        "concurrency": concurrency,
        "model_name": model_name,
        "short_label": short_label,
        "full_label": full_label,
        "plan_label": plan_name,
        "server_args": server_args,
        "filters": {
            "dataset_name": dataset_name,
            "plan_name": plan_name,
            "serve_name": serve_name,
            "model_name": model_name,
            "request_mode": request_mode,
            "concurrency": concurrency,
            "parallel_mode": infer_parallel_mode(serve_name),
            "quant_scheme": infer_quant_scheme(serve_name),
        },
    }


def build_compare_filters(cases: list[dict]) -> dict:
    server_args: dict[str, set[str]] = {}
    model_names = sorted(
        {
            case["model_name"]
            for case in cases
            if case.get("model_name") and case["model_name"] != "unknown"
        }
    )
    for case in cases:
        for key, value in (case.get("compare", {}).get("server_args") or {}).items():
            server_args.setdefault(key, set()).add(str(value))

    return {
        "dataset_names": sorted({case["dataset_name"] for case in cases}),
        "model_names": model_names,
        "plan_names": sorted({case["plan_name"] for case in cases}),
        "serve_names": sorted({case["serve_name"] for case in cases}),
        "parallel_modes": sorted({case["parallel_mode"] for case in cases}),
        "quant_schemes": sorted({case["quant_scheme"] for case in cases}),
        "request_modes": sorted(
            {
                case.get("compare", {}).get("request_mode", "unknown")
                for case in cases
            }
        ),
        "concurrency_values": sorted(
            {
                int(case["compare"]["concurrency"])
                for case in cases
                if case.get("compare", {}).get("concurrency") is not None
            }
        ),
        "server_args": {
            key: sorted(values)
            for key, values in sorted(server_args.items())
        },
    }


def build_compare_metrics() -> list[dict[str, object]]:
    return [
        {
            "key": "request_throughput",
            "label": "吞吐量",
            "unit": "req/s",
            "higher_is_better": True,
        },
        {
            "key": "avg_latency",
            "label": "推理 Avg",
            "unit": "s",
            "higher_is_better": False,
        },
        {
            "key": "p50_latency",
            "label": "推理 P50",
            "unit": "s",
            "higher_is_better": False,
        },
        {
            "key": "p90_latency",
            "label": "推理 P90",
            "unit": "s",
            "higher_is_better": False,
        },
        {
            "key": "p99_latency",
            "label": "推理 P99",
            "unit": "s",
            "higher_is_better": False,
        },
        {
            "key": "success_rate",
            "label": "成功率",
            "unit": "%",
            "higher_is_better": True,
        },
    ]


def classify_failure_reason(message: str | None) -> str | None:
    if not message:
        return None
    lowered = message.lower()
    if "outofmemory" in lowered or "cuda out of memory" in lowered:
        return "oom"
    if "timed out" in lowered:
        return "timeout"
    return "unknown"


def infer_gpu_balance(gpu_summary: dict | None) -> float | None:
    if not gpu_summary or not gpu_summary.get("available"):
        return None
    per_gpu = gpu_summary.get("per_gpu") or []
    active_utils = [
        float(gpu.get("avg_gpu_utilization", 0.0))
        for gpu in per_gpu
        if float(gpu.get("avg_gpu_utilization", 0.0)) > 1.0
    ]
    if not active_utils:
        return None
    if len(active_utils) == 1:
        return 0.0
    return round(min(active_utils) / max(active_utils), 6)


def build_run_entry(run_dir: Path) -> dict | None:
    run_json_path = run_dir / "run.json"
    analysis_path = run_dir / "analysis" / "summary.json"
    if not run_json_path.exists() or not analysis_path.exists():
        return None

    run_json = load_json(run_json_path)
    analysis = load_json(analysis_path)
    server_config = run_json.get("server_config", {})
    serve_name = server_config.get("serve_name", "unknown")
    dataset_name = server_config.get("dataset_name") or run_json.get(
        "dataset_id", "unknown"
    )
    plan_name = server_config.get("plan_name") or run_json.get("plan_id", "unknown")
    case_id = f"{serve_name}::{dataset_name}::{plan_name}"
    gpu_summary = analysis.get("gpu_summary") or {}
    gpu_balance = infer_gpu_balance(gpu_summary)
    resolved_server_args = parse_cli_args(server_config.get("resolved_args"))
    request_mode = infer_request_mode(plan_name, run_json.get("mode"))
    concurrency = infer_concurrency(plan_name, request_mode)
    model_id = (run_json.get("model_info") or [{}])[0].get("id")
    model_root = (run_json.get("model_info") or [{}])[0].get("root")
    model_name = normalize_model_name(model_id, model_root)

    tags = []
    if gpu_balance is not None and gpu_balance >= 0.7:
        tags.append("balanced_gpu")
    if gpu_balance == 0.0:
        tags.append("single_gpu_only")
    if analysis.get("failure_count", 0) > 0:
        tags.append("partial_failures")

    return {
        "run_id": run_json["run_id"],
        "case_id": case_id,
        "serve_name": serve_name,
        "dataset_name": dataset_name,
        "plan_name": plan_name,
        "parallel_mode": infer_parallel_mode(serve_name),
        "quant_scheme": infer_quant_scheme(serve_name),
        "model_id": model_id,
        "model_root": model_root,
        "model_name": model_name,
        "started_at": run_json.get("started_at"),
        "finished_at": run_json.get("finished_at"),
        "request_mode": request_mode,
        "concurrency": concurrency,
        "request_count": analysis.get("request_count", 0),
        "success_count": analysis.get("success_count", 0),
        "failure_count": analysis.get("failure_count", 0),
        "success_rate": (
            analysis.get("success_count", 0) / analysis.get("request_count", 1)
            if analysis.get("request_count", 0)
            else 0.0
        ),
        "avg_latency": analysis.get("avg_latency"),
        "p50_latency": analysis.get("p50_latency"),
        "p90_latency": analysis.get("p90_latency"),
        "p99_latency": analysis.get("p99_latency"),
        "request_throughput": analysis.get("request_throughput"),
        "token_throughput": analysis.get("token_throughput"),
        "gpu_summary": gpu_summary,
        "gpu_balance_score": gpu_balance,
        "tags": tags,
        "resolved_server_args": resolved_server_args,
        "server_config": server_config,
        "output_files": run_json.get("output_files", {}),
    }


def build_case_entry(
    case_id: str, records: list[dict], run_map: dict[str, dict]
) -> dict:
    run_ids = []
    related_runs = []
    failure_messages = []
    for record in records:
        run_id = resolve_run_id_from_record(record, run_map)
        if run_id and run_id in run_map:
            run_ids.append(run_id)
            related_runs.append(run_map[run_id])
        if record.get("message"):
            failure_messages.append(record["message"])

    latest_run = None
    if related_runs:
        latest_run = sorted(
            related_runs, key=lambda item: item.get("finished_at") or "", reverse=True
        )[0]

    status = "success" if latest_run else "failed"
    failure_reason = classify_failure_reason(
        failure_messages[-1] if failure_messages else None
    )
    tags = list(latest_run.get("tags", [])) if latest_run else []
    if failure_reason == "oom":
        tags.append("oom_risk")
    if status == "failed":
        tags.append("failed_case")

    serve_name, dataset_name, plan_name = case_id.split("::")
    model_name = latest_run.get("model_name", "unknown") if latest_run else "unknown"
    compare_entry = build_compare_entry(
        serve_name=serve_name,
        dataset_name=dataset_name,
        plan_name=plan_name,
        model_name=model_name,
        latest_run=latest_run,
    )
    return {
        "case_id": case_id,
        "serve_name": serve_name,
        "dataset_name": dataset_name,
        "plan_name": plan_name,
        "model_name": model_name,
        "parallel_mode": infer_parallel_mode(serve_name),
        "quant_scheme": infer_quant_scheme(serve_name),
        "status": status,
        "run_ids": run_ids,
        "failure_reason": failure_reason,
        "failure_message": failure_messages[-1] if failure_messages else None,
        "request_count": latest_run.get("request_count") if latest_run else None,
        "success_count": latest_run.get("success_count") if latest_run else None,
        "failure_count": latest_run.get("failure_count") if latest_run else None,
        "success_rate": latest_run.get("success_rate", 0.0) if latest_run else 0.0,
        "avg_latency": latest_run.get("avg_latency") if latest_run else None,
        "p50_latency": latest_run.get("p50_latency") if latest_run else None,
        "p90_latency": latest_run.get("p90_latency") if latest_run else None,
        "p99_latency": latest_run.get("p99_latency") if latest_run else None,
        "request_throughput": (
            latest_run.get("request_throughput") if latest_run else None
        ),
        "token_throughput": latest_run.get("token_throughput") if latest_run else None,
        "gpu_summary": latest_run.get("gpu_summary") if latest_run else None,
        "gpu_balance_score": (
            latest_run.get("gpu_balance_score") if latest_run else None
        ),
        "tags": sorted(set(tags)),
        "compare": compare_entry,
    }


def choose_recommended_case(cases: list[dict]) -> str | None:
    candidates = [case for case in cases if case["status"] == "success"]
    if not candidates:
        return None
    ranked = sorted(
        candidates,
        key=lambda case: (
            case.get("success_rate", 0.0),
            case.get("request_throughput") or 0.0,
            -(case.get("p99_latency") or 10**9),
            case.get("gpu_balance_score") or 0.0,
        ),
        reverse=True,
    )
    return ranked[0]["case_id"]


def choose_highest_risk_case(cases: list[dict]) -> str | None:
    if not cases:
        return None

    def risk_key(case: dict) -> tuple:
        return (
            1 if case["status"] != "success" else 0,
            1 if case.get("failure_reason") == "oom" else 0,
            case.get("failure_count") or 0,
            -(case.get("success_rate") or 0.0),
        )

    return sorted(cases, key=risk_key, reverse=True)[0]["case_id"]


def matrix_sort_key(matrix: dict) -> tuple[str, str]:
    return (
        matrix.get("started_at") or "",
        matrix.get("matrix_id") or "",
    )


def run_sort_key(run: dict) -> tuple[str, str]:
    return (
        run.get("finished_at") or run.get("started_at") or "",
        run.get("run_id") or "",
    )


def build_dashboard_snapshot(outputs_dir: str | Path) -> dict:
    outputs_path = Path(outputs_dir)
    run_map = {}
    runs = []
    for run_json_path in sorted(outputs_path.glob("run_id_*/run.json")):
        entry = build_run_entry(run_json_path.parent)
        if entry is None:
            continue
        run_map[entry["run_id"]] = entry
        runs.append(entry)

    matrices = []
    case_records_by_id = {}
    for matrix_json_path in sorted(
        outputs_path.glob("matrix_runs/matrix_*/matrix.json")
    ):
        matrix_dir = matrix_json_path.parent
        matrix_json = load_json(matrix_json_path)
        summary_path = matrix_dir / "summary.json"
        summary = load_json(summary_path) if summary_path.exists() else {}
        case_records = load_jsonl(matrix_dir / "cases.jsonl")
        case_ids = sorted(
            {
                "::".join(
                    [
                        record["serve_name"],
                        resolve_dataset_name(record, run_map, matrix_json),
                        record["plan_name"],
                    ]
                )
                for record in case_records
            }
        )
        matrix_dataset_names = matrix_json.get("dataset_names") or sorted(
            {
                resolve_dataset_name(record, run_map, matrix_json)
                for record in case_records
            }
        )
        matrices.append(
            {
                "matrix_id": matrix_json["matrix_id"],
                "started_at": matrix_json.get("started_at"),
                "finished_at": summary.get("finished_at"),
                "serve_list_file": matrix_json.get("serve_list_file"),
                "dataset_names": matrix_dataset_names,
                "plan_names": matrix_json.get("plan_names", []),
                "total_cases": summary.get("total_cases", len(case_records)),
                "success_cases": summary.get("success_cases"),
                "failed_cases": summary.get("failed_cases"),
                "case_ids": case_ids,
            }
        )
        for record in case_records:
            case_id = (
                f"{record['serve_name']}::"
                f"{resolve_dataset_name(record, run_map, matrix_json)}::"
                f"{record['plan_name']}"
            )
            case_records_by_id.setdefault(case_id, []).append(record)

    cases = [
        build_case_entry(case_id, records, run_map)
        for case_id, records in sorted(case_records_by_id.items())
    ]

    recommended_case_id = choose_recommended_case(cases)
    highest_risk_case_id = choose_highest_risk_case(cases)
    for case in cases:
        if case["case_id"] == recommended_case_id:
            case["tags"] = sorted(set(case["tags"] + ["recommended"]))

    snapshot = {
        "meta": {
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "outputs_dir": str(outputs_path),
            "matrix_count": len(matrices),
            "run_count": len(runs),
            "schema_version": "dashboard_snapshot_v2",
        },
        "overview": {
            "recommended_case_id": recommended_case_id,
            "highest_risk_case_id": highest_risk_case_id,
        },
        "matrices": sorted(matrices, key=matrix_sort_key, reverse=True),
        "cases": cases,
        "runs": sorted(runs, key=run_sort_key, reverse=True),
        "dimensions": {
            "parallel_modes": sorted({case["parallel_mode"] for case in cases}),
            "quant_schemes": sorted({case["quant_scheme"] for case in cases}),
            "dataset_names": sorted({case["dataset_name"] for case in cases}),
            "model_names": sorted(
                {
                    case["model_name"]
                    for case in cases
                    if case.get("model_name") and case["model_name"] != "unknown"
                }
            ),
            "plan_names": sorted({case["plan_name"] for case in cases}),
            "serve_names": sorted({case["serve_name"] for case in cases}),
        },
        "compare": {
            "filters": build_compare_filters(cases),
            "metrics": build_compare_metrics(),
        },
    }
    return snapshot


def write_dashboard_snapshot(
    outputs_dir: str | Path, snapshot_path: str | Path | None = None
) -> Path:
    outputs_path = Path(outputs_dir)
    target_path = (
        Path(snapshot_path)
        if snapshot_path is not None
        else outputs_path / "dashboard_data" / "latest_snapshot.json"
    )
    target_path.parent.mkdir(parents=True, exist_ok=True)
    snapshot = build_dashboard_snapshot(outputs_path)
    target_path.write_text(
        json.dumps(snapshot, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    return target_path


def load_dashboard_snapshot(snapshot_path: str | Path) -> dict:
    return load_json(Path(snapshot_path))


def main() -> int:
    parser = argparse.ArgumentParser(
        description="扫描 outputs 目录并生成 dashboard 快照。"
    )
    parser.add_argument(
        "--outputs-dir",
        default="outputs",
        help="实验输出目录，默认 outputs。",
    )
    parser.add_argument(
        "--snapshot-path",
        help="可选，自定义快照输出路径。",
    )
    args = parser.parse_args()
    target_path = write_dashboard_snapshot(args.outputs_dir, args.snapshot_path)
    print(target_path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
