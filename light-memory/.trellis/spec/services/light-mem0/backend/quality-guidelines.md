# Quality Guidelines

> Code quality standards for backend development.

---

## Overview

This is a Python 3.12+ FastAPI service. Code quality is enforced through type hints, Pydantic validation, explicit error handling, and integration tests. There is no formal linter configured in CI, so discipline is maintained via code review.

---

## Forbidden Patterns

| Pattern | Why forbidden | Example of correct approach |
|---------|---------------|----------------------------|
| **Mocking external services when they are unavailable** | Hides real integration issues and produces false confidence | Ask the user to start the external service (Qdrant, MySQL, LLM gateway) before continuing development (`AGENTS.md`) |
| **Persisting `bot_prompt` / `fact_input_mode` in vector-store metadata** | These fields are inference-only; persisting them leaks prompt context and bloats metadata | Pass them to the LLM inference path inside `light-mem0`, but strip them from metadata before vector write (`mem0_runtime.py` `_build_metadata`) |
| **Logging secrets or API keys** | Security risk and compliance violation | Log only safe identifiers (model name, host, scope keys) |
| **String-concatenated SQL** | Injection risk and brittle queries | Use parameterized queries (`?` for SQLite, `:name` for SQLAlchemy) |
| **Blocking sync I/O in async handlers** | Degrades throughput and causes event-loop blocking | Wrap SQLite calls with `asyncio.to_thread()` (see `TimelineStore` facade) |
| **Using `mem0` without verifying its source** | The project depends on a custom fork (`light-mem0`); using upstream `mem0ai` from PyPI will break flip-specific behavior | Validate import source in `Mem0Runtime._validate_mem0_import_source()` |

---

## Required Patterns

- **Type hints:** All new functions must have parameter and return type hints.
- **Pydantic models:** All request/response schemas must be Pydantic `BaseModel` subclasses (`schema.py`).
- **Config validation:** All new config fields must be added to `config.py` with validators (`model_validator` or `Field` constraints).
- **Error alerting:** All unexpected exceptions in API/runtime layers must emit an alert via `alert_manager`.
- **Log ID binding:** All new API endpoints must use `@bind_log_id()` and log `log_id`.
- **Prompt files:** All LLM prompts must live in `prompt/*.txt` and be referenced from TOML config.

---

## Testing Requirements

| Test type | Location | When to run |
|-----------|----------|-------------|
| Integration test | `test_api.py` | Against a running server with `configs/light_memory.dev.real.toml` and Qdrant up |
| Unit test | `test_qdrant_filter.py` | Can run offline if `light-mem0` is installed |

- Before claiming a feature is done, run `test_api.py` against the real stack and obtain explicit evidence (logs or response snippets).
- Do not add mocks to bypass missing external services; start the services instead.

### Convention: API 变更后必须用真实数据手动验证

**When**: 改动了任何 API 响应字段的格式、结构或内容逻辑（如 `formatted_prompt`、`memories`、`summary`）之后。

**Steps**:

1. **主动询问**是否有正在运行的服务实例（端口 / config 文件）。
2. 从 Qdrant 中用 scroll API 找一条真实数据，获取 `user_id / agent_id / run_id`：
   ```bash
   curl -s "http://127.0.0.1:<qdrant_port>/collections/<collection>/points/scroll" \
     -H "Content-Type: application/json" \
     -d '{"limit": 3, "with_payload": true, "with_vector": false,
          "filter": {"must": [{"key": "memory_layer", "match": {"value": "fact"}}]}}'
   ```
3. 用该数据调用被改动的接口，验证响应字段的实际值：
   ```bash
   curl -s -X POST "http://127.0.0.1:<api_port>/memory/retrieve" \
     -H "Content-Type: application/json" \
     -d '{"user_id": "...", "assistant_id": "...", "group_id": "...",
          "query": "...", "top_k": 3, "retrieve_range": "session", "retrieve_type": "fact"}'
   ```
4. 确认响应中被改动的字段（如 `formatted_prompt`）格式符合预期，并在 session 记录中留下结果片段作为证据。

**Why**: 格式改动很容易在边界情况（空数据、summary 为 null）下静默失效；真实数据测试比单元测试能更快暴露问题。

---

## Code Review Checklist

- [ ] Type hints present on all new public functions
- [ ] Pydantic schemas updated for any API change
- [ ] Config changes mirrored in `config.py` validators
- [ ] If touching `mem0` logic, dependency source confirmed in `pyproject.toml`
- [ ] No secrets logged or persisted
- [ ] `bot_prompt` / `fact_input_mode` excluded from vector metadata if added/removed
- [ ] Parameterized queries used for all DB access
- [ ] Async-safe patterns used (no blocking I/O in async paths)
- [ ] `alert_manager.emit_exception` called for new unexpected-failure paths
- [ ] Integration test evidence attached for feature changes
- [ ] If response format changed: verified with real Qdrant data against a running service (see "API 变更后必须用真实数据手动验证")
- [ ] `AGENTS.md` constraints followed (no mock, verified mem0 source)
