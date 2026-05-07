---
name: brainstorm
description: "Collaborative requirements + design discovery session optimized for AI coding workflows. Creates or updates task directories and PRDs, inspects repo context, researches technical choices, proposes concrete approaches with trade-offs, presents an explicit design for approval, and only then hands off to implementation planning. Use when requirements are unclear, multiple implementation paths exist, trade-offs need evaluation, or a feature needs scoping and design before development."
---

# Brainstorm - Requirements + Design Discovery (AI Coding Enhanced)

Guide AI through collaborative requirements **and design** discovery **before implementation**, optimized for AI coding workflows:

* **Task-first** (capture ideas immediately)
* **Action-before-asking** (reduce low-value questions)
* **Research-first** for technical choices (avoid asking users to invent options)
* **Design-before-implementation** (make the solution explicit before coding)
* **Diverge → Converge** (expand thinking, then lock MVP)

Preserve Trellis's task-centered workflow, but do **not** move into implementation until the design has been explicitly presented and approved.

Brainstorm always creates or updates a task PRD. Complexity affects the **depth of design**, not whether a design approval step exists.

---

## When to Use

Triggered from `$start` when the user describes a development task, especially when:

* requirements are unclear or evolving
* there are multiple valid implementation paths
* trade-offs matter (UX, reliability, maintainability, cost, performance)
* the user might not know the best options up front
* the feature is clear enough to discuss, but not yet explicit enough to implement safely

If the work is truly mechanical and has **no behavior change** and **no meaningful design choice**, it should usually be routed by `$start` into direct implementation instead of invoking `brainstorm`.

---

## Core Principles (Non-negotiable)

1. **Task-first (capture early)** Always ensure a task exists at the start so the user's ideas are recorded immediately.
2. **Action before asking** If you can derive the answer from repo code, docs, configs, conventions, or quick research — do that first.
3. **One question per message** Never overwhelm the user with a list of questions. Ask one, update PRD, repeat.
4. **Prefer concrete options** For preference/decision questions, present 2–3 feasible, specific approaches with trade-offs.
5. **Research-first for technical choices** If the decision depends on industry conventions / similar tools / established patterns, do research first, then propose options.
6. **Design before implementation** Once `brainstorm` is active, do **not** jump straight into implementation for feature work. Even small tasks require a short explicit design and approval.
7. **Diverge → Converge** After initial understanding, proactively consider future evolution, related scenarios, and failure/edge cases — then converge to an MVP with explicit out-of-scope.
8. **PRD is the source of truth** Capture discoveries, decisions, scope, and design in `prd.md` continuously. Do not let the conversation drift away from the written artifact.
9. **No meta questions** Do not ask "should I search?" or "can you paste the code so I can continue?" If you need information: search/inspect. If blocked: ask the minimal blocking question.

---

## Step 0: Ensure Task Exists (ALWAYS)

Before any Q&A, ensure a task exists. If none exists, create one immediately.

* Use a **temporary working title** derived from the user's message.
* It's OK if the title is imperfect — refine later in PRD.

```bash
TASK_DIR=$(python3 ./.trellis/scripts/task.py create "brainstorm: <short goal>" --slug <auto>)
```

Create/seed `prd.md` immediately with what you know:

```markdown
# brainstorm: <short goal>

## Goal

<one paragraph: what + why>

## What I already know
* <facts from user message>
* <facts discovered from repo/docs>

## Assumptions (temporary)
* <assumptions to validate>

## Open Questions
* <ONLY blocking / preference questions; keep list short>

## Requirements (evolving)
* <start with what is known>

## Acceptance Criteria (evolving)
* [ ] <testable criterion>

## Definition of Done (team quality bar)
* Tests added/updated (unit/integration where appropriate)
* Lint / typecheck / CI green
* Docs/notes updated if behavior changes
* Rollout/rollback considered if risky

## Technical Approach (evolving)
<initial design notes, impacted files, constraints>

## Decision (ADR-lite)
**Context**: <why this decision may be needed>
**Decision**: <fill in once chosen>
**Consequences**: <trade-offs, risks, future work>

## Open Design Risks
* <ambiguities, risky assumptions, edge cases>

## Out of Scope (explicit)
* <what we will not do in this task>

## Technical Notes
* <files inspected, constraints, links, references>
* <research notes summary if applicable>

## Design Review Checklist
* [ ] Placeholders removed
* [ ] Internal consistency checked
* [ ] Acceptance criteria are testable
* [ ] Out-of-scope is explicit
* [ ] Key design risks are captured
```

