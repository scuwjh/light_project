# Logging Guidelines

> How logging is done in this project.

---

## Overview

This project uses **lightweight logging** — the codebase primarily relies on:

1. **Print + Rich** for CLI progress output (`tqdm` progress bars, `rich` console)
2. **Structured JSON output** for experiment results (not traditional logging)
3. **Minimal `logging` module usage** — only in service-side code (mem0_server, memU_server)

The project is a **batch benchmarking tool**, not a long-running service, so logging is simpler than typical backend applications.

---

## Log Levels

### For CLI Tools (run_*.py)

| Level | When to Use | Example |
|-------|-------------|---------|
| `click.echo()` | Normal status output | `"summary_file = results.json"` |
| `tqdm` | Progress bars for loops | Iterating over conversations |
| `cprint()` (rich) | Colored status info | `"rows_read: 1234"` |
| `print(f"⚠️ ...")` | Warnings | `"Skipping empty conversation"` |

### For Service Code (mem0_server, memU_server)

Follow standard Python `logging` levels:

| Level | When to Use |
|-------|-------------|
| `DEBUG` | Detailed request/response tracing (development only) |
| `INFO` | Service startup, configuration loaded, request handled |
| `WARNING` | Deprecated config, retry attempts, fallback to defaults |
| `ERROR` | Failed API calls, database connection errors |
| `CRITICAL` | Service cannot start, unrecoverable state |

---

## Structured Logging

### Experiment Results (Primary "Logging")

Experiment results are structured JSON files, not log entries. Written via `write_json()` from `src/experiment_protocol/io.py:8-10`:

```python
def write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
```

Example result structure:
```json
{
  "experiment_unit": "mem0__gpt-4o-mini__user_only",
  "conversation_count": 42,
  "errors": [
    {"conversation_id": "conv_abc123", "errors": ["#5: HTTP 503"]}
  ]
}
```

### Service Logs

Service logs go to `logs/services/` directory:

```
logs/services/
├── mem0_server.log
├── evermemos.log
├── memu_server.log
└── ...
```

Managed by `scripts/services/start_*.sh` with `--log-file` flag.

---

## What to Log

### In Benchmark Code

- **Progress**: Number of items processed, estimated time remaining (via `tqdm`)
- **Errors**: All failures during write/retrieve passes, collected in result JSON
- **Configuration**: Which framework, model, ingest_mode, and prompt version are active
- **Timing**: Per-operation timing for performance analysis
- **Output paths**: Final file locations for downstream consumption

### Real Progress Output Patterns

From `run_llm_log_replay_compare.py:425-428` — tqdm with ThreadPoolExecutor:

```python
progress = tqdm(total=len(selected_rows), desc=f"replay | {model_name}", unit="sample")
for future in as_completed(future_map):
    sample_records.append(future.result())
    progress.update(1)
progress.close()
```

From `run_fact_prompt_lab.py:178-184` — concurrent task progress:

```python
with ThreadPoolExecutor(max_workers=task_workers) as executor:
    future_map = {
        executor.submit(run_one, prompt_file, model_name, combo_index): combo_index
        for prompt_file, model_name, combo_index in combos
    }
    for future in as_completed(future_map):
        ordered_results[future_map[future]] = future.result()
```

From `run_llm_log_replay_compare.py:455-458` — final summary output:

```python
click.echo(f"summary_file = {summary_file.as_posix()}")
click.echo(f"samples_file = {samples_file.as_posix()}")
click.echo(f"selected_count = {len(sample_records)}")
click.echo(f"error_count = {summary_payload['error_count']}")
```

From `run_fact_prompt_lab.py:84-85` — command result output:

```python
click.echo(f"Prepared fact cases: {target}")
click.echo(f"fact_case_count = {len(fact_cases)}")
```

From `run_abtest_chat_stats.py:110-128` — colored status via cprint:

```python
cprint(f"path: {path.as_posix()}", style="cyan")
cprint(f"rows_read: {rows_read}", style="cyan")
cprint(f"user_bot_pair_count: {len(pair_stats)}", style="cyan")
```

### In Service Code

- **Startup**: Service initialized, config loaded, dependencies connected
- **Requests**: API endpoint called (method + path, not full body)
- **Errors**: Stack traces for unexpected failures

---

## What NOT to Log

### Never Log These

- **API keys** (`LLM_API_KEY`, `DASHSCOPE_API_KEY`, etc.)
- **Full conversation content** in service logs (data may contain PII)
- **Internal model responses** at scale (too verbose, use debug mode)
- **Database credentials**

### Redaction Pattern

```python
# When logging configuration, mask sensitive values
safe_config = {k: ("***" if "key" in k.lower() or "secret" in k.lower() else v)
               for k, v in config.items()}
```

---

## Common Patterns

### CLI Progress with tqdm

```python
from tqdm import tqdm

for conversation in tqdm(conversations, desc="Writing conversations"):
    try:
        adapter.write_conversation(conversation)
    except Exception as exc:
        errors.append(str(exc))
```

### Batch Summary Output

```python
# At the end of a batch operation
click.echo(f"✅ Write complete: {success_count}/{total} conversations")
if errors:
    click.echo(f"❌ {len(errors)} errors (first 5):")
    for err in errors[:5]:
        click.echo(f"  - {err}")
```

### LLM Debug Log (mock_full_chat)

`mock_full_chat` records every LLM call to `mock_full_chat/logs/llm_debug.jsonl`.
Format is intentionally aligned with `light_memory/logs/prompt_debug_svr.jsonl`.

**Key fields:**

```python
record = {
    "timestamp": datetime.now(timezone.utc).isoformat(),
    "log_id": str(uuid.uuid4()),
    "status": "success | error",
    "stage": "chat_generation | query_generation",  # distinguishes the two call sites
    "model": model_name,
    "base_url": api_base,
    "duration_ms": round(duration_ms, 2),
    "context": {
        "session_key": "...",
        "user_id": "...",
        "assistant_id": "...",
        "msg_cursor": 5,
        "query_mode": "single",
        "with_memory": True,   # only in chat_generation stage
    },
    "request": {"messages": [...]},   # full messages list including system prompt
    "response": {"content": "...", "usage": {...}},
    # "error": {"type": "...", "message": "..."}  — only on failure
}
```

**Debug tip**: `request.messages[0].content` is the system prompt — if memories are not injected, the content won't differ between `with_memory=True` and `with_memory=False` calls.
When `summary` is non-null, `_build_memory_prompt()` prepends a `[Context Summary]` section before `[Relevant memories from past conversations]` in the system prompt. Check `system_prompt_with_memory` in the `/api/chat/fetch` response to verify.

**Write pattern**: synchronous `open("a")` append in `finally` block so errors are also logged.
`_log_llm_call()` swallows its own write failures silently (logs a warning) to avoid masking the original LLM error.

**Related project**: `light_memory` (`/data/shi/online/release/light_memory/`) uses the same JSONL format.
Its `AsyncJsonlLogger` is at `services/light-mem0/mem0/llms/logging.py`.
