#!/usr/bin/env python3
from __future__ import annotations

# Deprecated: 历史 matrix 包装器，不再作为推荐入口。

import argparse
import json
import os
import shutil
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List


ROOT = Path(__file__).resolve().parent
RUNNER = ROOT / "scripts" / "run_write_matrix.py"


def json_dump(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")


def model_slug(model_name: str) -> str:
    chars = []
    for ch in model_name:
        if ch.isalnum():
            chars.append(ch.lower())
        elif ch in {"-", "_"}:
            chars.append(ch)
        else:
            chars.append("_")
    slug = "".join(chars).strip("_")
    return slug or "model"


def mem0_collection_name(model_name: str) -> str:
    return f"memories_{model_slug(model_name).replace('-', '_')}"


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="委托统一 write runner 执行写入矩阵")
    parser.add_argument("input_jsonl", type=Path, help="输入 JSONL 文件")
    parser.add_argument("--output-dir", type=Path, required=True, help="总输出目录")
    parser.add_argument("--llm-model-variants", nargs="+", default=["gpt-4o-mini", "gpt-5-mini"])
    parser.add_argument("--seed", type=int, default=7)
    parser.add_argument("--query-ratio", type=float, default=0.3)
    parser.add_argument("--ever-base-port", type=int, default=1995)
    parser.add_argument("--ever-milvus-port", type=int, default=29530)
    return parser.parse_args()


def build_jobs(args: argparse.Namespace, root_output: Path) -> List[Dict[str, Any]]:
    return [
        {
            "name": "write_matrix",
            "framework": "all",
            "model_name": ",".join(args.llm_model_variants),
            "output_dir": root_output,
            "cmd": [
                sys.executable,
                str(RUNNER),
                str(args.input_jsonl),
                "--output-dir",
                str(root_output),
                "--llm-model-variants",
                *args.llm_model_variants,
                "--seed",
                str(args.seed),
                "--query-ratio",
                str(args.query_ratio),
                "--ever-api-port",
                str(args.ever_base_port),
                "--ever-milvus-port",
                str(args.ever_milvus_port),
            ],
        }
    ]


def merge_reports(root_output: Path, jobs: List[Dict[str, Any]]) -> Dict[str, Any]:
    merged_results: Dict[str, Any] = {}
    raw_files: List[str] = []
    job_summaries: List[Dict[str, Any]] = []

    for job in jobs:
        report_path = Path(job["output_dir"]) / "framework_test_report.json"
        summary = {
            "name": job["name"],
            "framework": job["framework"],
            "model_name": job["model_name"],
            "output_dir": str(job["output_dir"]),
            "log_file": str(job["log_path"]),
            "returncode": job.get("returncode"),
            "report_file": str(report_path) if report_path.exists() else None,
            "started_at": job.get("started_at"),
            "finished_at": job.get("finished_at"),
        }
        if "ever_api_port" in job:
            summary["ever_api_port"] = job["ever_api_port"]
        job_summaries.append(summary)
        if not report_path.exists():
            continue
        report = json.loads(report_path.read_text(encoding="utf-8"))
        for key, value in (report.get("results") or {}).items():
            merged_results[key] = value
            raw_path = value.get("raw_storage_file")
            if not raw_path:
                continue
            raw_file = Path(raw_path)
            if raw_file.exists():
                target = root_output / raw_file.name
                shutil.copy2(raw_file, target)
                raw_files.append(str(target))

    return {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "job_count": len(jobs),
        "jobs": job_summaries,
        "results": merged_results,
        "raw_storage_files": sorted(set(raw_files)),
    }


def main() -> int:
    args = parse_args()
    if not args.input_jsonl.exists():
        raise FileNotFoundError(f"输入文件不存在: {args.input_jsonl}")

    args.output_dir.mkdir(parents=True, exist_ok=True)
    jobs = build_jobs(args, args.output_dir)
    manifest = {
        "input_jsonl": str(args.input_jsonl),
        "output_dir": str(args.output_dir),
        "llm_model_variants": args.llm_model_variants,
        "max_users": args.max_users,
        "max_user_turns_per_user": args.max_user_turns_per_user,
        "max_pairs_per_user": args.max_pairs_per_user,
        "ever_base_port": args.ever_base_port,
        "ever_milvus_port": args.ever_milvus_port,
        "jobs": [
            {
                "name": job["name"],
                "framework": job["framework"],
                "model_name": job["model_name"],
                "output_dir": str(job["output_dir"]),
                "cmd": job["cmd"],
                **(
                    {"mem0_collection_name": job["mem0_collection_name"]}
                    if "mem0_collection_name" in job
                    else {}
                ),
                **({"ever_api_port": job["ever_api_port"]} if "ever_api_port" in job else {}),
            }
            for job in jobs
        ],
    }
    json_dump(args.output_dir / "parallel_manifest.json", manifest)

    finished_jobs = []
    for job in jobs:
        log_path = Path(job["output_dir"]) / "job.log"
        env = os.environ.copy()
        env["PYTHONUNBUFFERED"] = "1"
        started_at = datetime.now(timezone.utc).isoformat()
        with log_path.open("w", encoding="utf-8") as handle:
            result = subprocess.run(
                job["cmd"],
                cwd=str(ROOT),
                stdout=handle,
                stderr=subprocess.STDOUT,
                text=True,
                env=env,
                check=False,
            )
        finished_jobs.append(
            {
                **job,
                "log_path": log_path,
                "started_at": started_at,
                "finished_at": datetime.now(timezone.utc).isoformat(),
                "returncode": result.returncode,
            }
        )
    merged = merge_reports(args.output_dir, finished_jobs)
    report = {
        "input_jsonl": str(args.input_jsonl),
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "llm_model_variants": args.llm_model_variants,
        "seed": args.seed,
        "query_ratio": args.query_ratio,
        **merged,
    }
    json_dump(args.output_dir / "framework_test_report.json", report)

    failed = [job for job in finished_jobs if job.get("returncode") != 0]
    print(
        json.dumps(
            {
                "output_dir": str(args.output_dir),
                "report_file": str(args.output_dir / "framework_test_report.json"),
                "failed_jobs": [job["name"] for job in failed],
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    return 1 if failed else 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        sys.exit(1)
