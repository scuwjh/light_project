# Hook Guidelines

> How hooks are used in this project.

---

## Overview

**This repository is backend-only. There is no frontend implementation at this time, therefore no React/Vue hooks exist.**

If a frontend is added in the future, hook guidelines must be defined based on the actual framework chosen by the team.

---

## Custom Hook Patterns

**Current state:** N/A.

**Future constraints:**
- Custom hooks must be co-located with the components or features that use them, or placed in a shared `hooks/` directory inside the frontend package.
- Hooks should encapsulate side effects and stateful logic, not markup.

---

## Data Fetching

**Current state:** N/A.

**Future constraints:**
- Data fetching against `light_memory` APIs must handle:
  - Timeouts (some endpoints such as `/memory/write` can take ~20s)
  - Retry with backoff for transient 500s
  - Proper error messages for 400 responses
- The choice of library (React Query, SWR, vanilla `fetch`, etc.) is to be decided when the frontend is introduced.

---

## Naming Conventions

**Current state:** N/A.

**Future constraints:**
- React custom hooks must be prefixed with `use`.
- Vue composables should be prefixed with `use` as a convention.

---

## Common Mistakes

| Mistake | Why it hurts |
|---------|--------------|
| Writing frontend hooks in the backend package | Breaks separation of concerns |
| Hard-coding backend URLs without an environment config | Makes the frontend non-portable across dev/staging/prod |
