#!/usr/bin/env python3
"""Generate transposed CSV: metrics as rows, configs as columns, diff as extra columns."""

import csv
import json
import os

BASE = "/data/$(whoami)/llm_framework_benchmark/tensorRT-LLM/trtllm-bench-prod/results/lakeAGI_fsft.f2k.chaiapi_pref_v1.3.1.e1.dpo.pref.s180.v1.3.1.e1.pk32_175.s12.8.r3.r32.e1"
OUT = "/data/$(whoami)/llm_framework_benchmark/tensorRT-LLM/trtllm-bench-prod/analysis_lakeAGI"
os.makedirs(OUT, exist_ok=True)

CONCURRENCIES = [1, 4, 8, 16, 32, 64]
METRICS = [
    ("吞吐量 (tok/s)", "throughput"),
    ("平均延迟 (s)", "avg_latency"),
    ("TTFT (s)", "time_to_first_token"),
    ("P50 延迟 (s)", "p50_latency"),
    ("P90 延迟 (s)", "p90_latency"),
    ("P99 延迟 (s)", "p99_latency"),
    ("请求吞吐量 (req/s)", "request_throughput"),
]


def load(cx, fname):
    path = os.path.join(BASE, f"C{cx}", fname)
    if not os.path.exists(path):
        return None
    with open(path) as f:
        return json.load(f)


def r4(v):
    return round(v, 4) if v is not None else ""


def pct(n, b):
    return f"{round((n - b) / b * 100, 2)}%" if b else ""


def dif(n, b):
    return round(n - b, 4) if b is not None else ""


