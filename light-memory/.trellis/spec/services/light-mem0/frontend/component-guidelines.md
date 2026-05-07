# Component Guidelines

> How components are built in this project.

---

## Overview

**This repository is backend-only. There is no frontend implementation at this time, therefore no UI components exist.**

If a frontend is added in the future, component guidelines must be defined based on the actual framework chosen by the team (e.g., React, Vue, Svelte). Until then, this document records only high-level constraints.

---

## Component Structure

**Current state:** N/A.

**Future constraints:**
- Components must live in a dedicated frontend directory, not at the repository root.
- Shared components and page-level components should be separated.
- Do not commit framework-specific boilerplate until the stack is decided.

---

## Props Conventions

**Current state:** N/A.

**Future constraints:**
- Props must be explicitly typed (e.g., TypeScript interfaces or prop-types).
- Avoid passing large unstructured objects; prefer small, well-defined props.

---

## Styling Patterns

**Current state:** N/A.

**Future constraints:**
- The styling approach (CSS modules, Tailwind, styled-components, etc.) must be chosen by the team before writing components.
- Do not invent specific styling rules in this document ahead of that decision.

---

## Accessibility

**Current state:** N/A.

**Future constraints:**
- Follow WCAG 2.1 AA as a baseline.
- Interactive elements must have focus states and keyboard handlers.

---

## Common Mistakes

| Mistake | Why it hurts |
|---------|--------------|
| Adding frontend files at the repository root | Pollutes the backend-only layout and complicates deployments |
| Choosing a frontend framework without team alignment | Creates tech-debt and onboarding friction |
