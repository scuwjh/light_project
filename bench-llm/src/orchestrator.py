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
import shutil
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import yaml

# local imports
sys.path.insert(0, str(Path(__file__).parent))
from server_manager import ServerManager
from result_parser import build_summary_row, parse_aiperf_metrics, parse_gpu_samples, parse_token_distribution
from env_snapshot import collect_snapshot, save_snapshot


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

    # export level: summary | records | raw
    # warmup only ever needs summary.
    # benchmark: use "raw" when output sampling is requested, else plan setting.
    if warmup:
        cmd += ["--profile-export-level", "summary"]
    else:
        need_raw = (plan_meta or {}).get("outputs_sample_size", 0) > 0
        export_level = "raw" if need_raw else (plan_meta or {}).get("export_level", "records")
        cmd += ["--profile-export-level", export_level]

    # output
    cmd += ["--artifact-dir", output_dir]

    # UI mode — use simple for scripting
    cmd += ["--ui-type", "simple"]

    # print(f"[orchestrator] {'warmup' if warmup else 'profile'}: {' '.join(cmd[:6])}... concurrency={concurrency}")
    print(f"[orchestrator] {'warmup' if warmup else 'profile'}: {' '.join(cmd)} concurrency={concurrency}")

    try:
        env = os.environ.copy()
        for proxy_var in ("http_proxy", "https_proxy", "HTTP_PROXY", "HTTPS_PROXY", "all_proxy", "ALL_PROXY"):
            env.pop(proxy_var, None)
        result = subprocess.run(cmd, timeout=600, capture_output=False, env=env)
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

    engine = config.get("engine", "vllm")
    docker_name = config.get("docker_container_name", "")
    # gpu_ids: list of physical GPU indices, e.g. [0] or [0,1,2,3]
    gpu_ids: list[int] | None = config.get("gpu_ids") or None

    outputs_path = ""
    row = None
    try:
        # 1. Start server
        if not mgr.start_server(config["launch_cmd"], port, engine=engine, gpu_ids=gpu_ids):
            print(f"[orchestrator] SKIP {test_id}: server start failed")
            return None

        # 2. Wait ready — returns actual model ID from /v1/models, or None on timeout
        model_id = mgr.wait_ready(port, timeout=config.get("startup_timeout", 300))
        if model_id is None:
            print(f"[orchestrator] SKIP {test_id}: server not ready")
            mgr.stop_server(engine=engine, docker_container_name=docker_name)
            return None
        # Fall back to config if /health path returned empty string
        if not model_id:
            model_id = config.get("model_name", plan_meta.get("model", ""))
        print(f"[orchestrator] using model_id={model_id}")

        # 3. SSH tunnel for remote servers so aiperf/sampler can reach the port
        #    even if the remote host's ports are firewalled from the client.
        mgr.setup_tunnel(port)
        # After tunnel is up, all client-side connections use localhost:{port}.
        # gpu_sampler runs on the remote side, so it uses localhost too.
        check_host = "localhost"
        vllm_metrics_url = f"http://{check_host}:{port}/metrics" if engine == "vllm" else ""
        mgr.start_sampler(interval=1.0, gpu_ids=gpu_ids, vllm_metrics_url=vllm_metrics_url)
        time.sleep(2)  # let sampler warm up

        # 4. Warmup — connect via tunnel (localhost) or direct (local mode)
        warmup_url = f"http://localhost:{port}"
        run_aiperf(
            url=warmup_url,
            model=model_id,
            workload=workload,
            concurrency=min(concurrency, 4),
            output_dir=aiperf_dir + "_warmup",
            warmup=True,
            plan_meta=plan_meta,
        )
        time.sleep(5)  # stabilize after warmup

        # 5. Benchmark — when outputs_sample_size > 0, run_aiperf uses --export-level raw
        #    which makes aiperf write profile_export_raw.jsonl with actual request/response
        #    bodies captured during the benchmark itself (no extra server requests needed)
        success = run_aiperf(
            url=warmup_url,
            model=model_id,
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
        mgr.stop_server(engine=engine, docker_container_name=docker_name)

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
            outputs_file="",  # filled below after extraction
            timestamp=datetime.now(timezone.utc).isoformat(),
        )

        # 9.5 Extract output samples from the raw export (server already stopped — no requests needed)
        sample_size = plan_meta.get("outputs_sample_size", 0)
        if sample_size > 0 and workload.get("dataset") and Path(workload["dataset"]).exists():
            outputs_path = str(result_dir / "outputs" / f"{test_id}_outputs.jsonl")
            _extract_outputs_from_raw(
                aiperf_dir=aiperf_dir,
                dataset_path=workload["dataset"],
                outputs_path=outputs_path,
                sample_size=sample_size,
                workload=workload,
            )
            if row and Path(outputs_path).exists():
                row["outputs_file"] = outputs_path

        return row

    except Exception as e:
        print(f"[orchestrator] ERROR in {test_id}: {e}")
        mgr.cleanup(engine=engine, docker_container_name=docker_name)
        return row  # return whatever was parsed before the error

    finally:
        # Always clean up large artifacts regardless of success or failure
        _cleanup_aiperf_artifacts(aiperf_dir, aiperf_dir + "_warmup", plan_meta)


