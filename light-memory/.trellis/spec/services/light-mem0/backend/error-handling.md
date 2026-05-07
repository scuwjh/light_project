# Error Handling

> How errors are handled in this project.

---

## Overview

Errors are handled at three layers:
1. **API layer** (`server.py`): catches exceptions and maps them to HTTP status codes.
2. **Runtime layer** (`mem0_runtime.py`): catches downstream errors, emits alerts, and performs rollback.
3. **Alerting layer** (`alerting.py`): sends throttled notifications for critical failures.

---

## Error Types

There are no custom exception classes. The project uses built-in exceptions with descriptive messages:

- `ValueError` — invalid request parameters or business-rule violations.
- `RuntimeError` — service misconfiguration or initialization failures.
- `FileNotFoundError` — missing config or prompt files.
- `KeyError` — missing required nested config keys (validated early in `config.py`).

---

## Error Handling Patterns

### API handlers (`server.py`)

```python
try:
    resp = await runtime.write(req)
    ...
except ValueError as exc:
    logger.warning("write request invalid: %s", exc)
    raise HTTPException(status_code=400, detail=str(exc)) from exc
except Exception as exc:
    _alert_api_exception("memory_write", req, exc)
    logger.exception("write_memory failed")
    raise HTTPException(status_code=500, detail=str(exc)) from exc
finally:
    reset_request_timing(timing_token)
```

### Runtime rollback (`mem0_runtime.py`)

When timeline creation fails after vector write, the runtime attempts dual rollback:
- Rollback SQLite (`timeline_store.delete_timeline_memory`)
- Rollback vector store (`memory.delete_timeline_memory`)

### Startup failure (`server.py` lifespan)

If `runtime.startup()` fails, the service:
1. Emits a startup alert.
2. Shuts down the alert manager.
3. Re-raises so the process exits rather than serving in a broken state.

---

## API Error Responses

All errors are returned as FastAPI default JSON:

```json
{
  "detail": "human-readable error message"
}
```

- `400` — client input error (e.g., missing `msgs`, invalid `retrieve_type`).
- `500` — server/internal error (e.g., LLM timeout, DB unreachable).

---

## Common Mistakes

| Mistake | Why it hurts | Fix |
|---------|--------------|-----|
| Swallowing exceptions without alerting | Failures go unnoticed in production | Always emit an alert for unexpected 500s |
| Raising `HTTPException` outside API layer | Leaks HTTP concepts into business logic | Raise `ValueError`/`RuntimeError` in runtime; convert in `server.py` |
| Missing `finally` to reset request timing | Timing context bleeds into the next request | Use `try/except/finally` with `reset_request_timing()` |
| Returning raw exception messages with secrets | May leak API keys or internal paths | Log full tracebacks; return only safe `detail` strings |
