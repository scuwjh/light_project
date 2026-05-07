# Database Guidelines

> Database patterns and conventions for this project.

---

## Overview

This project uses two categories of data stores:
1. **Vector store** — Qdrant (via `mem0`), used for semantic memory retrieval.
2. **Relational store** — SQLite or MySQL, used for timeline metadata, checkpoints, and fact-extract counters.

There is no migration framework; schema is ensured at runtime via `_create_tables()` (SQLite) or `_ensure_schema()` (MySQL).

---

## Query Patterns

- **Use parameterized queries everywhere.**
  - SQLite: `connection.execute("... VALUES (?, ?)", (a, b))`
  - MySQL: SQLAlchemy `text()` with named parameters `:name`
- **Threading / async safety:**
  - SQLite uses `threading.Lock()` (`timeline_store.py` lines 25, 99).
  - MySQL uses `asyncio.Lock()` for schema initialization (`timeline_store.py` lines 371, 386).
- **Read fallback:** MySQL slave is preferred for reads; if empty, fall back to master (`timeline_store.py` `_fetch_all`).
- **Do NOT build SQL via string concatenation with user input.**

---

## Migrations

- There is no Alembic or manual migration system.
- Schema is created idempotently at startup:
  - `SQLiteTimelineStore._create_tables()`
  - `AsyncMySQLTimelineStore._ensure_schema()`
- If you change a table schema, you must:
  1. Update the create-table SQL in `timeline_store.py`.
  2. Add a backward-compatible migration script or document the manual steps.
  3. Update `mem0.memory.mysql_schemas` (in `services/light-mem0`) if MySQL DDL is shared.

---

## Key Field Semantics

### `group_id` 的设计意图

`group_id` 的用途是**同一个 user + bot 之间的记忆隔离**，不是群聊 ID。

**场景**：用户和 bot 聊了一段时间后点了"清空上下文，重新开始"。上游服务换一个新的 `group_id` 传入，记忆系统就会把新对话的记忆与旧对话完全隔离——即使是同一个 `user_id + assistant_id`，记忆也不互相污染。

**隔离粒度**：
- 不传 `group_id`：隔离粒度为 `user_id + assistant_id`
- 传了 `group_id`：隔离粒度为 `user_id + assistant_id + group_id`

**在代码中的映射**：API 层的 `group_id` → mem0 内部的 `run_id`（见 `mem0_runtime.py`）。

**在向量库中的存储**：`group_id`（即 `run_id`）不是独立列，而是存在 JSONB `payload` 字段里，通过 `payload->>'run_id'` 过滤。

> **注意**：`schema.py` 中 `TimelineItem`、`TimelineUpdateRequest` 等其他模型里有 `group_id: Optional[str] = Field(description="群聊 ID")`，这是另一个语义，不要混淆。write/retrieve 请求里的 `group_id` 才是上述隔离语义。

---

## Naming Conventions

- **Tables**: `snake_case`, descriptive nouns
  - `timeline_memory`
  - `timeline_checkpoint`
  - `fact_extract_counter`
- **Columns**: `snake_case`
  - Primary key: `id`
  - Timestamps: `generated_at`, `updated_at`, `created_at`
  - Foreign concepts: `user_id`, `assistant_id`, `group_id`, `product`
- **Indexes**: prefix with `idx_`, include columns
  - Example: `idx_timeline_memory_session_generated_at`

---

## Common Mistakes

| Mistake | Why it hurts | Fix |
|---------|--------------|-----|
| Forgetting `check_same_thread=False` for SQLite | `sqlite3.ProgrammingError` in async workers | Always pass `check_same_thread=False` and guard with a lock |
| Missing index on `(user_id, assistant_id, group_id, product, generated_at)` | Timeline list queries become O(n) scans | Add composite index as shown in `_create_tables()` |
| Storing `bot_prompt` or `fact_input_mode` in vector metadata for persistence | These fields are meant for inference only; they bloat metadata and leak prompt context | Keep them out of vector-store metadata (see `AGENTS.md`) |
| Using sync SQLite I/O directly in async handlers | Blocks the event loop | Wrap via `asyncio.to_thread()` (see `TimelineStore` facade) |