def _extract_outputs_from_raw(
    aiperf_dir: str,
    dataset_path: str,
    outputs_path: str,
    sample_size: int,
    workload: dict,
) -> None:
    """Extract input/output pairs from aiperf's profile_export_raw.jsonl.

    aiperf writes this file when --profile-export-level raw is used.  Each record
    contains the full HTTP request body and the accumulated response body that were
    exchanged during the benchmark — so no extra server requests are needed here.

    The source dataset is loaded to recover _source_id and other metadata that
    aiperf does not preserve in its raw export.  We link by session index:
    aiperf assigns session_XXXXXX IDs sequentially cycling through the dataset,
    so session N corresponds to dataset[N % len(dataset)].

    Records are selected by taking the first sample_size entries sorted by
    session_num (ascending).  Because session numbering is consistent across
    all runs of the same workload, this guarantees every config/concurrency
    combination shows the exact same dataset entries, enabling direct
    side-by-side output comparison.
    """
    raw_file = Path(aiperf_dir) / "profile_export_raw.jsonl"
    if not raw_file.exists():
        print(f"[orchestrator] outputs: raw export not found at {raw_file}")
        return

    # Load source dataset for metadata (source_id, bot_name, etc.)
    dataset: list[dict] = []
    if dataset_path and Path(dataset_path).exists():
        with open(dataset_path, encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if line:
                    try:
                        dataset.append(json.loads(line))
                    except json.JSONDecodeError:
                        continue

    # Load per-request metrics from profile_export.jsonl (has ISL/OSL per record)
    metrics_by_conv: dict[str, dict] = {}
    metrics_file = Path(aiperf_dir) / "profile_export.jsonl"
    if metrics_file.exists():
        with open(metrics_file, encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                try:
                    rec = json.loads(line)
                except json.JSONDecodeError:
                    continue
                conv_id = (rec.get("metadata") or {}).get("conversation_id", "")
                if conv_id:
                    metrics_by_conv[conv_id] = rec.get("metrics", {})

    # Parse raw export — collect all profiling-phase records
    raw_records: list[dict] = []
    with open(raw_file, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                rec = json.loads(line)
            except json.JSONDecodeError:
                continue
            meta = rec.get("metadata") or rec.get("meta") or {}
            if meta.get("benchmark_phase") == "warmup":
                continue
            raw_records.append(rec)

    if not raw_records:
        print(f"[orchestrator] outputs: no profiling records in {raw_file}")
        return

    # Take the first sample_size records by session_num (ascending).
    # This guarantees that all runs of the same workload — regardless of
    # concurrency level or total request count — select the same dataset
    # entries (session_000000 → dataset[0], session_000001 → dataset[1], …),
    # making outputs directly comparable across configs.
    raw_records.sort(key=lambda r: (r.get("metadata") or {}).get("session_num", 0))
    sample = raw_records[:sample_size]

    endpoint_type = workload.get("endpoint_type", "chat")

    results = []
    for rec in sample:
        meta = rec.get("metadata") or rec.get("meta") or {}
        conv_id = meta.get("conversation_id", "")

        # Recover dataset index from session_XXXXXX ID
        ds_record: dict = {}
        if dataset and conv_id.startswith("session_"):
            try:
                idx = int(conv_id.split("_", 1)[1]) % len(dataset)
                ds_record = dataset[idx]
            except (ValueError, IndexError):
                pass

        # Extract input text from the raw request payload
        req_body = rec.get("payload") or {}
        if endpoint_type == "chat":
            msgs = req_body.get("messages", [])
            # take the last user message content as the prompt
            input_text = next((m.get("content", "") for m in reversed(msgs) if m.get("role") == "user"), "")
        else:
            input_text = req_body.get("prompt", "")
        if not input_text:
            input_text = ds_record.get("text_input", "")

        # Extract output text by accumulating SSE delta chunks or parsing TextResponse.
        # aiperf stores responses as a list of SSEMessage or TextResponse objects.
        # SSEMessage (streaming): {"perf_ns": N, "packets": [{"name": "data", "value": "{...}"}]}
        # TextResponse (non-streaming): {"perf_ns": N, "text": "...", "content_type": "..."}
        responses_raw = rec.get("responses") or []
        output_text = ""
        usage = {}
        for resp in responses_raw:
            packets = resp.get("packets")
            if packets is not None:
                # SSEMessage: accumulate delta content from each data packet
                for pkt in packets:
                    if pkt.get("name") != "data":
                        continue
                    val = pkt.get("value") or ""
                    if val in ("", "[DONE]"):
                        continue
                    try:
                        chunk = json.loads(val)
                    except json.JSONDecodeError:
                        continue
                    if chunk.get("usage"):
                        usage = chunk["usage"]
                    delta = ((chunk.get("choices") or [{}])[0].get("delta") or {})
                    output_text += delta.get("content") or ""
            elif "text" in resp:
                # TextResponse: non-streaming, parse the full JSON body
                try:
                    body = json.loads(resp["text"])
                    choices = body.get("choices") or []
                    if choices:
                        msg = choices[0].get("message") or {}
                        output_text = msg.get("content") or choices[0].get("text") or ""
                    if body.get("usage"):
                        usage = body["usage"]
                except (json.JSONDecodeError, TypeError):
                    pass

        # Resolve ISL/OSL: prefer aiperf per-request metrics, fall back to API usage
        per_req = metrics_by_conv.get(conv_id, {})
        isl_tokens = (
            (per_req.get("input_sequence_length") or {}).get("value")
            or usage.get("prompt_tokens")
            or None
        )
        osl_tokens = (
            (per_req.get("output_sequence_length") or {}).get("value")
            or usage.get("completion_tokens")
            or None
        )

        results.append({
            "id": ds_record.get("id") or ds_record.get("_source_id") or ds_record.get("source_id") or conv_id,
            "source_id": ds_record.get("id") or ds_record.get("_source_id") or ds_record.get("source_id") or conv_id,
            "text_input": input_text,
            "output_text": output_text,
            "isl_tokens": isl_tokens,
            "osl_tokens": osl_tokens,
            "output_length_target": ds_record.get("output_length"),
            "bot_name": ds_record.get("_bot_name", ""),
        })

    if results:
        Path(outputs_path).parent.mkdir(parents=True, exist_ok=True)
        with open(outputs_path, "w", encoding="utf-8") as f:
            for r in results:
                f.write(json.dumps(r, ensure_ascii=False) + "\n")
        print(f"[orchestrator] outputs: {len(results)} cases → {outputs_path}")
    else:
        print(f"[orchestrator] outputs: no records extracted from raw export")


def _is_done(result_dir: Path, test_id: str) -> bool:
    """Return True if this test already has a complete aiperf artifact."""
    return (result_dir / "aiperf" / test_id / "profile_export_aiperf.json").exists()


def _cleanup_aiperf_artifacts(aiperf_dir: str, warmup_dir: str, meta: dict) -> None:
    """Delete large aiperf artifacts that are not needed for analysis.

    inputs.json is the full dataset dumped by aiperf before every run — typically
    160-200 MB per test.  It is never read by the parser or dashboard, so deleting
    it immediately after a run is safe and recovers the bulk of disk space.

    The warmup artifact directory contains its own inputs.json copy and has no
    analytical value after the run completes.
    """
    if meta.get("cleanup_inputs", True):
        for d in [aiperf_dir, warmup_dir]:
            p = Path(d) / "inputs.json"
            if p.exists():
                p.unlink()
                print(f"[orchestrator] cleanup: removed {p} ({p.stat().st_size // 1024 // 1024 if p.exists() else '?'}MB)")

    if meta.get("cleanup_warmup_dirs", True):
        wd = Path(warmup_dir)
        if wd.exists():
            shutil.rmtree(wd)
            print(f"[orchestrator] cleanup: removed warmup dir {wd}")

    # Also remove server_metrics CSV duplicate and the raw export (already parsed)
    #for fname in ("server_metrics_export.csv", "profile_export_raw.jsonl"):
    for fname in ("server_metrics_export.csv",):
        p = Path(aiperf_dir) / fname
        if p.exists():
            p.unlink()


def _build_row(config: dict, workload: dict, conc: int, run_i: int,
               result_dir: Path, meta: dict, env_snap: dict) -> dict | None:
    """Parse artifacts and build a summary row (no server interaction)."""
    test_id = f"{config['id']}_{workload['id']}_c{conc}_run{run_i}"
    aiperf_dir = str(result_dir / "aiperf" / test_id)
    samples_path = str(result_dir / "samples" / f"{test_id}.jsonl")

    row = build_summary_row(
        test_id=test_id,
        config={
            "engine": config.get("engine", "vllm"),
            "config_id": config["id"],
            **{k: v for k, v in config.items()
               if k not in ("id", "engine", "launch_cmd", "host", "user",
                            "ssh_key", "port", "model_name", "startup_timeout")},
        },
        workload={
            "workload_id": workload["id"],
            "dataset": workload.get("dataset", "synthetic"),
            "concurrency": conc,
            "duration_seconds": meta.get("benchmark_duration", 180),
        },
        env={},
        aiperf_artifact_dir=aiperf_dir,
        gpu_samples_path=samples_path,
        timestamp=datetime.now(timezone.utc).isoformat(),
    )
    if row and env_snap:
        server_hw = env_snap.get("server", {}).get("hardware", {})
        server_sw = env_snap.get("server", {}).get("software", {})
        row["env"] = {
            "gpu_model": server_hw.get("gpu_model", ""),
            "gpu_count": server_hw.get("gpu_count", 0),
            "gpu_driver": server_hw.get("gpu_driver", ""),
            "vllm_version": server_sw.get("vllm_version", ""),
        }
    return row


def main():
    parser = argparse.ArgumentParser(description="LLM Benchmark Orchestrator")
    parser.add_argument("--plan", required=True, help="Path to benchmark_plan.yaml")
    parser.add_argument("--dry-run", action="store_true", help="Print plan without executing")
    parser.add_argument("--output-dir", default=None, help="Override output directory")
    parser.add_argument("--resume", action="store_true",
                        help="Skip tests that already have complete artifacts (requires --output-dir)")
    args = parser.parse_args()

    if args.resume and not args.output_dir:
        print("[orchestrator] ERROR: --resume requires --output-dir pointing to an existing run directory")
        sys.exit(1)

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
    if args.resume:
        done_count = sum(1 for cfg, wl, conc, run_i in test_plan
                         if _is_done(result_dir, f"{cfg['id']}_{wl['id']}_c{conc}_run{run_i}"))
        print(f"[orchestrator] Resume mode: {done_count}/{total} already done, {total - done_count} to run")

    if args.dry_run:
        print("\n[dry-run] Test matrix:")
        for i, (cfg, wl, conc, run_i) in enumerate(test_plan, 1):
            test_id = f"{cfg['id']}_{wl['id']}_c{conc}_run{run_i}"
            status = "DONE" if (args.resume and _is_done(result_dir, test_id)) else "run"
            print(f"  {i:3d}/{total}: config={cfg['id']}  workload={wl['id']}  concurrency={conc}  run={run_i}  [{status}]")
        print("\n[dry-run] No tests executed.")
        return

    # Collect environment snapshot from the first server config
    first_config = plan["server_configs"][0] if plan.get("server_configs") else {}
    server_host = first_config.get("host", "localhost")
    env_snap = collect_snapshot(
        server_host,
        user=first_config.get("user", ""),
        ssh_key=first_config.get("ssh_key", ""),
        ssh_port=first_config.get("ssh_port", 22),
    )
    env_path = result_dir / "environment.yaml"
    with open(env_path, "w") as f:
        yaml.dump(env_snap, f, default_flow_style=False, allow_unicode=True)
    print(f"[orchestrator] environment snapshot → {env_path}")

    # Execute tests
    summary_rows = []
    skipped = 0
    summary_path = result_dir / "summary.jsonl"
    # Truncate at start so resume mode doesn't duplicate rows
    summary_path.write_text("", encoding="utf-8")

    def _append_summary(row: dict) -> None:
        with open(summary_path, "a", encoding="utf-8") as _f:
            _f.write(json.dumps(row, ensure_ascii=False) + "\n")

    for i, (config, workload, conc, run_i) in enumerate(test_plan, 1):
        test_id = f"{config['id']}_{workload['id']}_c{conc}_run{run_i}"
        print(f"\n[orchestrator] === Progress: {i}/{total} ===")

        # Resume: skip tests that already have complete artifacts
        if args.resume and _is_done(result_dir, test_id):
            print(f"[orchestrator] RESUME skip {test_id} (artifact exists)")
            row = _build_row(config, workload, conc, run_i, result_dir, meta, env_snap)
            if row:
                summary_rows.append(row)
                _append_summary(row)
            skipped += 1
            continue

        mgr = ServerManager(
            host=config.get("host", "localhost"),
            user=config.get("user", ""),
            ssh_key=config.get("ssh_key", ""),
            ssh_port=config.get("ssh_port", 22),
            project_root=str(Path(__file__).parent.parent),
            server_venv=config.get("server_venv", ""),
        )

        row = run_single_test(mgr, config, workload, conc, run_i, result_dir, meta)

        if row:
            server_hw = env_snap.get("server", {}).get("hardware", {})
            server_sw = env_snap.get("server", {}).get("software", {})
            row["env"] = {
                "gpu_model": server_hw.get("gpu_model", ""),
                "gpu_count": server_hw.get("gpu_count", 0),
                "gpu_driver": server_hw.get("gpu_driver", ""),
                "vllm_version": server_sw.get("vllm_version", ""),
            }
            summary_rows.append(row)
            # Incrementally write so dashboard can show partial results
            _append_summary(row)

    ran = total - skipped
    print(f"\n{'='*60}")
    print(f"[orchestrator] COMPLETE")
    if args.resume:
        print(f"[orchestrator] Skipped (resumed): {skipped}  Ran: {ran}  Succeeded: {len(summary_rows)}/{total}")
    else:
        print(f"[orchestrator] {len(summary_rows)}/{total} tests succeeded")
    print(f"[orchestrator] summary → {summary_path}")
    print(f"[orchestrator] Open dashboard/index.html and load {summary_path}")
    print(f"{'='*60}")


if __name__ == "__main__":
    main()
