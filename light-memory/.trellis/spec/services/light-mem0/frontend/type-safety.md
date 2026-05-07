# Type Safety

> Type safety patterns in this project.

---

## Overview

**This repository is backend-only. There is no frontend implementation at this time.**

Backend type safety is provided by Python 3.12 type hints and Pydantic v2 models (`schema.py`, `config.py`). If a frontend is added, type safety must be enforced via the chosen frontend type system (e.g., TypeScript).

---

## Type Organization

**Backend (today):**

| File | Purpose |
|------|---------|
| `schema.py` | Pydantic request/response models (`MemoryRequest`, `TimelineItem`, etc.) |
| `config.py` | Pydantic config models (`TimelineConf`, `AlertingConf`, `TimelineStoreConf`) |
| `mem0_runtime.py` | Runtime type hints on all public methods |
| `timeline_store.py` | Storage adapter type hints (`list[dict[str, Any]]`, `AsyncEngine`, etc.) |

**Frontend (future):**

| Decision | Status |
|----------|--------|
| Type system | To be decided (TypeScript recommended) |
| API client types | Should be generated or manually kept in sync with `schema.py` |
| Shared types | To be decided when frontend is introduced |

---

## Validation

**Backend (today):**

- All HTTP request bodies are validated by FastAPI + Pydantic (`schema.py`).
- Config files are validated at startup by `config.py` (`TimelineConf.model_validate`, `AlertingConf.model_validate`).
- Custom validators enforce cross-field rules (e.g., `timeline.store.provider=mysql` requires `timeline.store.mysql`).

**Frontend (future):**

- Runtime validation (e.g., Zod) is required for all API responses before use in UI logic.

---

## Common Patterns

**Backend (today):**

- Prefer `str | None` over `Optional[str]` (Python 3.12 syntax).
- Use `ConfigDict(extra="forbid")` on Pydantic models to catch typos in config files.
- Return explicit types; avoid bare `dict` or `list` without inner types.

**Frontend (future):**

- Avoid `any`.
- Avoid type assertions (`as`) unless guarded by a runtime check.
- Keep API types synchronized with `schema.py`.

---

## Forbidden Patterns

| Pattern | Scope | Why forbidden |
|---------|-------|---------------|
| `any` | Future frontend | Removes compile-time safety |
| Bare `dict` / `list` | Backend | Hides element types and makes refactoring harder |
| `extra="ignore"` on config models | Backend | Silently accepts invalid config keys |
| Type assertions without guards | Future frontend | Can crash at runtime |
