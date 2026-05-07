# Directory Structure

> How backend code is organized in this project.

---

## Overview

`light_memory` is a backend-only FastAPI service. All application code lives in the repository root (flat module layout). There is no `src/` package. Business logic is split across API handlers, a runtime orchestrator, configuration models, and storage adapters.

---

## Directory Layout

```
.
├── server.py                 # FastAPI app, lifespan, and HTTP handlers
├── schema.py                 # Pydantic request/response models
├── config.py                 # TOML config loading and validation
├── mem0_runtime.py           # Core runtime: mem0 calls, timeline orchestration
├── timeline_store.py         # SQLite / MySQL timeline storage adapter
├── log_support.py            # Logging setup, log_id context binding
├── alerting.py               # Exception alerting (Feishu)
├── test_api.py               # Integration test script against running server
├── test_qdrant_filter.py     # Unit test for Qdrant filter range behavior
├── configs/                  # Environment-specific TOML configs
│   ├── light_memory.dev.toml
│   ├── light_memory.dev.real.toml
│   ├── light_memory.prod.toml
│   ├── hibae.dev.toml
│   ├── hibae.prod.toml
│   ├── prompt_debug_with_anchor.toml
│   └── prompt_debug2.toml
├── prompt/                   # LLM prompt templates
│   ├── fact_prompt.txt
│   ├── update_prompt.txt
│   ├── timeline_summary_prompt.txt
│   └── memory_anchor_prompt.txt
├── services/light-mem0/      # Git submodule: light-mem0 source (custom mem0)
└── pyproject.toml            # Poetry dependencies (mem0ai path = services/light-mem0)
```

---

## Module Organization

| Concern | Where it lives | Examples |
|---------|----------------|----------|
| API layer | `server.py` | `@app.post("/memory/write")`, `@app.post("/timeline-memory/list")` |
| Runtime / orchestration | `mem0_runtime.py` | `Mem0Runtime.write()`, `Mem0Runtime.retrieve()` |
| Storage adapters | `timeline_store.py` | `SQLiteTimelineStore`, `AsyncMySQLTimelineStore`, `TimelineStore` |
| Configuration | `config.py` | `AppConfig`, `TimelineConf`, `AlertingConf` |
| Logging infra | `log_support.py` | `setup_logging()`, `bind_log_id()` |
| Schemas | `schema.py` | `MemoryRequest`, `MemoryRetrieveResponse`, `TimelineItem` |
| Tests | `test_api.py`, `test_qdrant_filter.py` | Integration tests, isolated unit tests |

---

## Naming Conventions

- **Modules**: `snake_case.py`
- **Classes**: `PascalCase`
- **Functions / variables**: `snake_case`
- **Private helpers**: prefix with `_` (e.g., `_build_metadata`)
- **Constants**: `UPPER_SNAKE_CASE` (e.g., `PROJECT_ROOT`, `DEFAULT_CONF_FILE`)
- **Config files**: `kebab-case.env.toml`

---

## Examples

- Well-organized request handler: `server.py` (`write_memory`, `retrieve_memory`)
- Well-organized runtime module: `mem0_runtime.py` (`Mem0Runtime`)
- Well-organized storage adapter: `timeline_store.py` (`TimelineStore` facade with SQLite + MySQL impls)
