<!-- TRELLIS:START -->
# Trellis Instructions

These instructions are for AI assistants working in this project.

Use the `/trellis:start` command when starting a new session to:
- Initialize your developer identity
- Understand current project context
- Read relevant guidelines

Use `@/.trellis/` to learn:
- Development workflow (`workflow.md`)
- Project structure guidelines (`spec/`)
- Developer workspace (`workspace/`)

If you're using Codex, project-scoped helpers may also live in:
- `.agents/skills/` for reusable Trellis skills
- `.codex/agents/` for optional custom subagents

Keep this managed block so 'trellis update' can refresh the instructions.

<!-- TRELLIS:END -->

## Post-Task Next-Step Prompt Rule

After finishing any task, the assistant must provide a **Trellis-aligned next step prompt** to the user.

Required behavior:
- Follow current Trellis workflow state (`active task`, `my tasks`, `task status`, and workspace context) before suggesting next actions.
- If there is an active task, ask whether to continue that task first.
- If there is no active task, suggest concrete next options using Trellis conventions (e.g., create/select a task, continue from `.trellis/tasks/`, or run the relevant Trellis command).
- Keep suggestions actionable and ordered, so the user can pick the next step immediately.
