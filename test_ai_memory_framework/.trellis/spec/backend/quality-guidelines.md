# Quality Guidelines

> Code quality standards for backend development.

---

## Overview

This project is a Poetry-managed Python 3.12+ project focused on AI memory framework evaluation and comparison. Quality is enforced through type safety (Pydantic), comprehensive testing (pytest, 160+ tests), and strict architectural patterns.

---

## Forbidden Patterns

### No Temporary Workarounds

- **Never** introduce temporary bypass entries, temporary commands, temporary patches, or session-only workarounds to fix a one-off problem.
- All fixes must go through the repository's **existing formal entry points and configurations**, so that others can reproduce, debug, start, and maintain along the same path.
- If an existing entry point has issues, fix the entry point itself — do not add an alternative "this-time-only" path.

> **Example**: When EverMemOS had a `milvus-minio` port conflict, the correct fix was to update the project's `docker compose` config for ports/service orchestration — NOT to temporarily `docker run` a standalone `minio` or `milvus` container.

### No Ad-hoc Container Commands

- **Never** use one-off `docker run` or manual container commands to start project services or dependencies for bug-fixing purposes.
- All containerized services **must** be started via trackable `docker compose` files within the repository, ensuring context, ports, volumes, and network configs are reusable and reviewable.
- If the existing compose config has issues, fix or add a clearly named compose file in the repo — do not assemble commands in the session to work around it.

### No Bare `except:` Clauses

- Always catch specific exceptions or use `except Exception as exc:`
- Use `# noqa: BLE001` comment if catching broad exceptions intentionally

---

## Required Patterns

### Streamlit Demo Constraints

For Streamlit-based demo pages in this repository (especially debug/comparison viewers), enforce the following product constraints:

1. **Layered, fine-grained filtering is required**
   - Do not stop at file-level selection only.
   - Provide at least one deeper filter layer (e.g., conversation/case/round-level) and content-scope filtering (facts/actions/memory/etc.) when applicable.

2. **"Export for LLM" is required**
   - Demo pages must support exporting the current view into an AI-friendly format (TXT/JSON/CSV as appropriate).
   - Export output should include enough context for offline LLM analysis (selected metadata + filtered payload), not just raw file names.

Rationale: these demos are used for iterative analysis with LLM copilots; coarse filtering and missing export paths slow down debugging and decision cycles.

### Batch Script Standard Arguments (REQUIRED)

All batch processing scripts **must** expose these three CLI arguments:

| Argument | Type | Default | Purpose |
|----------|------|---------|---------|
| `--workers` | `int` | `4` | 并发线程/进程数 |
| `--max-size` | `int` | `0` (不限) | 最多处理前 N 个顶层单元（session/file/case），0=全量 |
| `--no-resume` | flag | resume=`True` | 强制重跑已完成的条目（默认自动跳过） |

Resume **默认开启**。用 `--no-resume` 作为 opt-out，而非 `--resume` 作为 opt-in。

`--max-size` 用于快速冒烟和调试，`--workers` 控制吞吐。两者都必须有，不能只靠 `--limit`（`--limit` 是针对单个单元内部的行数限制，语义不同）。

```python
# GOOD — 标准写法
parser.add_argument("--workers", type=int, default=4, help="并发线程数，默认 4")
parser.add_argument("--max-size", type=int, default=0, dest="max_size",
                    help="最多处理前 N 个 session（0=不限）")
parser.add_argument("--no-resume", action="store_false", dest="resume", default=True,
                    help="强制重跑已完成的条目（默认自动跳过）")

sessions = dict(list(all_sessions.items())[:args.max_size] if args.max_size > 0 else all_sessions.items())
if args.resume:
    done_keys = load_done_keys()
```

```python
# BAD — 缺少标准参数，无法快速冒烟
parser.add_argument("--n", type=int, default=0)       # 语义不明
parser.add_argument("--resume", action="store_true")  # 默认关闭，每次都要手动加
# 或者完全没有 max-size，每次调试都要改代码
```

---

### tqdm for Progress Bars (REQUIRED)

All batch processing scripts **must** use `tqdm` for progress display. Manual `print`-based progress counters are forbidden.

**Why**: tqdm provides rate, ETA, and elapsed time automatically; manual counters require re-implementing the same math every time and look inconsistent.