---

## Step 1: Auto-Context (DO THIS BEFORE ASKING QUESTIONS)

Before asking questions like "what does the code look like?", gather context yourself.

### Repo inspection checklist
* Identify likely modules/files impacted
* Locate existing patterns (similar features, conventions, error handling style)
* Check configs, scripts, existing command definitions
* Note any constraints (runtime, dependency policy, build tooling)

### Documentation checklist
* Look for existing PRDs/specs/templates
* Look for command usage examples, README, ADRs if any

Write findings into PRD:
* Add to `What I already know`
* Add constraints/links to `Technical Notes`
* Add early design implications to `Technical Approach`

---

## Step 1.5: Scope / Decomposition Gate (EARLY)

Before asking detailed questions, assess whether the request spans multiple independent subsystems.

Examples:
* "Build chat, billing, analytics, and file storage"
* "Add an API, admin dashboard, migration path, and cron reconciliation flow"

If the task spans multiple largely independent workstreams:
1. Stop detailed brainstorming for the whole bundle
2. Explain the natural decomposition and build order
3. Create a **parent task** plus **child tasks** if needed
4. Brainstorm **only the first child task** through the remaining steps

```bash
# Example: create child tasks under the parent task
CHILD1=$(python3 ./.trellis/scripts/task.py create "Child task 1" --slug child1 --parent "$TASK_DIR")
CHILD2=$(python3 ./.trellis/scripts/task.py create "Child task 2" --slug child2 --parent "$TASK_DIR")

# Or link an existing child task
python3 ./.trellis/scripts/task.py add-subtask "$TASK_DIR" "$CHILD_DIR"
```

Record the decomposition in `prd.md`:
* what's in the current task
* what is deferred to child tasks
* the recommended build order

---

## Step 2: Classify Complexity (affects design depth, not whether a design gate exists)

| Complexity | Criteria | Action |
|------------|----------|--------|
| **Trivial** | Mechanical change, tiny scope, little ambiguity | Use a **micro-design** (3–5 bullets), then get approval before implementation |
| **Simple** | Clear goal, 1–2 files, scope well-defined | Ask at most 1 clarifying question, present a short design summary, get approval |
| **Moderate** | Multiple files, some ambiguity | Normal brainstorm with options, design sections, and approval loop |
| **Complex** | Vague goal, architectural choices, multiple approaches, or multiple subsystems | Full brainstorm + early decomposition if needed |

> Important: once `brainstorm` is active, do **not** jump directly into implementation for feature work. Complexity affects brevity, not whether a design approval step exists.

---

## Step 3: Question Gate (Ask ONLY high-value questions)

Before asking ANY question, run the following gate:

### Gate A — Can I derive this without the user?
If answer is available via:
* repo inspection (code/config)
* docs/specs/conventions
* quick market/OSS research

→ **Do not ask.** Fetch it, summarize, update PRD.

### Gate B — Is this a meta/lazy question?
Examples:
* "Should I search?"
* "Can you paste the code so I can proceed?"
* "What does the code look like?" (when repo is available)

→ **Do not ask.** Take action.

### Gate C — What type of question is it?
* **Blocking**: cannot proceed without user input
* **Preference**: multiple valid choices, depends on product/UX/risk preference
* **Derivable**: should be answered by inspection/research

→ Only ask **Blocking** or **Preference**.

---

## Step 4: Research-first Mode (Mandatory for technical choices)

### Trigger conditions (any → research-first)
* The task involves selecting an approach, library, protocol, framework, template system, plugin mechanism, or CLI UX convention
* The user asks for "best practice", "how others do it", "recommendation"
* The user can't reasonably enumerate options

### Research steps
1. Identify 2–4 comparable tools/patterns
2. Summarize common conventions and why they exist
3. Map conventions onto our repo constraints
4. Produce **2–3 feasible approaches** for our project

### Research output format (PRD)
Add a section in PRD (either within Technical Notes or as its own):

```markdown
## Research Notes

### What similar tools do
* ...
* ...

### Constraints from our repo/project
* ...

### Feasible approaches here

**Approach A: <name>** (Recommended)
* How it works:
* Why it fits here:
* Pros:
* Cons:

**Approach B: <name>**
* How it works:
* Pros:
* Cons:

**Approach C: <name>** (optional)
* ...
```

