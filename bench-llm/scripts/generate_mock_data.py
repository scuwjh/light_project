#!/usr/bin/env python3
"""Generate mock summary.jsonl + GPU samples for dashboard testing."""

import hashlib
import json
import math
import random
from pathlib import Path


def gen_mock_summary(output_path: str = "results/mock_test/summary.jsonl"):
    Path(output_path).parent.mkdir(parents=True, exist_ok=True)
    rng = random.Random(42)

    configs = [
        {"engine": "vllm", "config_id": "vllm-awq-baseline", "quantization": "awq",
         "gpu_memory_utilization": 0.90, "max_model_len": 8192,
         "enable_chunked_prefill": True, "enable_prefix_caching": True, "max_num_seqs": 64},
        {"engine": "vllm", "config_id": "vllm-awq-highmem", "quantization": "awq",
         "gpu_memory_utilization": 0.95, "max_model_len": 4096,
         "enable_chunked_prefill": True, "enable_prefix_caching": True, "max_num_seqs": 128},
        {"engine": "vllm", "config_id": "vllm-awq-no-prefix", "quantization": "awq",
         "gpu_memory_utilization": 0.90, "max_model_len": 8192,
         "enable_chunked_prefill": True, "enable_prefix_caching": False, "max_num_seqs": 64},
        {"engine": "tensorrt-llm", "config_id": "trtllm-awq", "quantization": "awq",
         "max_batch_size": 64, "kv_cache_free_gpu_mem_fraction": 0.85},
    ]

    workloads = [
        {"workload_id": "concurrency-sweep", "dataset": "d1_baseline.jsonl"},
        {"workload_id": "roleplay-prefix", "dataset": "d4_roleplay_prefix.jsonl"},
    ]

    concurrencies = [1, 4, 8, 16, 32, 64, 128]
    env = {"gpu_model": "NVIDIA RTX 4090", "gpu_count": 1, "gpu_driver": "560.35.03", "vllm_version": "0.8.4"}

    rows = []
    for cfg in configs:
        for wl in workloads:
            for conc in concurrencies:
                for run in range(1, 4):
                    # simulate realistic metrics with noise
                    base_tps = 3500 if cfg["engine"] == "tensorrt-llm" else 3000
                    if cfg["config_id"] == "vllm-awq-highmem":
                        base_tps = 3200
                    if wl["workload_id"] == "roleplay-prefix" and cfg.get("enable_prefix_caching"):
                        base_tps *= 1.25

                    # throughput scales sublinearly with concurrency
                    tps = base_tps * (1 - math.exp(-conc / 20)) + rng.gauss(0, base_tps * 0.03)
                    tps = max(100, tps)

                    # TTFT increases with concurrency
                    base_ttft = 30 if cfg["engine"] == "tensorrt-llm" else 40
                    ttft_avg = base_ttft + conc * 2.5 + rng.gauss(0, 5)
                    ttft_p99 = ttft_avg * (2.0 + conc * 0.01) + rng.gauss(0, 10)

                    itl_avg = 10 + conc * 0.15 + rng.gauss(0, 1)
                    e2e_avg = ttft_avg + itl_avg * 250 + rng.gauss(0, 50)

                    gpu_util = min(99, 40 + conc * 0.8 + rng.gauss(0, 3))
                    gpu_mem = 18000 + conc * 30 + rng.gauss(0, 200)

                    test_id = f"{cfg['config_id']}_{wl['workload_id']}_c{conc}_run{run}"
                    rows.append({
                        "test_id": test_id,
                        "timestamp": f"2026-04-05T{10+run}:00:00Z",
                        "config": cfg,
                        "workload": {"workload_id": wl["workload_id"], "dataset": wl["dataset"],
                                     "concurrency": conc, "duration_seconds": 180},
                        "env": env,
                        "metrics": {
                            "ttft_ms_avg": round(ttft_avg, 2),
                            "ttft_ms_p50": round(ttft_avg * 0.85, 2),
                            "ttft_ms_p90": round(ttft_avg * 1.6, 2),
                            "ttft_ms_p99": round(max(0, ttft_p99), 2),
                            "itl_ms_avg": round(max(1, itl_avg), 2),
                            "itl_ms_p50": round(max(1, itl_avg * 0.9), 2),
                            "itl_ms_p90": round(max(1, itl_avg * 1.5), 2),
                            "itl_ms_p99": round(max(1, itl_avg * 2.2), 2),
                            "e2e_latency_ms_avg": round(max(50, e2e_avg), 2),
                            "e2e_latency_ms_p99": round(max(100, e2e_avg * 2), 2),
                            "output_throughput_tps": round(max(0, tps), 1),
                            "request_throughput_rps": round(max(0, tps / 250), 2),
                            "goodput_rps": round(max(0, tps / 250 * 0.9), 2),
                            "total_requests": int(tps / 250 * 180),
                            "error_count": rng.randint(0, 3) if conc > 64 else 0,
                            "avg_input_tokens": 512,
                            "avg_output_tokens": 245,
                        },
                        "resource": {
                            "gpu_util_pct_avg": round(gpu_util, 1),
                            "gpu_util_pct_max": round(min(100, gpu_util + 10), 1),
                            "gpu_mem_used_mb_avg": round(gpu_mem),
                            "gpu_mem_used_mb_max": round(gpu_mem + 500),
                            "gpu_temp_c_avg": round(55 + conc * 0.2 + rng.gauss(0, 2)),
                            "gpu_temp_c_max": round(65 + conc * 0.25),
                            "gpu_power_w_avg": round(200 + conc * 0.8 + rng.gauss(0, 10), 1),
                            "cpu_pct_avg": round(15 + conc * 0.3 + rng.gauss(0, 2), 1),
                            "ram_used_mb_avg": 32000 + rng.randint(0, 2000),
                        },
                        "resource_timeseries_file": f"samples/{test_id}.jsonl",
                        "outputs_file": f"results/mock_test/outputs/{test_id}_outputs.jsonl" if conc == 4 and run == 1 else "",
                    })

    with open(output_path, "w") as f:
        for row in rows:
            f.write(json.dumps(row) + "\n")
    print(f"[mock] wrote {len(rows)} rows → {output_path}")