```python
# GOOD
from tqdm import tqdm

with tqdm(total=len(tasks), desc="检索中", unit="条") as pbar:
    for future in as_completed(futures):
        result = future.result()
        pbar.update(1)
        if result.get("error"):
            pbar.set_postfix(errors=error_count)

# With ThreadPoolExecutor — wrap as_completed
futures = {executor.submit(fn, t): t for t in tasks}
for future in tqdm(as_completed(futures), total=len(futures), desc="batch retrieve"):
    ...
```

```python
# BAD — manual print progress
if done_count % 50 == 0:
    print(f"[{done_count}/{total}] rate={rate:.1f} ETA={eta:.0f}s")
```

**Install**: `tqdm` is a standard dep; add to `pyproject.toml` if not present.

---

### Poetry for Execution

- This repository is a Poetry project. All CLI commands default to `poetry run python ...` for execution.

### Python 3.12+ Features

- Use `from __future__ import annotations` at the top of every source file

Real examples from the codebase:
```python
# src/experiment_protocol/io.py:1
# src/experiment_protocol/ids.py:1
# src/shared_env.py:1
from __future__ import annotations
```

- Use modern type hint syntax: `list[str]` not `List[str]`, `dict[str, Any]` not `Dict[str, Any]`
- Use `X | Y` for unions instead of `Union[X, Y]`

### Pydantic Strict Models

All data models must use strict validation. From `src/experiment_protocol/models.py:8-44`:

```python
class ProtocolModel(BaseModel):
    model_config = ConfigDict(extra="forbid")  # Reject unknown fields


class TurnRecord(ProtocolModel):
    turn_id: str
    turn_index: int
    role: Literal["user", "assistant"]
    content: str
    metadata: dict[str, Any] = Field(default_factory=dict)  # Mutable defaults via Field


class WriteRunRecord(ProtocolModel):
    experiment_unit: str
    framework: str
    model_name: str
    ingest_mode: str
    conversation_count: int
    conversation_results: list[dict[str, Any]] = Field(default_factory=list)
    errors: list[dict[str, Any]] = Field(default_factory=list)
```

### Path Operations

Always use `pathlib.Path`, never `os.path`. Real examples:

```python
# src/shared_env.py:7
ROOT_ENV_FILE = Path(__file__).resolve().parents[1] / ".env"

# run_chat_jsonl_parallel_matrix.py:17
ROOT = Path(__file__).resolve().parent
```

### HTTP Client Injection

Adapters accept an injectable `requests_module` for testability. From `src/framework_adapters/mem0_adapter.py:35-50`:

```python
class Mem0Adapter(BaseBenchmarkAdapter):
    def __init__(
        self,
        args: Any,
        env_map: dict[str, str],
        model_name: str,
        ingest_mode: str,
        source_file: str | None = None,
        requests_module: Any = requests,
    ) -> None:
        super().__init__(framework="mem0", model_name=model_name, ingest_mode=ingest_mode)
        self.requests = requests_module  # Injectable for testing
```

Same pattern in EverMemOS adapter (`src/framework_adapters/evermemos_adapter.py:34-45`):

```python
class EverMemOSAdapter(BaseBenchmarkAdapter):
    def __init__(self, args: Any, model_name: str, ingest_mode: str,
                 source_file: str | None = None,
                 requests_module: Any = requests) -> None:
        super().__init__(framework="evermemos", model_name=model_name, ingest_mode=ingest_mode)
        self.requests = requests_module
```

---

## Testing Requirements

### Test Framework

- **pytest** with `pytest-datadir` for fixture data
- Tests mirror `src/` directory structure under `tests/`
- 160+ tests covering all modules

### Test Categories

| Category | Location | Purpose |
|----------|----------|---------|
| Unit tests | `tests/<module>/` | Test individual functions and classes |
| Integration tests | `tests/benchmark/` | End-to-end CLI command tests |
| Adapter tests | `tests/framework_adapters/` | Each adapter tested with mock HTTP |

### Required Test Patterns

1. **Mock HTTP with recording objects** — inject `requests_module` to record and assert calls

2. **Use DummyAdapter for runner tests** — mock adapter that returns simple fixed results

3. **Shared fixtures in `conftest.py`** — use `conftest.py` for shared test utilities (DummyAdapter, FakeResponse, etc.), not individual test files

### Running Tests

```bash
# Full suite
poetry run pytest tests/ -v

# Specific module
poetry run pytest tests/framework_adapters/test_mem0_adapter.py -v

# With coverage
poetry run pytest tests/ --cov=src --cov-report=term-missing
```

