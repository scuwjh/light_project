# Directory Structure

> How frontend code is organized in this project.

---

## Overview

**This repository is backend-only. There is no frontend implementation at this time.**

All user-facing functionality is exposed via HTTP JSON APIs defined in `server.py`. If a frontend is added in the future, it must be introduced as a separate package or sub-directory without polluting the existing flat backend module layout.

---

## Directory Layout

```
.
├── server.py                 # FastAPI application (backend-only)
├── schema.py                 # API request/response models
├── ...
# No frontend source directory exists today.
```

---

## Module Organization

**Current state:** N/A — no frontend code.

**Future constraints if a frontend is introduced:**
- Place frontend code under a dedicated directory (e.g., `web/`, `ui/`, or a separate package).
- Do not mix frontend assets with backend Python modules at the repository root.
- Keep the frontend build output out of the backend Docker context (add to `.dockerignore` if applicable).

---

## Naming Conventions

**Current state:** N/A — no frontend code.

**Future constraints:**
- Follow the conventions of the chosen framework (to be decided by the team).
- Do not invent framework-specific rules here until a frontend stack is selected.

---

## Examples

No frontend examples exist in this repository.
