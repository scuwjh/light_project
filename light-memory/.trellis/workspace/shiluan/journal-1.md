# Journal - shiluan (Part 1)

> AI development session journal
> Started: 2026-04-17

---



## Session 1: Complete bootstrap guidelines setup

**Date**: 2026-04-17
**Task**: Complete bootstrap guidelines setup
**Package**: services/light-mem0
**Branch**: `master`

### Summary

Filled .trellis/spec/services/light-mem0 backend/frontend guideline templates based on current codebase patterns, documented anti-patterns and frontend-not-present constraints, then finished and archived task 00-bootstrap-guidelines.

### Main Changes

(Add details)

### Git Commits

| Hash | Message |
|------|---------|
| `dc3e0e2` | (see git log) |

### Testing

- [OK] (Add test results)

### Status

[OK] **Completed**

### Next Steps

- None - task complete


## Session 2: debug replay版本存储收尾

**Date**: 2026-04-21
**Task**: debug replay版本存储收尾
**Package**: services/light-mem0
**Branch**: `master`

### Summary

实现并接入fact+anchor的debug replay版本存储，新增配置开关与存储层；修复review提出的product过滤差异、无embedding记录一致性、group_id为空时anchor查询失效问题；补充测试与规格文档，真实联调通过。

### Main Changes

(Add details)

### Git Commits

| Hash | Message |
|------|---------|
| `6ac420d` | (see git log) |
| `4481f19` | (see git log) |

### Testing

- [OK] (Add test results)

### Status

[OK] **Completed**

### Next Steps

- None - task complete


## Session 3: 新增 Qdrant facts 导出脚本

**Date**: 2026-04-22
**Task**: 新增 Qdrant facts 导出脚本
**Package**: services/light-mem0
**Branch**: `master`

### Summary

(Add summary)

### Main Changes

新增 `export_qdrant_facts.py` 工具脚本，支持从 Qdrant 全量导出所有 collection 的 fact 数据。

**功能**：
- 自动列举所有 collection，逐一分页 scroll 导出
- payload `data` 字段映射为 `text`，每条附带 `collection_name`
- 输出格式：`[{"text": "...", "collection_name": "..."}, ...]`
- 所有连接参数（host/port/output/batch-size/limit）均通过 CLI option 指定，带默认值

**关键发现**：
- Qdrant payload 中 fact 文本字段实际为 `data`，不是 `text`
- `mem0migrations` 等元数据 collection 无 `data` 字段，自动跳过

**新增文件**：
- `export_qdrant_facts.py`
- `.agents/skills/brainstorm/SKILL.md`（同步更新）


### Git Commits

| Hash | Message |
|------|---------|
| `5d9fdbd` | (see git log) |
| `61f0598` | (see git log) |

### Testing

- [OK] (Add test results)

### Status

[OK] **Completed**

### Next Steps

- None - task complete


## Session 4: Embedding 服务切换 + highlight-api 关键词提取服务

**Date**: 2026-04-22
**Task**: Embedding 服务切换 + highlight-api 关键词提取服务
**Package**: services/light-mem0
**Branch**: `master`

### Summary

(Add summary)

### Main Changes

## 本次主要工作

### 1. Embedding 服务切换至 charaboard 自建集群

- submodule (`services/light-mem0`) 新增 `default_headers` 配置项，支持 OpenAI 兼容 embedder 透传自定义 header（如 `x-app-id`）
- 所有 8 个 config 文件统一切换至 `api-chat.charaboard.com/external/v1`，模型 `Qwen/Qwen3-Embedding-8B`
- 新增 `test_embedder_headers.py` 验证 default_headers 及 4096/2560 维度截断功能
- `test_api.py` 新增自动探测 timeline 是否启用，未启用则跳过相关测试

### 2. memory-highlight-api 独立关键词提取服务

- 新建独立项目 `/data/shi/online/release/memory_highlight_api`，git init + poetry 管理
- `server.py`：FastAPI，`POST /extract-keywords`（批量文本→关键词）+ `GET /health`，GLiNER 模型懒加载+启动预热
- `keywords.py`：关键词提取核心逻辑（GLiNER 人名过滤 + 停用词 + PorterStemmer），停用词表新增 `not`、通用动词、泛指词等
- `test_api.py`：接口测试脚本，含边界情况验证
- 服务部署地址：`http://150.136.111.38:8038`，CPU 推理，联调验证通过