---

## Code Review Checklist

- [ ] All new files have `from __future__ import annotations` at the top
- [ ] Pydantic models use `extra="forbid"` (via `ProtocolModel` or `BenchmarkModel`)
- [ ] Mutable defaults use `Field(default_factory=...)` not `{}`
- [ ] HTTP calls use injected `requests_module` for testability
- [ ] Batch operations collect errors instead of raising (use `errors.append(f"#{index}:{exc}")`)
- [ ] File I/O uses `pathlib.Path` not `os.path`
- [ ] JSON writes use `ensure_ascii=False, indent=2, encoding="utf-8"`
- [ ] No business logic in `run_*.py` entry points — delegate to `src/`
- [ ] New adapters follow `BaseBenchmarkAdapter` interface exactly (see `src/framework_adapters/base.py:10-37`)
- [ ] Tests mirror `src/` structure under `tests/`
- [ ] No temporary workarounds or ad-hoc docker commands

## Before-Dev Process (CRITICAL)

### Read Specs Before Writing Any Code

`/trellis:before-dev` must be run **before the first line of code is written**, not after the design is done or during implementation. The spec read happens at the very start, not as an afterthought.

**Correct order**:
1. Receive task
2. Run `/trellis:before-dev` → read all relevant spec files
3. Design (brainstorm/plan)
4. Implement

**Wrong order** (recurring mistake):
1. Receive task
2. Brainstorm and design
3. Start implementing
4. Run `/trellis:before-dev` mid-way or skip it entirely

**Why it matters**: Specs contain coding conventions (e.g., `ThreadPoolExecutor + as_completed`, tqdm progress bars, collect-and-continue error handling) that must shape the design — not be retrofitted after the fact.

---

## External API Integration Rules

### Always Verify from the Actual OpenAPI Spec

When integrating with an external service (e.g., `light_memory`), **never infer API capabilities from existing project code**. Existing callers may only use a subset of the API, omit optional parameters, or be written for a different use case.

**Always fetch and read the actual OpenAPI spec first**:

```bash
curl -s http://<service-host>/openapi.json | python3 -m json.tool | grep -A 50 '"<endpoint>"'
# or check the full schema:
curl -s http://<service-host>/openapi.json | python3 -c "
import json, sys
spec = json.load(sys.stdin)
print(json.dumps(spec['components']['schemas']['<RequestModel>'], indent=2))
"
```

**Real incident**: When adding `raw-list` cursor filtering, the existing codebase called `raw-list` without `max_extract_msg_cursor`. A guess was made that `raw-list` didn't support cursors — but checking the actual OpenAPI spec revealed it does (it shares `MemoryRetrieveRequest` with the retrieve endpoint, which includes `max_extract_msg_cursor`).

**Rule**: "I don't see it used in existing code" is not evidence the parameter doesn't exist. Check the spec.

---

## Code Review Process

### Use Codex for Deep Review After Implementation

After completing a non-trivial feature or fix, invoke `/codex:rescue` for a deep review before considering the work done. This applies especially to:
- Frontend layout and async logic
- API integration
- State management across multiple user interactions

```
/codex:rescue 对 <file> 进行深度 review，找出所有潜在的 UI/UX 问题、布局问题、交互逻辑问题、边界情况等。不要修复，只列出问题清单和每个问题的根本原因分析。
```

**Why**: Codex identified 18 distinct issues in a single review pass that were missed during implementation — including race conditions, falsy-check bugs, layout anchoring issues, and stale response overwrites. Human review of one's own code rarely catches this many.

**Workflow**:
1. Implement feature
2. Self-review obvious issues
3. Run Codex deep review → get issue list
4. Fix confirmed issues
5. Run Codex again to verify fixes → confirm resolution

---

## Common Mistakes

### Hardcoding external service paths without verification

When a CLI tool depends on files produced by an external service (log files, SQLite databases), **never rely on a hardcoded default path** without verifying it matches the service's actual configuration.

**Real incident**: `run_memory_simulator_v2.py` defaulted to `logs/mem0_llm_log.jsonl`, but `light_memory` (started with `prompt_debug_with_anchor.toml`) wrote logs to `logs/prompt_debug_with_anchor/prompt_debug_with_anchor_svr.jsonl`. This caused `llm_log_parse` timeouts on every round.

