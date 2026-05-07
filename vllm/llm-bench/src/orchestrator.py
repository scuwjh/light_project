#!/usr/bin/env python3
"""
Benchmark Orchestrator — Main entry point.

Reads benchmark_plan.yaml → for each (config × workload × concurrency × repeat):
  1. Start server + sampler via ServerManager
  2. Run AIPerf profile
  3. Stop sampler, fetch samples
  4. Stop server, cooldown
  5. Parse results → append to summary.jsonl

Usage:
    python orchestrator.py --plan configs/benchmark_plan.yaml
    python orchestrator.py --plan configs/benchmark_plan.yaml --dry-run
"""

import argparse
import json
import os
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import yaml

# local imports
sys.path.insert(0, str(Path(__file__).parent))
from server_manager import ServerManager
from result_parser import build_summary_row, parse_aiperf_metrics, parse_gpu_samples
from env_snapshot import collect_snapshot


def load_plan(plan_path: str) -> dict:
    with open(plan_path, encoding="utf-8") as f:
        return yaml.safe_load(f)


def run_aiperf(
    url: str,
    model: str,
    workload: dict,
    concurrency: int,
    output_dir: str,
    warmup: bool = False,
    plan_meta: dict = None,
) -> bool:
    """Execute a single AIPerf profile run."""

    cmd = ["aiperf", "profile"]
    cmd += ["--model", model]
    cmd += ["--url", url]
    cmd += ["--endpoint-type", workload.get("endpoint_type", "chat")]

    if workload.get("streaming", True):
        cmd += ["--streaming"]

    # dataset
    dataset = workload.get("dataset")
    if dataset and Path(dataset).exists():
        cmd += ["--input-file", dataset]
        cmd += ["--custom-dataset-type", "mooncake_trace"]
    else:
        # synthetic mode
        isl = workload.get("synthetic_isl", 512)
        osl = workload.get("synthetic_osl", 256)
        cmd += [f"--synthetic-input-tokens-mean", str(isl)]
        cmd += [f"--output-tokens-mean", str(osl)]

    cmd += ["--concurrency", str(concurrency)]

    if workload.get("fixed_schedule"):
        cmd += ["--fixed-schedule"]

    # warmup or benchmark
    if warmup:
        wc = plan_meta.get("warmup_requests", 50) if plan_meta else 50
        cmd += ["--warmup-request-count", str(wc)]
        cmd += ["--request-count", str(wc)]
    else:
        duration = plan_meta.get("benchmark_duration", 180) if plan_meta else 180
        cmd += ["--benchmark-duration", str(duration)]

    # tokenizer
    tokenizer = workload.get("tokenizer") or (plan_meta or {}).get("tokenizer", "")
    if tokenizer:
        cmd += ["--tokenizer", tokenizer]

    # seed for reproducibility
    seed = (plan_meta or {}).get("seed", 42)
    cmd += ["--random-seed", str(seed)]

    # goodput SLO (optional)
    goodput = workload.get("goodput")
    if goodput and not warmup:
        cmd += ["--goodput", goodput]

    # output
    cmd += ["--artifact-dir", output_dir]

    # UI mode — use simple for scripting
    cmd += ["--ui-type", "simple"]

    print(f"[orchestrator] {'warmup' if warmup else 'profile'}: {' '.join(cmd[:6])}... concurrency={concurrency}")

    try:
        result = subprocess.run(cmd, timeout=600, capture_output=False)
        return result.returncode == 0
    except subprocess.TimeoutExpired:
        print("[orchestrator] ERROR: AIPerf timed out after 600s")
        return False
    except FileNotFoundError:
        print("[orchestrator] ERROR: 'aiperf' not found. Install with: pip install aiperf")
        return False


def run_single_test(
    mgr: ServerManager,
    config: dict,
    workload: dict,
    concurrency: int,
    run_index: int,
    result_dir: Path,
    plan_meta: dict,
) -> dict | None:
    """Execute a single (config, workload, concurrency, run) test."""

    test_id = f"{config['id']}_{workload['id']}_c{concurrency}_run{run_index}"
    print(f"\n{'='*60}")
    print(f"[orchestrator] TEST: {test_id}")
    print(f"{'='*60}")

    port = config.get("port", 8000)
    aiperf_dir = str(result_dir / "aiperf" / test_id)
    samples_path = str(result_dir / "samples" / f"{test_id}.jsonl")
    Path(aiperf_dir).mkdir(parents=True, exist_ok=True)

    try:
        # 1. Start server
        if not mgr.start_server(config["launch_cmd"], port):
            print(f"[orchestrator] SKIP {test_id}: server start failed")
            return None

        # 2. Wait ready
        if not mgr.wait_ready(port, timeout=config.get("startup_timeout", 300)):
            print(f"[orchestrator] SKIP {test_id}: server not ready")
            mgr.stop_server()
            return None

        # 3. Start GPU sampler
        mgr.start_sampler(interval=1.0)
        time.sleep(2)  # let sampler warm up

        # 4. Warmup
        warmup_url = f"http://{mgr.host if not mgr.is_local else 'localhost'}:{port}"
        run_aiperf(
            url=warmup_url,
            model=config.get("model_name", plan_meta.get("model", "")),
            workload=workload,
            concurrency=min(concurrency, 4),
            output_dir=aiperf_dir + "_warmup",
            warmup=True,
            plan_meta=plan_meta,
        )
        time.sleep(5)  # stabilize after warmup

        # 5. Benchmark
        success = run_aiperf(
            url=warmup_url,
            model=config.get("model_name", plan_meta.get("model", "")),
            workload=workload,
            concurrency=concurrency,
            output_dir=aiperf_dir,
            warmup=False,
            plan_meta=plan_meta,
        )

        # 6. Stop sampler + fetch
        mgr.stop_sampler()
        mgr.fetch_samples(samples_path)

        # 7. Stop server
        mgr.stop_server()

        if not success:
            print(f"[orchestrator] WARNING: AIPerf returned non-zero for {test_id}")

        # 8. Cooldown
        cooldown = plan_meta.get("cooldown_seconds", 30)
        print(f"[orchestrator] cooldown {cooldown}s...")
        time.sleep(cooldown)

        # 9. Parse results
        row = build_summary_row(
            test_id=test_id,
            config={
                "engine": config.get("engine", "vllm"),
                "config_id": config["id"],
                **{k: v for k, v in config.items() if k not in ("id", "engine", "launch_cmd", "host", "user", "ssh_key", "port", "model_name", "startup_timeout")},
            },
            workload={
                "workload_id": workload["id"],
                "dataset": workload.get("dataset", "synthetic"),
                "concurrency": concurrency,
                "duration_seconds": plan_meta.get("benchmark_duration", 180),
            },
            env={},  # will be filled at plan level
            aiperf_artifact_dir=aiperf_dir,
            gpu_samples_path=samples_path,
            timestamp=datetime.now(timezone.utc).isoformat(),
        )

        return row

    except Exception as e:
        print(f"[orchestrator] ERROR in {test_id}: {e}")
        mgr.cleanup()
        return None


