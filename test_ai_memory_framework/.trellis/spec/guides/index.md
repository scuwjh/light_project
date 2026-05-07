# Thinking Guides

> **Purpose**: Expand your thinking to catch things you might not have considered.

---

## Why Thinking Guides?

**Most bugs and tech debt come from "didn't think of that"**, not from lack of skill:

- Didn't think about what happens at layer boundaries → cross-layer bugs
- Didn't think about code patterns repeating → duplicated code everywhere
- Didn't think about edge cases → runtime errors
- Didn't think about future maintainers → unreadable code

These guides help you **ask the right questions before coding**.

---

## Available Guides

| Guide | Purpose | When to Use |
|-------|---------|-------------|
| [Code Reuse Thinking Guide](./code-reuse-thinking-guide.md) | Identify patterns and reduce duplication | When you notice repeated patterns |
| [Cross-Layer Thinking Guide](./cross-layer-thinking-guide.md) | Think through data flow across layers | Features spanning multiple layers |

---

## Quick Reference: Thinking Triggers

### When to Think About Cross-Layer Issues

- [ ] Feature touches 3+ layers (API, Service, Component, Database)
- [ ] Data format changes between layers
- [ ] Multiple consumers need the same data
- [ ] You're not sure where to put some logic

→ Read [Cross-Layer Thinking Guide](./cross-layer-thinking-guide.md)

### When to Think About Code Reuse

- [ ] You're writing similar code to something that exists
- [ ] You see the same pattern repeated 3+ times
- [ ] You're adding a new field to multiple places
- [ ] **You're modifying any constant or config**
- [ ] **You're creating a new utility/helper function** ← Search first!

→ Read [Code Reuse Thinking Guide](./code-reuse-thinking-guide.md)

### When Building a Frontend Scroll/Flex Layout

- [ ] Does every flex ancestor between `body` and the scroll container have `min-height: 0`?
- [ ] Are there any `calc(100% - Npx)` magic numbers? (Use flex instead)
- [ ] Does any element have duplicate `display` properties in its inline style?
- [ ] Are there concurrent API requests? (Use fire-and-forget, not `Promise.all`)
- [ ] Can the user trigger the same action twice before the first completes? (Add in-flight lock)
- [ ] Can a stale response overwrite newer state? (Add reqId or session key guard)
- [ ] Does any local variable shadow a browser global? (Avoid naming variables `window`, `document`, `name`, etc.)

→ Read [CSS Layout](../frontend/css-layout.md) and [JS Async Patterns](../frontend/js-async-patterns.md)

---

## Process Rules (CRITICAL)

### Before Writing Any Code

- [ ] Has `/trellis:before-dev` been run **before** design, not during or after?
- [ ] Have all relevant spec files been read (not just the index)?

> **Before-dev timing**: specs must be read before the design phase, so conventions shape the design rather than being retrofitted. See `quality-guidelines.md → Before-Dev Process`.

### Before Integrating with Any External API

- [ ] Have you fetched and read the actual OpenAPI spec (`/openapi.json`)?
- [ ] Are you inferring capabilities only from existing project code? → Stop. Check the spec directly.

> **Why**: existing callers may omit optional params or cover only a subset of the API. "Not used in existing code" ≠ "doesn't exist". See `quality-guidelines.md → External API Integration Rules`.

### After Completing Implementation

- [ ] Has Codex deep review been run (`/codex:rescue ... 深度 review`)?
- [ ] Have all Codex-identified issues been addressed?
- [ ] Has a second Codex pass confirmed the fixes?

> **Why**: self-review misses race conditions, falsy-check bugs, layout issues, and stale-response overwrites. Codex found 18 issues in one pass. See `quality-guidelines.md → Code Review Process`.

---

## Pre-Modification Rule (CRITICAL)

> **Before changing ANY value, ALWAYS search first!**

```bash
# Search for the value you're about to change
grep -r "value_to_change" .
```

This single habit prevents most "forgot to update X" bugs.

---

## How to Use This Directory

1. **Before coding**: Skim the relevant thinking guide
2. **During coding**: If something feels repetitive or complex, check the guides
3. **After bugs**: Add new insights to the relevant guide (learn from mistakes)

---

## Contributing

Found a new "didn't think of that" moment? Add it to the relevant guide.

---

**Core Principle**: 30 minutes of thinking saves 3 hours of debugging.