**Correct approach**:
- Read the service's config file (e.g., TOML) to infer the actual path.
- Resolve relative paths against the service's **project root directory**, not the tool's CWD or the config file's parent directory.

```python
# GOOD: Infer from service config
def load_light_memory_config(config_path: Path) -> dict[str, Any]:
    with open(config_path, "rb") as f:
        data = tomllib.load(f)
    llm_log = data.get("mem0", {}).get("llm", {}).get("config", {}).get("request_response_log_path")
    return {"llm_log_file": Path(llm_log) if llm_log else None}

# Resolve relative to service root, not config directory
root_dir = config_path.parent.parent if config_path.parent.name == "configs" else config_path.parent
resolved_path = (root_dir / inferred_path).resolve()
```

### LLM JSON Response Wrapped in Markdown Code Fences

Some LLMs (notably Gemini) wrap JSON output in markdown code fences even when not asked to:

```
```json
{"res": [...]}
```
```

**Symptom**: `json.loads(llm_response)` raises `JSONDecodeError` even though the content looks correct.

**Fix**: Always strip code fences before parsing any LLM JSON output:

```python
# GOOD — always strip before json.loads
raw = llm_response.strip()
if raw.startswith("```"):
    raw = raw.split("\n", 1)[-1]       # drop opening fence line
    raw = raw.rsplit("```", 1)[0]      # drop closing fence
result = json.loads(raw)
```

```python
# BAD — silently fails for Gemini output
result = json.loads(llm_response)
```

**Why it matters**: This failure is silent in batch loops (`except Exception: continue`) — you get 0 results and no error message, making it very hard to diagnose.

---

### Multi-Entry-Point Batch Scripts: Expose a `run()` Function

When a batch script may be called both directly (`python script.py`) and from a unified pipeline CLI, **extract the core logic from `main()` into a callable `run()` function**.

```python
# GOOD — logic in run(), main() is a thin CLI wrapper
def run(workers: int = 4, resume: bool = True, max_size: int = 0) -> None:
    """Core logic — callable from pipeline or directly."""
    ...

def main() -> None:
    parser = argparse.ArgumentParser(...)
    # parse args, then delegate
    run(workers=args.workers, resume=args.resume, max_size=args.max_size)

if __name__ == "__main__":
    main()
```

```python
# BAD — logic embedded in main(), cannot be called from pipeline
def main() -> None:
    parser = argparse.ArgumentParser(...)
    args = parser.parse_args()
    # all logic here — no way to call without subprocess
    for session in sessions:
        ...
```

**Why**: A `pipeline.py` dispatcher that calls `import script; script.run(...)` is far more reliable than `subprocess.run(["python", "script.py", ...])` — no quoting issues, shared process state, proper Python exceptions.

---

### Placing side-effect reads after operations that may fail

If you need to capture state produced by a successful API call, **read it immediately after the call succeeds**, not after a subsequent polling/validation step that might time out or throw.

**Real incident**: `anchor_after` was originally read after `wait_for_memory_api_llm_logs()`. When LLM log polling timed out, the exception skipped `anchor_after` retrieval entirely, even though the upstream `memory/write` had already succeeded and updated the anchor in SQLite.

**Correct approach**:
```python
# GOOD: Capture anchor state right after the write API succeeds
write_api_response = post_memory_write(...)
anchor_after = read_memory_anchor_state(...)  # Do this HERE

# NOW do the optional/potentially-failing follow-up
fact_log_row, update_log_row = wait_for_memory_api_llm_logs(...)
```

---

### Assuming field semantics from field names without inspecting actual content

When a data field is named `system_prompt`, `user_message`, or any other suggestive name, **do not assume it contains what the name implies**. Always read actual values before writing extraction logic.

**Real incident**: chaiting data has a `system_prompt` field. The obvious assumption: it's a clean system prompt for the bot. Reality: it's a full conversation template containing `<|im_start|>system\n[persona]\n<|im_end|>\n<|im_start|>assistant\n[chat history]...` — the persona is only a fraction of the field, and the rest is conversation history up to 25K chars.

**Required process**:
1. Print actual values of the field for 3-5 rows before writing any parser
2. Check length distribution — if values range from 200 to 25,000 chars, the field likely has mixed content
3. Check for special tokens or delimiters inside the content

```python
# BAD — "system_prompt" sounds clean, just use it
bot_prompt = row.get("system_prompt", "")