def write_csv(filename, col_groups, col_data):
    """
    col_groups: list of groups, each group is:
        {"cols": [col_name, ...], "base": base_col_name or None}
    Produces value columns only (no diff columns in table).
    Returns diff summary dict for text reporting.
    """
    final_cols = []
    for g in col_groups:
        final_cols.extend(g["cols"])

    rows = []
    for label, key in METRICS:
        row = {"指标": label}
        for g in col_groups:
            for col in g["cols"]:
                v = col_data.get(col, {}).get(key)
                row[col] = r4(v) if v is not None else ""
        rows.append(row)

    fieldnames = ["指标"] + final_cols
    with open(os.path.join(OUT, filename), "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=fieldnames, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)
    print(f"✓ {filename}")


# ─────────────────────────────────────────────
# 01. Default Server – concurrency scaling (base = C1)
# ─────────────────────────────────────────────
col_data = {}
for cx in CONCURRENCIES:
    d = load(cx, "default_server.json")
    r = d["results"][0]
    col_data[f"C{cx}"] = {k: r[k] for _, k in METRICS}

write_csv(
    "01_default_server_concurrency_scaling.csv",
    [{"cols": [f"C{cx}" for cx in CONCURRENCIES], "base": "C1"}],
    col_data,
)

# ─────────────────────────────────────────────
# 02. Tensor Parallel Size (TP=1 base, TP=2 new)
# ─────────────────────────────────────────────
col_data = {}
groups = []
for cx in CONCURRENCIES:
    d = load(cx, "tensor_parallel_size_server.json")
    for r in d["results"]:
        tp = r["config"]["tensor_parallel_size"]
        col = f"C{cx} TP={tp}"
        col_data[col] = {k: r[k] for _, k in METRICS}
    groups.append({"cols": [f"C{cx} TP=1", f"C{cx} TP=2"], "base": f"C{cx} TP=1"})

write_csv("02_tensor_parallel_analysis.csv", groups, col_data)

# ─────────────────────────────────────────────
# 03. Pipeline Parallel Size (PP=1 base, PP=2 new)
# ─────────────────────────────────────────────
col_data = {}
groups = []
for cx in CONCURRENCIES:
    d = load(cx, "pipeline_parallel_size_server.json")
    for r in d["results"]:
        pp = r["config"]["pipeline_parallel_size"]
        col = f"C{cx} PP={pp}"
        col_data[col] = {k: r[k] for _, k in METRICS}
    groups.append({"cols": [f"C{cx} PP=1", f"C{cx} PP=2"], "base": f"C{cx} PP=1"})

write_csv("03_pipeline_parallel_analysis.csv", groups, col_data)

# ─────────────────────────────────────────────
# 04. KV Cache Fraction (0.8 base)
# ─────────────────────────────────────────────
fracs = [0.8, 0.9, 0.95]
col_data = {}
groups = []
for cx in CONCURRENCIES:
    d = load(cx, "kv_cache_config_server.json")
    by_frac = {r["config"]["kv_cache_fraction"]: r for r in d["results"]}
    cols = []
    for frac in fracs:
        col = f"C{cx} KV={frac}"
        col_data[col] = {k: by_frac[frac][k] for _, k in METRICS}
        cols.append(col)
    groups.append({"cols": cols, "base": f"C{cx} KV=0.8"})

write_csv("04_kv_cache_analysis.csv", groups, col_data)

# ─────────────────────────────────────────────
# 05. Max Batch Size (BS=8 base)
# ─────────────────────────────────────────────
batch_sizes = [8, 16, 32]
col_data = {}
groups = []
for cx in CONCURRENCIES:
    d = load(cx, "max_batch_size_server.json")
    by_bs = {r["config"]["max_batch_size"]: r for r in d["results"]}
    cols = []
    for bs in batch_sizes:
        col = f"C{cx} BS={bs}"
        col_data[col] = {k: by_bs[bs][k] for _, k in METRICS}
        cols.append(col)
    groups.append({"cols": cols, "base": f"C{cx} BS=8"})

write_csv("05_max_batch_size_analysis.csv", groups, col_data)

# ─────────────────────────────────────────────
# 06. Max Num Tokens (1024 base)
# ─────────────────────────────────────────────
token_sizes = [1024, 2048]
col_data = {}
groups = []
for cx in CONCURRENCIES:
    d = load(cx, "max_num_tokens_server.json")
    by_tok = {r["config"]["max_num_tokens"]: r for r in d["results"]}
    cols = []
    for tok in token_sizes:
        col = f"C{cx} tok={tok}"
        col_data[col] = {k: by_tok[tok][k] for _, k in METRICS}
        cols.append(col)
    groups.append({"cols": cols, "base": f"C{cx} tok=1024"})

write_csv("06_max_num_tokens_analysis.csv", groups, col_data)

# ─────────────────────────────────────────────
# 07. Max Beam Width (beam=1 only)
# ─────────────────────────────────────────────
col_data = {}
for cx in CONCURRENCIES:
    d = load(cx, "max_beam_width_server.json")
    r = d["results"][0]
    col_data[f"C{cx} beam=1"] = {k: r[k] for _, k in METRICS}

write_csv(
    "07_max_beam_width_analysis.csv",
    [{"cols": [f"C{cx} beam=1" for cx in CONCURRENCIES], "base": None}],
    col_data,
)

# ─────────────────────────────────────────────
# 08. Max Seq Len (C1 only)
# ─────────────────────────────────────────────
d = load(1, "max_seq_len_server.json")
r = d["results"][0]
col_data = {"C1 seq=4096": {k: r[k] for _, k in METRICS}}
write_csv(
    "08_max_seq_len_analysis.csv", [{"cols": ["C1 seq=4096"], "base": None}], col_data
)

# ─────────────────────────────────────────────
# 00. All benchmarks summary
# ─────────────────────────────────────────────
all_data = {}
all_cols = []


def collect(cx, fname, label_fn):
    d = load(cx, fname)
    if not d:
        return
    for r in d["results"]:
        cfg = {k: v for k, v in r["config"].items() if k != "concurrency"}
        cfg_str = "; ".join(f"{k}={v}" for k, v in cfg.items()) if cfg else "default"
        col = f"C{cx} {label_fn(cfg_str)}"
        all_cols.append(col)
        all_data[col] = {k: r[k] for _, k in METRICS}


for cx in CONCURRENCIES:
    collect(cx, "default_server.json", lambda s: "default")
    collect(cx, "tensor_parallel_size_server.json", lambda s: s)
    collect(cx, "pipeline_parallel_size_server.json", lambda s: s)
    collect(cx, "kv_cache_config_server.json", lambda s: s)
    collect(cx, "max_batch_size_server.json", lambda s: s)
    collect(cx, "max_beam_width_server.json", lambda s: s)
    collect(cx, "max_num_tokens_server.json", lambda s: s)
collect(1, "max_seq_len_server.json", lambda s: s)

write_csv("00_all_benchmarks_summary.csv", [{"cols": all_cols, "base": None}], all_data)

print(f"\n共生成 9 个 CSV 文件 → {OUT}")
