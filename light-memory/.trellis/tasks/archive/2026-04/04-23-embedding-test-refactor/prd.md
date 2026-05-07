# 整理测试文件 + 新增 embedding 延时测试脚本

## Goal

两件事：
1. 把根目录的 test_*.py 文件统一移到 `tests/` 子目录，保持项目结构清晰。
2. 新增 `tests/bench_embedding_latency.py`：指定配置文件，自动读取 embedding 配置，用 20 条 hardcode 文本发送 100 次请求，统计延时。

## What I already know

- 根目录现有 4 个 test 文件：`test_api.py`、`test_debug_replay_store.py`、`test_embedder_headers.py`、`test_qdrant_filter.py`
- `test_embedder_headers.py` 已展示了用 `openai.OpenAI` 调用 embedding 服务的模式（含 `default_headers`）
- 配置文件格式（TOML），embedding 配置路径：`[mem0.embedder.config]`，含 api_key / model / openai_base_url / embedding_dims / default_headers
- 基线测试配置文件：`configs/light_memory.dev.real.toml`
- 参考文本来源：`/tmp/qdrant_memory_export.json`（3361 条角色记忆 facts，长度从 3 字到 591 字不等）

## Assumptions (temporary)

- 目标文件夹命名为 `tests/`（根目录下）
- 新脚本通过命令行参数 `--config` 指定配置文件路径，默认用 `configs/light_memory.dev.real.toml`
- 20 条文本覆盖短（<30字）、中（50-150字）、长（>200字）三个区间

## Open Questions

（已解决）

## Requirements (evolving)

- [ ] 将 `test_api.py` / `test_debug_replay_store.py` / `test_embedder_headers.py` / `test_qdrant_filter.py` 移至 `tests/`
- [ ] `tests/` 下新增 `__init__.py`（保持 Python 包结构）
- [ ] 新脚本 `tests/bench_embedding_latency.py`：
  - CLI 参数：`--config` 配置文件路径
  - 从 `[mem0.embedder.config]` 读取 api_key / model / openai_base_url / default_headers
  - 20 条 hardcode 文本（短中长混合）
  - 发送 100 次请求（循环使用 20 条文本）
  - 统计并打印：总请求数、成功/失败数、min/max/mean/p50/p95/p99 延时

## Acceptance Criteria (evolving)

- [ ] 根目录无 test_*.py 文件
- [ ] `tests/` 目录包含 5 个文件（4 个已有 + 1 个新脚本）
- [ ] 运行 `python tests/bench_embedding_latency.py --config configs/light_memory.dev.real.toml` 能正常输出延时统计

## Definition of Done

- Lint / typecheck 通过
- 无不必要的依赖新增

## Out of Scope

- 不修改现有测试文件的内容（只移动）
- 不修改 import 路径（test 文件都是独立脚本，无相互依赖）
- 不集成到 CI

## Decision

**并发方式**：`asyncio` + `httpx.AsyncClient`，支持 `--concurrency` 参数（默认 10）。

## Technical Notes

- `test_embedder_headers.py` 参考模式：直接用 `openai.OpenAI(api_key=..., base_url=..., default_headers=...)` 初始化客户端
- TOML 解析用标准库 `tomllib`（Python 3.11+）或 `tomli`（需确认 pyproject.toml 依赖）
- `default_headers` 在 TOML 里是 inline table：`{ "x-app-id" = "4" }`，解析后为 dict
