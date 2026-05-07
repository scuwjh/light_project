# light_memory

基于 `mem0` 源码的轻量记忆API服务，提供固定配置启动的 `health / memory/write / memory/retrieve` 接口。

本项目依赖的 mem0 不是 GitHub 开源仓库版本，而是公司二次开发版本 **light-mem0**。
如果涉及 mem0 相关代码，请先在 `pyproject.toml` 中确认依赖的真实源码地址。

## 协作原则（全局）
- 在进入任何代码开发/修改前，先给出最小可执行方案并与用户对齐。
- 只有在用户明确确认后，才开始实际改代码与执行相关验证。
- 只在明确需要的时候 kill 特定 PID，不用 `pkill` 这种按名字批量杀的方式。

## 详细开发规范位置
以下规则已沉淀到 `.trellis/spec/services/light-mem0/backend/`，实现与检查时以 spec 为准：

- `quality-guidelines.md`
  - 外部服务未启动时不要 mock，应请求先启动服务
  - 完成开发后应询问是否进行真实请求测试，并保留有效证据
  - 敏感信息不得出现在日志中
- `database-guidelines.md`
  - `bot_prompt` / `fact_input_mode` 仅用于推理，不写入向量库 metadata
- `logging-guidelines.md`
  - LLM 请求日志能力与日志脱敏约束

测试基线配置：`configs/light_memory.dev.real.toml`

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
