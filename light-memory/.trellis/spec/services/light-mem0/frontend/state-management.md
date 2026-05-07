# State Management

> How state is managed in this project.

---

## Overview

**This repository is backend-only. There is no frontend implementation at this time, therefore no client-side state management exists.**

Backend state is held in:
- Qdrant vector store (fact/timeline memories)
- SQLite / MySQL (timeline metadata, checkpoints, counters)
- In-memory `ContextVar` for `log_id` (`log_support.py`)

If a frontend is added in the future, state-management guidelines must be defined based on the chosen framework.

---

## State Categories

**Backend state (today):**

| Category | Location | Persistence |
|----------|----------|-------------|
| Vector memories | Qdrant | Persistent |
| Timeline records | SQLite / MySQL | Persistent |
| Request context (`log_id`) | `ContextVar` | Ephemeral (per request) |
| Runtime config | `AppConfig` singleton | In-memory (loaded at startup) |

**Frontend state (future):**

| Category | Decision |
|----------|----------|
| Local UI state | To be decided when frontend is introduced |
| Global shared state | To be decided when frontend is introduced |
| Server state (API cache) | To be decided when frontend is introduced |
| URL state | To be decided when frontend is introduced |

---

## When to Use Global State

**Current state:** N/A on the frontend.

**Future constraints:**
- Promote state to global only when two or more distant components need synchronized access.
- Prefer prop drilling or composition for closely related components.

---

## Server State

**Current state:** N/A on the frontend.

**Future constraints:**
- Cache server state with TTL or stale-while-revalidate semantics.
- Invalidate cache explicitly after mutations (`/memory/write`, `/timeline-memory/create`, etc.).

---

## Common Mistakes

| Mistake | Why it hurts |
|---------|--------------|
| Storing sensitive backend config in frontend state | Leaks secrets and API keys |
| Treating ephemeral `log_id` as persistent global state | Causes cross-request leakage |