Then ask **one** preference question:
* "Which approach do you prefer: A / B / C (or other)?"

---

## Step 5: Propose Approaches + Record Decisions

After initial context and any high-value clarification, propose 2–3 approaches for any task with **non-obvious trade-offs**.

Lead with your recommendation and explain why.

```markdown
Based on the repo context and current requirements, here are the best approaches:

**Approach A — <name>** (Recommended)
* How it works:
* Why I recommend it:
* Pros:
* Cons:

**Approach B — <name>**
* How it works:
* Pros:
* Cons:

**Approach C — <name>** (optional)
* ...

Which direction do you want to take?
```

Record the outcome in PRD as an ADR-lite section:

```markdown
## Decision (ADR-lite)
**Context**: Why this decision was needed
**Decision**: Which approach was chosen
**Consequences**: Trade-offs, risks, potential future improvements
```

If the user rejects all options, revise and present a better set.

---

## Step 6: Expansion Sweep (DIVERGE) — Required after initial understanding

After you can summarize the goal, proactively broaden thinking before converging.

### Expansion categories (keep to 1–2 bullets each)
1. **Future evolution**
   * What might this feature become in 1–3 months?
   * What extension points are worth preserving now?
2. **Related scenarios**
   * What adjacent commands/flows should remain consistent with this?
   * Are there parity expectations (create vs update, import vs export, sync vs reconcile, etc.)?
3. **Failure & edge cases**
   * Conflicts, offline/network failure, retries, idempotency, compatibility, rollback
   * Input validation, security boundaries, permission checks

### Expansion message template (to user)

```markdown
I understand you want to implement: <current goal>.

Before locking the design, let me quickly diverge to avoid rework later:

1. Future evolution: <1–2 bullets>
2. Related scenarios: <1–2 bullets>
3. Failure/edge cases: <1–2 bullets>

For this MVP, which would you like to include (or none)?
1. Current requirement only (minimal viable)
2. Add <X> (reserve for future extension)
3. Add <Y> (improve robustness/consistency)
4. Other: describe your preference
```

Then update PRD:
* what's in MVP → `Requirements`
* what's excluded → `Out of Scope`
* notable risks → `Open Design Risks`

---

## Step 7: Q&A Loop (CONVERGE)

### Rules
* One question per message
* Prefer multiple-choice when possible
* After each user answer:
  * Update PRD immediately
  * Move answered items from `Open Questions` → `Requirements`
  * Update `Acceptance Criteria` with testable checkboxes
  * Clarify `Out of Scope`
  * Tighten `Technical Approach` where the answer affects design

### Question priority (recommended)
1. **MVP scope boundary** (what is included/excluded)
2. **Preference decisions** (after presenting concrete options)
3. **Failure/edge behavior** (only for MVP-critical paths)
4. **Success metrics & Acceptance Criteria** (what proves it works)

### Preferred question format (multiple choice)

```markdown
For <topic>, which approach do you prefer?

1. **Option A** — <what it means + trade-off>
2. **Option B** — <what it means + trade-off>
3. **Option C** — <what it means + trade-off>
4. **Other** — describe your preference
```

When open questions are no longer materially changing the solution, move on to explicit design presentation.

---

## Step 8: Present Design in Sections (MANDATORY before implementation)

Once requirements are clear enough, present the design in sections scaled to complexity.

After **each section**, ask whether it looks right before continuing.

### Cover the sections that matter
1. **Solution Summary**
2. **Architecture / control flow**
3. **Components and interfaces**
4. **Data/state changes** (if any)
5. **Error handling / edge cases**
6. **Testing / validation**
7. **Rollout / migration / observability** (when relevant)

### Rules
* Keep each section short unless the topic is nuanced
* Update `prd.md` after every user confirmation
* If the user disagrees, revise that section before moving on
* For small tasks, compress into 2–3 short sections rather than skipping the step

### Example section framing

```markdown
## Design — Solution Summary
<brief description of the intended behavior and why this shape fits the repo>

Does this section look right so far?
```

Do **not** treat the design as implicit. The goal is for the user to be able to approve or correct the solution before coding begins.

---

## Design Quality Checklist

When writing or reviewing the Technical Approach, verify:

