# LLM Debug Logs & URL State Routing for mock_full_chat

**Date**: 2026-04-21
**Status**: Approved
**Scope**: `mock_full_chat/server.py` + `mock_full_chat/static/index.html`

---

## Background

When annotators run A/B comparison tests (with-memory vs without-memory), retrieved memories are injected into the system prompt but the LLM response sometimes shows no difference. There is no way to inspect the raw request/response sent to the LLM to diagnose whether the issue is in the prompt engineering or the retrieval pipeline.

Additionally, sharing a specific test state (session + message + mode) with teammates requires screenshotting — the URL doesn't encode any navigation state.

## Feature 1: LLM Debug Logs (JSONL)

### Design

- **File**: `mock_full_chat/logs/llm_debug.jsonl` (gitignored)
- **Write mode**: synchronous append (low concurrency, simplicity over async)
- **Covers all LLM call sites**:
  - `_call_llm()` → stage `"chat_generation"`
  - `_generate_llm_query()` → stage `"query_generation"`

### Record Schema

```json
{
  "timestamp": "ISO 8601 with timezone",
  "log_id": "uuid4",
  "status": "success | error",
  "stage": "chat_generation | query_generation",
  "model": "model name from config",
  "base_url": "API base URL",
  "duration_ms": 2345.67,

  "context": {
    "session_key": "session identifier",
    "user_id": "user id",
    "assistant_id": "assistant id",
    "msg_cursor": 5,
    "query_mode": "single | prefixed | window_generic | window_named | llm_generated",
    "with_memory": true
  },

  "request": {
    "messages": [
      {"role": "system", "content": "full system prompt"},
      {"role": "user", "content": "..."},
      {"role": "assistant", "content": "..."}
    ]
  },

  "response": {
    "content": "LLM reply text",
    "usage": { "prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0 }
  },

  "error": { "type": "ErrorClass", "message": "..." }
}
```

**Key fields for debugging**:
- `request.messages[0].content` — the full system prompt, shows whether memories were actually injected
- `context.with_memory` — distinguishes left (no memory) vs right (with memory) column calls
- `stage` — distinguishes dialogue generation vs query generation calls

### Implementation

- New helper function `_log_llm_call(stage, context, messages, response, duration, error)` in `server.py`
- Called at the end of `_call_llm()` and `_generate_llm_query()`
- Creates `logs/` directory on first write if needed
- Format aligned with `light_memory/logs/prompt_debug_svr.jsonl` for familiarity

## Feature 2: URL Hash State Routing

### Design

- **Mechanism**: `location.hash` fragment (no server round-trip, no page reload)
- **Format**: `#mode=chat&session=xxx&msg=3&qmode=single&ctx=5&bae=name&user=name`

### State-to-URL Mapping

| JS State Field      | URL Param | Example               | Trigger                |
|---------------------|-----------|------------------------|------------------------|
| `appMode`           | `mode`    | `chat` / `retrieve`    | Tab switch             |
| `activeSessionKey`  | `session` | `v3_3_2__xxx`          | Session selection      |
| `selectedMsgIndex`  | `msg`     | `3`                    | Message click          |
| `baeName`           | `bae`     | character name         | Session load           |
| `userName`          | `user`    | user name              | Session load           |
| `contextWindow`     | `ctx`     | `5`                    | Context window change  |
| retrieve query mode | `qmode`   | `single` / `window_generic` | Mode selector change |

### Implementation

1. **State → URL** (`pushStateToHash()`):
   - Called after every state mutation
   - Builds hash string from current state, updates `location.hash`

2. **URL → State** (`restoreStateFromHash()`):
   - Called on page load and `hashchange` event
   - Parses hash with `URLSearchParams`
   - **Restoration order** (sequential, respecting async dependencies):
     1. `mode` → switch tab
     2. `session` → load session messages (await)
     3. `msg` → select message
     4. Other params → apply settings

3. **Behavior on restore**:
   - Restores selection state only, does NOT auto-trigger fetch/retrieve
   - User must click the action button to execute

## Related Projects

- **light_memory** (`/data/shi/online/release/light_memory/`): the memory API server, has mature JSONL logging in `logs/prompt_debug_svr.jsonl`
- **light-mem0** (`services/light-mem0/`): submodule with `AsyncJsonlLogger` implementation
- Log field format intentionally aligned with light_memory for cross-project consistency