# GOOD — inspect first, then extract
# Step 1: print a few values, discover tokens inside
# Step 2: write extraction logic based on observed formats
```

---

### Writing new parsers without searching for existing implementations in the codebase

Before implementing any data parsing logic, **search the codebase for prior art**. The same data format is often processed by multiple scripts, and earlier implementations contain hard-won edge case handling.

**Real incident**: When adding chaiting format support to `ingest.py`, the initial plan was to write `content_type=4` handling and `identify` role mapping from scratch. The user pointed out that `run_abtest_chat_stats.py` and `src/data_prep/build_dataset.py` already had battle-tested implementations — including `customBreak` sentinel filtering, nested JSON extraction, and the `text` vs `content` field priority — none of which appeared in the initial design.

**Required process**:
```bash
# GOOD — search first before writing ANY parser
grep -r "content_type" --include="*.py" .
grep -r "identify.*user\|identify.*bot" --include="*.py" .
grep -r "extract_message\|normalize_message\|unwrap_message" --include="*.py" .
```

This is the data-parsing equivalent of the "External API Integration Rules": **"Not used in existing code" ≠ "doesn't exist"** applies to internal parsing patterns too.

---

### Blindly accepting sub-agent fallback suggestions without data validation

When a sub-agent or LLM suggests a fallback path (e.g., "if parsing fails, just return the raw value"), **do not adopt it without verifying what the fallback actually produces on real data**.

**Real incident**: Sub-agent analyzed `bot_prompt` extraction failures and suggested `if start == -1: return system_prompt.strip()` as a fallback. This was nearly adopted without validation. Manual inspection revealed that 39 of the 154 "fallback" rows used a **different token format** (Llama `<|start_header_id|>` instead of ChatML `<|im_start|>`), and some contained 25K chars of conversation history. The naive fallback would have injected entire chat logs as "bot_prompt" into the memory API.

**Rule**: Every fallback path needs the same validation rigor as the primary path:
1. Count how many rows hit the fallback
2. Sample and print actual values
3. Check length distribution for anomalies
4. Confirm the fallback output is semantically correct for its downstream consumer

```python
# BAD — "just use the raw value if parsing fails"
if start == -1:
    return system_prompt.strip()  # untested: could be 25K of chat history

# GOOD — handle each observed format explicitly
if "<|im_start|>system" in sp:
    ...  # Format A
elif "<|start_header_id|>system" in sp:
    ...  # Format B (different token set, must truncate at next token)
else:
    return sp.strip()  # Format C: verified bare persona text, safe
```

---

### Writing data parsers without sampling the actual data distribution first

When implementing a parser for JSONL/CSV data, **never assume the data is uniformly formatted**. Always sample a statistically meaningful portion (1000+ rows) and check the distribution of key fields before writing the parser.

**Real incident**: `ingest.py` needed to extract `bot_prompt` from the chaiting `system_prompt` field. Initial plan was to strip `<|im_start|>system\n...<|im_end|>` tokens. Sampling 1000 rows revealed **three** formats coexisting in the same file:
- Format A (~85%): ChatML tokens `<|im_start|>system\n...<|im_end|>`
- Format B (~4%): Llama tokens `<|start_header_id|>system<|end_header_id|>\n\n...<|eot_id|>` — also contains conversation history that must be truncated
- Format C (~11%): Bare persona text, no tokens at all

A parser handling only Format A would silently lose 15% of the data.

**Required process**:
```python
# GOOD — sample first, then implement
# Step 1: Profile the field across N rows
with open(file) as f:
    for i, line in enumerate(f):
        if i >= 1000: break
        # classify format, collect length distribution
        ...
# Step 2: Report distribution (bucket counts, anomalies)
# Step 3: Write parser that handles ALL observed formats
# Step 4: Verify 0% extraction failures on the same sample
```

```python
# BAD — assume format from a single sample
first_row = json.loads(next(f))
# "it has <|im_start|>, so I'll just parse that"
```

**Corollary**: When a sub-agent or LLM suggests a fallback like `return raw_text.strip()` for unrecognized formats, **do not accept it without verifying what those unrecognized rows actually contain**. The "fallback" may silently pass through malformed data (e.g., 25K chars of conversation history instead of a 2K persona).

---

### Assuming `content_type` values can be skipped without checking

When parsing message data with a `content_type` field, **do not skip non-text types**. They often contain parseable text wrapped in a JSON envelope.

**Real incident**: chaiting messages have `content_type=4` for media-like messages. Initial plan was to skip them (only process `content_type=1`). However, `content_type=4` messages contain a JSON string in `content` with nested `content`/`text` fields that hold actual text:

```python
# content_type=4 example — the "content" field is a JSON string
{"content": '{"sourceUrl":"https://...", "content": "actual text here", "textMsg": true}',
 "content_type": 4, "identify": "bot"}
