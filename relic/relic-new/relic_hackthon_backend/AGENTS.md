# Repository Guidelines

## Project Structure & Module Organization
- `src/relic_backend/` contains runtime code.
- `src/relic_backend/api/routes/` defines REST and WebSocket entrypoints.
- `src/relic_backend/services/` coordinates business flows.
- `src/relic_backend/db/` stores SQLAlchemy models, session setup, and repositories.
- `src/relic_backend/orchestrator/` contains next-speaker and dispatch logic.
- `src/relic_backend/agents/`, `src/relic_backend/prompts/`, and `src/relic_backend/llm/` hold persona logic, prompt builders, and gateway clients.
- `src/relic_backend/tools/` isolates internal tool execution.
- `tests/` mirrors layers (`api`, `db`, `ws`, `orchestrator`, `services`, `e2e`).
- `docs/` stores architecture and API references; `docs/plans/` stores implementation plans.

## Build, Test, and Development Commands
- `poetry install`: install dependencies and project package.
- `poetry run uvicorn relic_backend.main:app --reload`: run local dev server.
- `poetry run pytest tests -v`: run full test suite.
- `poetry run pytest tests/e2e -v`: run end-to-end flows only.
- `poetry run ruff check src tests`: run static lint checks.

## Coding Style & Naming Conventions
- Use Python 3.12 with explicit type hints for public interfaces.
- Follow 4-space indentation and Ruff-enforced style.
- Use `snake_case` for modules/functions/variables and `PascalCase` for classes.
- Keep API/WS payload fields in snake_case and aligned with current contracts (for example `chat_stream`, `tool_response`, `status_event`).
- Prefer small, single-responsibility service and repository methods.

## Testing Guidelines
- Framework: `pytest`.
- File naming: `test_<feature>.py`; test naming: `test_<expected_behavior>`.
- Add or update tests for every behavior change; include at least one cross-layer test when changing chat orchestration.
- Keep fixtures local unless reused across multiple modules.

## Commit & Pull Request Guidelines
- Current history favors concise prefixes like `feat:` and `add`.
- Recommended format: `<type>: <imperative summary>` (example: `feat: add stage manager JSON schema parser`).
- PRs should include scope, affected modules, verification output (`pytest` and `ruff`), and related docs updates.

## Security & Configuration Tips
- Never commit API keys, cookies, or tokens.
- Read credentials from environment variables (`CHARABOARD_API_KEY`, `LLM_*_GPT_TYPE`, and related settings).
- For image identify flows, send full base64 data URI payloads; do not truncate content.


## 开发注意事项
1. 当修改一下小模块功能的时候，新增测试直接测试小模块的功能，如果你想全量pytest，请确保用户允许。