def gen_mock_outputs(output_dir: str = "results/mock_test/outputs", n: int = 50):
    """Generate mock outputs JSONL files (with id field) for Case Detail testing."""
    Path(output_dir).mkdir(parents=True, exist_ok=True)
    rng = random.Random(99)

    bots = ["Alice(Fantasy)", "Max(SciFi)", "Luna(Mystery)", "Rex(Adventure)", "Zoe(Romance)"]
    sample_inputs = [
        "Tell me about your past adventures.",
        "What do you think of this situation?",
        "How would you handle that?",
        "Describe yourself to me.",
        "What are your feelings right now?",
    ]
    sample_outputs = [
        "I've traveled many roads and seen wonders beyond imagination...",
        "In my view, the situation calls for careful deliberation and patience.",
        "I would approach it with caution, weighing every option carefully.",
        "I am someone who values honesty above all else, driven by a deep curiosity.",
        "Right now I feel a mixture of hope and uncertainty, but I remain steadfast.",
    ]

    configs = ["vllm-awq-baseline", "vllm-awq-highmem"]
    for cfg in configs:
        test_id = f"{cfg}_concurrency-sweep_c4_run1"
        out_path = Path(output_dir) / f"{test_id}_outputs.jsonl"
        cases = []
        for i in range(n):
            text = sample_inputs[i % len(sample_inputs)] + f" (scenario {i})"
            src_id = hashlib.md5(text.encode()).hexdigest()
            cases.append({
                "id": src_id,
                "source_id": src_id,
                "text_input": text,
                "output_text": sample_outputs[i % len(sample_outputs)] + f" [reply {i}]",
                "isl_tokens": rng.randint(80, 600),
                "osl_tokens": rng.randint(20, 90),
                "output_length_target": 64,
                "bot_name": bots[i % len(bots)],
            })
        with open(out_path, "w") as f:
            for c in cases:
                f.write(json.dumps(c) + "\n")
        print(f"[mock] wrote {n} output cases → {out_path}")


(output_path: str = "results/mock_test/samples/mock_gpu.jsonl", duration: int = 180):
    Path(output_path).parent.mkdir(parents=True, exist_ok=True)
    rng = random.Random(42)
    import time
    t0 = time.time()

    with open(output_path, "w") as f:
        for i in range(duration):
            row = {
                "ts": t0 + i,
                "gpu_index": 0,
                "gpu_util_pct": round(min(100, 60 + 30 * math.sin(i / 30) + rng.gauss(0, 5)), 1),
                "gpu_mem_used_mb": round(18000 + 500 * math.sin(i / 60) + rng.gauss(0, 100)),
                "gpu_mem_total_mb": 24576,
                "gpu_temp_c": round(65 + 10 * math.sin(i / 90) + rng.gauss(0, 1), 1),
                "gpu_power_w": round(250 + 40 * math.sin(i / 30) + rng.gauss(0, 10), 1),
                "gpu_sm_mhz": 2100,
                "cpu_pct": round(20 + 15 * math.sin(i / 45) + rng.gauss(0, 3), 1),
                "ram_used_mb": round(32000 + rng.gauss(0, 200)),
                "ram_total_mb": 65536,
                "disk_read_mbs": round(max(0, rng.gauss(0.5, 0.3)), 2),
                "disk_write_mbs": round(max(0, 5 + rng.gauss(0, 2)), 2),
                "net_sent_mbs": round(max(0, 30 + rng.gauss(0, 5)), 2),
                "net_recv_mbs": round(max(0, 2 + rng.gauss(0, 0.5)), 2),
            }
            f.write(json.dumps(row) + "\n")
    print(f"[mock] wrote {duration} samples → {output_path}")


if __name__ == "__main__":
    gen_mock_summary()
    gen_mock_gpu_samples()
    gen_mock_outputs()
    print("\nDone! Open dashboard/index.html and load results/mock_test/summary.jsonl")