```

**Required approach**:
```python
# GOOD — handle content_type=4 by parsing nested JSON
if message.get("content_type") == 4 or stripped.startswith("{"):
    try:
        payload = json.loads(stripped)
        for key in ("content", "text"):
            nested = payload.get(key)
            if nested and str(nested).strip():
                return str(nested).strip()
    except json.JSONDecodeError:
        pass

# Also filter special sentinel values
if stripped == "customBreak":
    return ""
```

```python
# BAD — silently drops messages with valuable text
if message.get("content_type") != 1:
    return None  # skips content_type=4, losing real text
```

---

### Storing derived/display data in pipeline intermediate files instead of reading from source

Pipeline 中间文件（如 `batch_retrieve_results.jsonl`、`batch_eval_*.jsonl`、`memory_follow_run_*.jsonl`）不应该存储可以从原始数据源重新读取的大字段（如完整对话历史 `context_window`）。

**Real incident**: `batch_retrieve.py` 把 cursor 前后各 5 条消息存为 `context_window`，一路透传到 eval → follow run → export。导致：
1. follow run 的 LLM 生成只用了 5 条历史（应该 20 条）
2. export 的对话历史也只有 5 条
3. 想改历史条数需要从 retrieve 开始全链路重跑

**正确做法**: 用 `--rebuild-msg-index` 生成独立的消息缓存文件（`*.msg_cache.jsonl`），下游按需从缓存中按 `session_key + msg_cursor` 读取。中间文件只存 key 字段（`session_key`、`msg_cursor`、`query_mode`）和该步骤自身的产出。

```python
# GOOD — 中间文件只存 key + 本步产出
return {
    "session_key": ..., "msg_cursor": ..., "query_mode": ...,
    "msg_content": ...,           # cursor 消息（检索用）
    "memories": ...,              # 本步产出
    "replies_no_memory": ...,     # 本步产出
}
# 需要对话历史时从 msg_cache 读
history = _get_history_from_cache(cache, session_key, msg_cursor)
```

```python
# BAD — 把对话历史存进中间文件一路透传
return {
    ...,
    "context_window": messages[start:end],  # 大字段，改不动
}
```

---

### Using 1-based message index as list positional index

When a message has an `index` field (1-based, from original raw data) and the message list has been filtered (some messages normalized to None and dropped), the `index` value no longer equals the list position.

**Real incident**: `batch_retrieve.py` used `messages[cursor_idx - 1]` to find the cursor message, where `cursor_idx` is the 1-based `index` field. After filtering empty messages, the list shrank but `index` values stayed unchanged. `cursor_idx=5` would access `messages[4]` which might be the message with `index=7`, not `index=5`.

**Required approach**: Look up by field value, not by positional index.

```python
# GOOD — find by index field
cursor_pos = next((i for i, m in enumerate(messages) if m["index"] == cursor_idx), None)
cursor_msg = messages[cursor_pos]
preceding = messages[:cursor_pos]
```

```python
# BAD — 1-based index used as positional index (breaks after filtering)
cursor_msg = messages[cursor_idx - 1]      # wrong position
preceding = messages[:cursor_idx - 1]      # wrong slice
```

---

### Retrieve query and LLM generation must use the same cursor inclusion convention

在模拟 "用户发消息 → 检索记忆 → LLM 回复" 的评测流程中，检索 query 和 LLM 生成的输入必须对 cursor 消息保持一致的包含/不包含约定。

**约定（本项目）**:
- `context_window` / `history` = cursor **之前**的消息（不含 cursor）
- `msg_content` = cursor 消息本身（一定是 user 消息）
- 检索 query = `build_query(cursor_msg, window_msgs)` — 包含 cursor 内容 ✓
- LLM 生成 = `[system] + [history] + [user: msg_content]` — cursor 作为最后一条 user 消息单独拼 ✓

**Real incident**: `context_window` 曾包含 cursor 后面的"未来"消息（`ctx_after`），且 cursor 本身也混在 `context_window` 里和 `msg_content` 重复，导致语义不清、维护混乱。

```python
# GOOD — 分离 context 和 cursor
history = get_history(cache, session_key, msg_cursor)  # cursor 前 20 条，不含 cursor
msgs = [{"role": "system", "content": system_prompt}]
msgs.extend(history)
msgs.append({"role": "user", "content": msg_content})  # cursor 单独加
```

```python
# BAD — cursor 混在 context_window 里，语义不清
context_window = messages[start : cursor_pos + 1]  # 含 cursor
# 同时 msg_content 也存了 cursor → 两处重复，改哪个？
```

---

### Export API must respect the same filters as the web UI display

当 web UI 有过滤条件（如 `query_mode`、`session_key`、ignore list）时，导出 API 必须接受并应用相同的过滤参数。否则导出内容与页面显示不一致。

**Real incident**: Follow 页面按 `query_mode=window_generic` 只展示一种模式的结果，但导出 API 没有 `query_mode` 参数，导致 txt 里混了 `single` 和 `window_generic` 两种模式的记录，与页面不一致。

**Required approach**: 前端调 export API 时，把所有当前生效的过滤条件都传过去：

```python
# GOOD — export 参数和 UI 过滤一致
class ExportRequest(BaseModel):
    file: str
    session_key: str
    query_mode: str = ""       # 和 UI 的 followQueryMode 一致
    cursor_from: int = 0
    cursor_to: int = 0
    with_history: bool = False
