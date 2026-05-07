# Logging Guidelines

> How logging is done in this project.

---

## Overview

The project uses Python’s standard `logging` module with a single shared format. Logs are written to stdout and optionally to a timed-rotating file. Every request is tagged with a `log_id` injected via a `ContextVar` (`log_support.py`).

---

## Log Levels

| Level | When to use | Example |
|-------|-------------|---------|
| `DEBUG` | Verbose internals (rarely used) | — |
| `INFO` | Request start/end, successful operations | `"write request finished duration_s=..."` (`server.py`) |
| `WARNING` | Invalid client input, recoverable issues | `"write request invalid: ..."` (`server.py`) |
| `ERROR` | Unexpected failures after which an alert is sent | `logger.exception("write_memory failed")` (`server.py`) |

---

## Structured Logging

Format (`log_support.py` line 71):

```
%(asctime)s [%(log_id)s] %(levelname)s [%(name)s] %(message)s
```

- `log_id` is bound per request via `bind_log_id()` decorator.
- Request/response bodies are serialized with `json.dumps(..., ensure_ascii=False)` (`server.py` `_dump_log_payload`).
- Chain timing is emitted as a JSON payload: `logger.info("%s chain timing=%s", api_name, payload)`.

---

## What to Log

- Request received (key fields: `user_id`, `assistant_id`, `group_id`, `msg_count`).
- Request/response bodies at `INFO` level.
- Total duration and per-stage timing snapshots.
- Prompt changes between write requests (`mem0_runtime.py` `_warn_if_prompt_changed`).
- LLM request/response logs are written by `light-mem0` to `request_response_log_path` (e.g., `./logs/mem0_llm_log.jsonl`).

---

## What NOT to Log

| Item | Rule | Rationale |
|------|------|-----------|
| **Secrets / API keys** | NEVER log `api_key`, `fs_token`, DB passwords, or LLM credentials | Security; tokens rotate rarely and are high-value |
| **PII** | Avoid logging raw message content at scale if possible; if required, use `DEBUG` | Privacy compliance |
| **`bot_prompt` / `fact_input_mode` in vector metadata** | Do NOT persist these in vector-store metadata; they are inference-only fields | Prevents prompt leakage and metadata bloat (see `AGENTS.md`) |

### Anti-pattern example (DO NOT DO THIS)

```python
# BAD — leaks secrets into logs
logger.info("llm config=%s", conf.mem0.llm.config)
```

### Correct pattern

```python
# GOOD — logs only safe identifiers
logger.info("llm model=%s base_url=%s", conf.mem0.llm.config.model, conf.mem0.llm.config.openai_base_url)
```

---

## Common Mistakes

| Mistake | Fix |
|---------|-----|
| Logging full config objects or exceptions with embedded secrets | Explicitly cherry-pick safe fields before logging |
| Forgetting to add `LogIdFilter` to new handlers | Always append the filter so `%(log_id)s` resolves |
| Writing `bot_prompt` into vector metadata | Strip it before metadata persistence; use it only during LLM inference |
