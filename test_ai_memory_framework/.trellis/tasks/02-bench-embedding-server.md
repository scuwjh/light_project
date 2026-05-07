# Task: Embedding Server Benchmark Tool

## Goal
Create a benchmark script to stress-test self-deployed vLLM embedding servers. Measure latency distributions (avg, p10, p50, p90, p99, max), QPS, and error rates under different concurrency levels. Support YAML config for batch-testing multiple models/dimensions without manual intervention.

## Background
The memory-api retrieve endpoint is bottlenecked by external embedding API calls (Voyage AI / DashScope). Plan is to self-deploy embedding models via vLLM. This tool validates that a local vLLM deployment meets latency/throughput requirements before integrating it into the retrieve pipeline.

## Scope
- **In scope**: benchmark script, YAML config, test data sampling, vLLM process lifecycle management
- **Out of scope**: modifying memory-api code, integrating new embedding provider into MemU

## Design

### Files to Create
1. `scripts/bench_embedding_server.py` — CLI entry point (Click), delegates to `src/`
2. `src/embedding_bench/runner.py` — core benchmark logic (asyncio + aiohttp)
3. `src/embedding_bench/schema.py` — Pydantic models for config and results
4. `src/embedding_bench/data_sampler.py` — sample test queries from project JSONL data
5. `scripts/bench_embedding_config.example.yaml` — example YAML config

### YAML Config Structure
```yaml
defaults:
  concurrency: [5, 10, 30, 50]
  duration: 30
  warmup_requests: 5
  startup_timeout: 300
  data_file: scripts/bench_embedding_queries.json
  output_file: outputs/bench_embedding_results.jsonl

groups:
  - name: "Qwen3-4B-dim512"
    vllm_command: &qwen3_cmd >-
      vllm serve /data3/public/models/Qwen3-Embedding-4B
      --runner pooling --host 0.0.0.0 --port 8991
      --trust-remote-code --gpu-memory-utilization 0.92
      --max-model-len 8192
    url: http://localhost:8991/v1/embeddings
    model: Qwen3-Embedding-4B
    dimensions: 512

  - name: "Qwen3-4B-dim1024"
    vllm_command: *qwen3_cmd
    url: http://localhost:8991/v1/embeddings
    model: Qwen3-Embedding-4B
    dimensions: 1024
```

### Execution Flow
```
For each group in config:
  1. If vllm_command differs from previous group → kill old process, start new one, wait for health check
  2. If vllm_command same as previous → reuse running server (safe: no stateful KV cache for pooling models)
  3. Send warmup_requests, discard results
  4. For each concurrency level:
     a. Create N async workers
     b. Each worker loops: pick random text from sample pool → POST /v1/embeddings → record latency
     c. Run for `duration` seconds
     d. Collect stats: avg, p10, p50, p90, p99, max, QPS, error_rate
  5. Print terminal table for this group
  6. Append one JSONL line per group to output_file
```

### Key Decisions
- **vLLM reuse is safe**: pooling models have no KV cache accumulation, GPU memory is pre-allocated, no fragmentation over time
- **Warmup excluded**: first N requests discarded to avoid CUDA JIT compilation noise
- **JSONL output**: each run appends one line, easy to accumulate across experiments
- **dimensions**: passed in request body, only truncates output — no model reload needed

### Output Format
Terminal table per group:
```
Group: Qwen3-4B-dim512
+----------+--------+------+------+------+------+------+-------+--------+
| concur   | total  | avg  | p10  | p50  | p90  | p99  |  max  |  QPS   |
+----------+--------+------+------+------+------+------+-------+--------+
|    5     |  1500  | 12ms | 8ms  | 11ms | 18ms | 25ms | 45ms  | 420.3  |
|   10     |  2800  | 15ms | 9ms  | 14ms | 22ms | 30ms | 55ms  | 650.1  |
+----------+--------+------+------+------+------+------+-------+--------+
```

JSONL line structure:
```json
{
  "timestamp": "2026-04-20T15:30:00",
  "group_name": "Qwen3-4B-dim512",
  "model": "Qwen3-Embedding-4B",
  "dimensions": 512,
  "vllm_command": "...",
  "results": [
    {"concurrency": 5, "total": 1500, "successful": 1500, "failed": 0, "avg_ms": 12.3, "p10_ms": 8.1, "p50_ms": 11.2, "p90_ms": 18.4, "p99_ms": 25.1, "max_ms": 45.2, "qps": 420.3, "error_rate": 0.0}
  ]
}
```

### Data Sampling
- Source: `data/accursh_chat_records_1773973684816.jsonl` (has 3400+ user text messages)
- Filter: `len(text) > 3`
- Sample ~300 texts covering natural length distribution
- Save as `scripts/bench_embedding_queries.json`

## Acceptance Criteria
- [ ] `scripts/bench_embedding_server.py --config <yaml>` runs all groups sequentially
- [ ] vLLM process auto-started/stopped per group (reused when command identical)
- [ ] Warmup requests excluded from statistics
- [ ] Terminal shows formatted table with avg/p10/p50/p90/p99/max/QPS per concurrency level
- [ ] Results appended as JSONL to output file
- [ ] Test data sampled from project data, filtered for len > 3
- [ ] Follows project conventions: Click CLI, pathlib, `from __future__ import annotations`