```

```javascript
// 前端传当前 UI 的 query_mode
const body = { ..., query_mode: state.followQueryMode };
```

---

### Resume logic must check all records in a group, not just the first

当 batch 脚本的 resume 通过检查"组的第一条记录是否已处理"来判断整组是否完成时，如果原始数据被追加了新记录，新记录可能被混入旧组的末尾，而旧组因第一条记录已存在于 done_keys 中被跳过。

**Real incident**: `prompts_debug.py` 的 eval batch 用 `(first_record.session_key, msg_cursor, query_mode)` 作为 done key。追加 chaiting 数据后，部分 chaiting 记录被编入已有 hibae 组的末尾。Resume 认为这些组已完成（因为第一条 hibae 记录在 done_keys 中），但组内新追加的 chaiting 记录从未被处理。

**Required approach**: 存储每个已处理组中**所有记录**的 key，组内只要有一条未处理就重跑。

```python
# GOOD — 检查所有记录
done_record_keys: set[tuple] = set()
for group in output_file:
    for rec in group["group_records"]:
        done_record_keys.add((rec["session_key"], rec["msg_cursor"], rec["query_mode"]))

pending = [g for g in groups if not all(key(r) in done_record_keys for r in g)]
```

```python
# BAD — 只检查第一条（新记录混入旧组时被跳过）
done_keys.add((first["session_key"], first["msg_cursor"], first["query_mode"]))
pending = [g for g in groups if key(g[0]) not in done_keys]
```

---

### `--no-resume` with append-mode output creates silent duplicate records

When a batch script uses `open("a")` (append mode) to write results, and the user runs with `--no-resume` to force re-processing, the old results remain in the file and new results are appended after them. This creates duplicate records with the same key but different content.

**Real incident**: `memory_follow.py` `_append` 函数始终用 `open("a")`。用户先跑了一次 follow run，后来换了模型用 `--no-resume` 重跑，旧结果没被清掉。同一个 `(session_key, msg_cursor, query_mode)` 在文件里出现两条，内容完全不同（不同模型生成的回复）。

**Downstream impact**: Web UI 用 JS 对象索引（后来的覆盖前面的），看到的是新结果；export API 顺序遍历取到的是旧结果 → **导出内容和页面显示不一致**。

**Required approach**:

```python
# GOOD — --no-resume 时先清空旧文件
if not resume and output_file.exists():
    output_file.unlink()

# 然后 append 写入新结果
def _append(record):
    with output_file.open("a") as fh:
        fh.write(json.dumps(record) + "\n")
```

```python
# BAD — 始终 append，--no-resume 时旧数据残留
def _append(record):
    with output_file.open("a") as fh:  # 旧结果还在文件里
        fh.write(json.dumps(record) + "\n")
```

**Corollary**: 所有读取 JSONL 结果的下游（web UI、export API、CLI export）必须使用相同的去重策略。如果文件可能有重复，统一用 `dict[key] = rec`（后来覆盖前面）去重后再使用。
