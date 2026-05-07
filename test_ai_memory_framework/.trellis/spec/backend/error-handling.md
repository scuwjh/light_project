# Error Handling

> How errors are handled in this project.

---

## Overview

This project uses two distinct error handling strategies depending on the context:

1. **Batch/Benchmark mode** — Collect errors and continue (don't stop the pipeline)
2. **Validation/Setup mode** — Fail fast with clear error messages

All models use Pydantic with `extra="forbid"` to catch unexpected fields at deserialization time.

---

## Error Types

### Built-in Exceptions (Preferred)

The project does **not** define custom exception classes. Use built-in exceptions:

| Exception | When to Use |
|-----------|-------------|
| `RuntimeError` | Service not ready, configuration errors, unexpected state |
| `ValueError` | Invalid input parameters, malformed data |
| `HTTPError` (via `response.raise_for_status()`) | HTTP API call failures |

### Pydantic Validation Errors

All data models use strict validation. From `src/experiment_protocol/models.py:8-9`:

```python
class ProtocolModel(BaseModel):
    model_config = ConfigDict(extra="forbid")
```

Real model example from `src/experiment_protocol/models.py:12-21`:

```python
class TurnRecord(ProtocolModel):
    turn_id: str
    turn_index: int
    role: Literal["user", "assistant"]
    content: str
    start_message_index: int | None = None
    end_message_index: int | None = None
    timestamp_ms: float | None = None
    end_timestamp_ms: float | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)
```

---

## Error Handling Patterns

### Pattern 1: Collect-and-Continue (Batch Operations)

Used in write passes and bulk operations. Errors are appended to a list and the pipeline continues.

Real example from `src/framework_adapters/mem0_adapter.py:197-241`:

```python
def write_conversation(self, conversation: dict[str, Any]) -> dict[str, Any]:
    self._ensure_configured()
    payloads = self._build_payloads(conversation)
    runtime_user_id = self._build_runtime_user_id(conversation)
    errors: list[str] = []
    added_count = 0
    write_events: list[dict[str, Any]] = []
    for index, payload in enumerate(payloads, start=1):
        event = {"sequence": index, "messages": payload}
        try:
            response = self.requests.post(
                f"{self.base_url}/memories",
                json={"messages": payload, "user_id": runtime_user_id, ...},
                timeout=90,
            )
            response.raise_for_status()
            event["response"] = response.json()
            event["status"] = "ok"
            added_count += 1
        except Exception as exc:  # noqa: BLE001
            errors.append(f"#{index}:{exc}")
            event["status"] = "error"
            event["error"] = str(exc)
        write_events.append(event)
    return {
        "conversation_id": conversation.get("conversation_id"),
        "input_count": len(payloads),
        "added_count": added_count,
        "error_count": len(errors),
        "errors": errors[:50],  # Cap at 50
        "write_events": write_events,
    }
```

Same pattern in EverMemOS adapter (`src/framework_adapters/evermemos_adapter.py:145-166`):

```python
for index, item in enumerate(stream, start=1):
    event = {"sequence": index, "role": item["role"], "content": item["content"]}
    try:
        count = self._post_msg(group_id, group_name, index, item["role"], item["content"], create_time)
        trigger_count += count
        event["status"] = "ok"
    except Exception as exc:  # noqa: BLE001
        errors.append(f"#{index}:{exc}")
        event["status"] = "error"
        event["error"] = str(exc)
```

Error aggregation in runner (`src/runners/write_runner.py:23-42`):

```python
def _collect_errors(conversation_results: list[dict[str, Any]]) -> list[dict[str, Any]]:
    errors: list[dict[str, Any]] = []
    for item in conversation_results:
        if item.get("error_count"):
            errors.append({
                "conversation_id": item.get("conversation_id"),
                "row_index": item.get("row_index"),
                "errors": item.get("errors", []),
            })
    return errors
```

**When to use**: Write passes, retrieval passes, any batch operation where partial success is acceptable.

### Pattern 2: Fail-Fast (Validation and Setup)

Used for service health checks, configuration validation, and pre-condition checks.

Real example from `src/framework_adapters/mem0_adapter.py:132-134`:

```python
def check_ready(self) -> None:
    response = self.requests.get(f"{self.base_url}/health", timeout=5)
    response.raise_for_status()  # Raises HTTPError immediately
```

Same in EverMemOS (`src/framework_adapters/evermemos_adapter.py:58-60`):

```python
def check_ready(self) -> None:
    response = self.requests.get(f"{self.base_url}/health", timeout=5)
    response.raise_for_status()
```

**When to use**: `check_ready()`, `prepare_write()`, argument validation in CLI entry points.

### Pattern 3: Graceful Degradation (Optional Features)

For operations where the feature is non-critical (e.g., custom prompt configuration that can fall back to defaults).

**When to use**: Custom prompt injection, optional service configuration.

---

## API Error Responses

### Framework Adapter Return Format

Adapters return structured dicts, not exceptions, for batch results:

```python
# Successful write (from mem0_adapter.py return value)
{
    "conversation_id": "conv_a1b2c3d4",
    "error_count": 0,
    "errors": [],
    "added_count": 42,
    "write_events": [{"sequence": 1, "status": "ok", ...}]
}

# Partial failure
{
    "conversation_id": "conv_a1b2c3d4",
    "error_count": 3,
    "errors": ["#5: Connection timeout", "#12: HTTP 500", "#30: HTTP 500"],
    "added_count": 39,
}
```

### HTTP Timeout Constants

| Operation | Timeout | Source |
|-----------|---------|--------|
| Write operations | 90 seconds | `mem0_adapter.py:218` |
| Retrieve operations | 30 seconds | Adapter default |
| Configuration calls | 20 seconds | Adapter default |
| Health checks | 5 seconds | `mem0_adapter.py:133` |

---

## Common Mistakes

### 1. Raising exceptions in batch loops

```python
# BAD: Stops entire benchmark on first error
for conv in conversations:
    result = adapter.write_conversation(conv)  # Unhandled exception kills the loop

# GOOD: Collect errors and continue (real pattern from mem0_adapter.py)
errors: list[str] = []
for index, payload in enumerate(payloads, start=1):
    try:
        response = self.requests.post(url, json=payload, timeout=90)
        response.raise_for_status()
    except Exception as exc:  # noqa: BLE001
        errors.append(f"#{index}:{exc}")
```

### 2. Swallowing errors silently

```python
# BAD: Error is lost
try:
    do_something()
except:
    pass

# GOOD: At minimum, append to error list
except Exception as exc:
    errors.append(str(exc))
```

### 3. Not checking service readiness

Always call `adapter.check_ready()` before starting write/retrieve operations. A service that's down will produce meaningless errors for every single operation.