### 3. light_memory 接入 highlight-api

- `schema.py`：`MemoryItem` 新增 `keywords: Optional[List[str]]` 字段
- `config.py`：新增 `HighlightApiConf`（enabled/base_url/timeout_seconds）
- `mem0_runtime.py`：write 完成后同步调 highlight-api，成功则 `qdrant.set_payload` 写入 keywords payload，失败则飞书报警不阻塞主流程；retrieve 侧从 payload 读取并返回
- 所有 config 统一加入 `[highlight_api]` 字段，accrush 启用，其余默认 `enabled = false`

**新增/修改文件（light_memory）**：
- `config.py`, `mem0_runtime.py`, `schema.py`, `poetry.lock`
- `configs/accrush.dev.toml`, `configs/hibae.dev.toml`, `configs/hibae.prod.toml`, `configs/light_memory.dev.toml`, `configs/light_memory.prod.toml`

**新增文件（memory_highlight_api）**：
- `server.py`, `keywords.py`, `config.toml`, `test_api.py`, `pyproject.toml`, `poetry.lock`


### Git Commits

| Hash | Message |
|------|---------|
| `d47aca9` | (see git log) |
| `d2cf8e2` | (see git log) |
| `2e37ef5` | (see git log) |
| `65f0696` | (see git log) |
| `eb37abf` | (see git log) |

### Testing

- [OK] (Add test results)

### Status

[OK] **Completed**

### Next Steps

- None - task complete


## Session 5: 升级 /retrieve formatted_prompt 为结构化记忆 block

**Date**: 2026-04-23
**Task**: 升级 /retrieve formatted_prompt 为结构化记忆 block
**Package**: services/light-mem0
**Branch**: `master`

### Summary

(Add summary)

### Main Changes

| 变更点 | 说明 |
|--------|------|
| `retrieve()` formatted_prompt | 从纯 bullet list 改为 summary + facts 结构化格式 |
| 新增 `_build_formatted_prompt_with_summary` | 按 render_user_designed 逻辑：带优先级说明文字 + [Summary] + [Facts] |
| `raw_list()` 不变 | 该接口无 summary，继续用原有格式 |

**Updated Files**:
- `mem0_runtime.py`

**核心逻辑**：
- summary 中的换行替换为空格，拼入 `[Summary]` 块
- memories 按 retrieve_type 过滤后拼成 `- content` bullet list，放入 `[Facts]` 块
- summary 和 facts 都为空时返回 `""`，保持向后兼容


### Git Commits

| Hash | Message |
|------|---------|
| `pending` | (see git log) |

### Testing

- [OK] (Add test results)

### Status

[OK] **Completed**

### Next Steps

- None - task complete


## Session 6: 整理测试文件 + 新增 embedding 延时测试脚本

**Date**: 2026-04-23
**Task**: 整理测试文件 + 新增 embedding 延时测试脚本
**Package**: services/light-mem0
**Branch**: `master`

### Summary

(Add summary)

### Main Changes

| 内容 | 说明 |
|------|------|
| 测试文件整理 | 将根目录 `test_api.py` / `test_debug_replay_store.py` / `test_embedder_headers.py` / `test_qdrant_filter.py` 统一移至 `tests/` 子目录，新增 `tests/__init__.py` |
| 新增 bench 脚本 | `tests/bench_embedding_latency.py`：从 `[mem0.embedder.config]` 读取配置，asyncio 并发（默认 10）发送 100 次请求，统计 min/max/mean/p50/p95/p99 延时及总耗时/req/s |

**Updated Files**:
- `tests/__init__.py`（新增）
- `tests/bench_embedding_latency.py`（新增）
- `tests/test_api.py`（移动）
- `tests/test_debug_replay_store.py`（移动）
- `tests/test_embedder_headers.py`（移动）
- `tests/test_qdrant_filter.py`（移动）


### Git Commits

| Hash | Message |
|------|---------|
| `e44a69b` | (see git log) |

### Testing

- [OK] (Add test results)

### Status

[OK] **Completed**

### Next Steps

- None - task complete