def main():
    parser = argparse.ArgumentParser(description="LLM Benchmark Orchestrator")
    parser.add_argument("--plan", required=True, help="Path to benchmark_plan.yaml")
    parser.add_argument("--dry-run", action="store_true", help="Print plan without executing")
    parser.add_argument("--output-dir", default=None, help="Override output directory")
    args = parser.parse_args()

    plan = load_plan(args.plan)
    meta = plan.get("meta", {})
    repeat = meta.get("repeat", 3)

    # Result directory
    if args.output_dir:
        result_dir = Path(args.output_dir)
    else:
        ts = datetime.now().strftime("%Y%m%d_%H%M%S")
        result_dir = Path("results") / f"{meta.get('name', 'bench')}_{ts}"
    result_dir.mkdir(parents=True, exist_ok=True)

    # Enumerate all test combinations
    test_plan = []
    for config in plan.get("server_configs", []):
        for workload in plan.get("workloads", []):
            concurrency_list = workload.get("concurrency", [1])
            if isinstance(concurrency_list, int):
                concurrency_list = [concurrency_list]
            for conc in concurrency_list:
                for run_i in range(1, repeat + 1):
                    test_plan.append((config, workload, conc, run_i))

    total = len(test_plan)
    print(f"[orchestrator] Plan: {meta.get('name', '?')}")
    print(f"[orchestrator] Configs: {len(plan.get('server_configs', []))}")
    print(f"[orchestrator] Workloads: {len(plan.get('workloads', []))}")
    print(f"[orchestrator] Total test runs: {total}")
    print(f"[orchestrator] Output: {result_dir}")

    if args.dry_run:
        print("\n[dry-run] Test matrix:")
        for i, (cfg, wl, conc, run_i) in enumerate(test_plan, 1):
            print(f"  {i:3d}/{total}: config={cfg['id']}  workload={wl['id']}  concurrency={conc}  run={run_i}")
        print("\n[dry-run] No tests executed.")
        return

    # Collect environment snapshot
    first_config = plan["server_configs"][0] if plan.get("server_configs") else {}
    server_host = first_config.get("host", "localhost")
    env_snap = collect_snapshot(server_host)
    env_path = result_dir / "environment.yaml"
    with open(env_path, "w") as f:
        yaml.dump(env_snap, f, default_flow_style=False, allow_unicode=True)
    print(f"[orchestrator] environment snapshot → {env_path}")

    # Execute tests
    summary_rows = []

    for i, (config, workload, conc, run_i) in enumerate(test_plan, 1):
        print(f"\n[orchestrator] === Progress: {i}/{total} ===")

        mgr = ServerManager(
            host=config.get("host", "localhost"),
            user=config.get("user", ""),
            ssh_key=config.get("ssh_key", ""),
            project_root=str(Path(__file__).parent.parent),
        )

        row = run_single_test(mgr, config, workload, conc, run_i, result_dir, meta)

        if row:
            # inject env info
            row["env"] = {
                "gpu_model": env_snap.get("hardware", {}).get("gpu_model", ""),
                "gpu_count": env_snap.get("hardware", {}).get("gpu_count", 0),
                "gpu_driver": env_snap.get("hardware", {}).get("gpu_driver", ""),
                "vllm_version": env_snap.get("software", {}).get("vllm_version", ""),
            }
            summary_rows.append(row)

    # Write summary.jsonl
    summary_path = result_dir / "summary.jsonl"
    with open(summary_path, "w", encoding="utf-8") as f:
        for row in summary_rows:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")

    print(f"\n{'='*60}")
    print(f"[orchestrator] COMPLETE")
    print(f"[orchestrator] {len(summary_rows)}/{total} tests succeeded")
    print(f"[orchestrator] summary → {summary_path}")
    print(f"[orchestrator] Open dashboard/index.html and load {summary_path}")
    print(f"{'='*60}")


if __name__ == "__main__":
    main()
