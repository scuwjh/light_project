# Quality Guidelines

> Code quality standards for frontend development.

---

## Overview

**This repository is backend-only. There is no frontend implementation at this time.**

All quality enforcement currently applies to the Python backend. If a frontend is introduced, this document must be updated with framework-specific linting, testing, and review standards.

---

## Forbidden Patterns

**Current state:** N/A — no frontend code.

**Future constraints:**
- Do not commit generated build artifacts to the repository.
- Do not hard-code API keys or backend secrets in frontend source code.
- Do not bypass backend validation by performing critical logic on the client only.

---

## Required Patterns

**Current state:** N/A.

**Future constraints:**
- All frontend code must be type-safe (e.g., TypeScript with `strict` enabled).
- API payloads must be validated at runtime (e.g., Zod) before use.
- Network requests to `light_memory` must include reasonable timeouts and error handling.

---

## Testing Requirements

**Current state:** N/A.

**Future constraints:**
- Unit tests for pure utilities and components.
- Integration tests against a running backend (using `configs/light_memory.dev.real.toml`).
- Do not mock the backend unless explicitly approved; prefer real service tests.

---

## Code Review Checklist

**Current state:** N/A.

**Future constraints (to be refined after stack selection):**
- [ ] No secrets or API keys in source
- [ ] Type coverage is comprehensive
- [ ] Runtime validation for all API responses
- [ ] Accessibility basics handled (focus, labels, keyboard)
- [ ] Network timeouts and error states covered
- [ ] No build artifacts committed