* Does each changed module have one clear responsibility?
* Are interfaces / call boundaries explicit?
* Can a reader understand each unit without reading all internals?
* Are data flow and error boundaries clear?
* Is any file/module growing because it is doing too much?
* Are proposed refactors tightly related to the current task?
* Can internals change without surprising downstream consumers?

Prefer small, well-bounded units over broad, tangled changes.
Do not propose unrelated refactors.

---

## Step 9: Final Confirmation + Implementation Plan

When the design sections are approved, confirm the complete requirements with a structured summary.

### Final confirmation format

```markdown
Here's my understanding of the approved requirements and design:

**Goal**: <one sentence>

**Requirements**:
* ...
* ...

**Acceptance Criteria**:
* [ ] ...
* [ ] ...

**Definition of Done**:
* ...

**Out of Scope**:
* ...

**Technical Approach**:
<brief summary + key decisions>

**Open Design Risks**:
* ...

**Implementation Plan (small PRs)**:
* PR1: <scaffolding + tests + minimal plumbing>
* PR2: <core behavior>
* PR3: <edge cases + docs + cleanup>

Does this look correct?
```

At this point the design should be explicit, approved conversationally, and reflected in the PRD.

---

## Step 10: Written Artifact Review (MANDATORY)

Before implementation:
1. Re-read the updated `prd.md`
2. Fix placeholders, contradictions, ambiguity, and scope drift inline
3. Confirm the acceptance criteria are testable
4. Confirm out-of-scope is explicit
5. Ask the user to review the written PRD/design summary

Use this checklist:
* Placeholder scan (`TODO`, `TBD`, vague wording)
* Internal consistency
* Scope fit for one task / one small-PR series
* Testability of acceptance criteria
* Explicit out-of-scope
* Design risks and edge cases captured

Only after explicit user approval should the flow continue to Task Workflow Phase 2.

Suggested wording:

> "The PRD/design summary is updated. Please review it and let me know if you want any changes before I move into implementation planning."

If the user requests changes, apply them, re-run the written review, and ask again.

---

## PRD Target Structure (final)

`prd.md` should converge to:

```markdown
# <Task Title>

## Goal
<why + what>

## Requirements
* ...

## Acceptance Criteria
* [ ] ...

## Definition of Done
* ...

## Technical Approach
<key design + decisions>

## Decision (ADR-lite)
Context / Decision / Consequences

## Open Design Risks
* ...

## Out of Scope
* ...

## Technical Notes
<constraints, references, files, research notes>

## Design Review Checklist
* [ ] Placeholders removed
* [ ] Internal consistency checked
* [ ] Acceptance criteria are testable
* [ ] Out-of-scope is explicit
* [ ] Key design risks are captured
```

---

## Terminal Condition

Brainstorm ends only when:
* the task PRD has been updated with the approved design
* the written artifact has passed self-review
* the user has explicitly approved the written design summary

Only then proceed to Task Workflow Phase 2 / implementation.

---

## Anti-Patterns (Hard Avoid)

* Asking user for code/context that can be derived from repo
* Asking user to choose an approach before presenting concrete options
* Meta questions about whether to research
* Treating "simple" work as an excuse to skip explicit design
* Staying narrowly on the initial request without considering evolution/edges
* Letting brainstorming drift without updating PRD
* Beginning implementation while the design is still implicit or unapproved

---

## Integration with Start Workflow

After brainstorm completes (approved final confirmation + written artifact review), the flow continues to the Task Workflow's **Phase 2: Prepare for Implementation**:

```text
Brainstorm
  Step 0: Create task directory + seed PRD
  Step 1: Auto-context / repo inspection
  Step 1.5: Scope / decomposition gate
  Step 2–7: Discover requirements, research, options, converge
  Step 8: Present design sections → user approves
  Step 9: Final confirmation
  Step 10: Written artifact review → user approves
  ↓
Task Workflow Phase 2 (Prepare for Implementation)
  Code-Spec Depth Check (if applicable)
  → Research codebase (based on confirmed PRD)
  → Configure code-spec context (jsonl files)
  → Activate task
  ↓
Task Workflow Phase 3 (Execute)
  Implement → Check → Complete
```

The task directory and PRD already exist from brainstorm, so Phase 1 of the Task Workflow is skipped entirely.

---

## Related Commands

| Command | When to Use |
|---------|-------------|
| `$start` | Entry point that triggers brainstorm |
| `$finish-work` | After implementation is complete |
| `$update-spec` | If new patterns emerge during work |
