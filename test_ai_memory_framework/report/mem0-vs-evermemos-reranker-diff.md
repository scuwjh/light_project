# Mem0 与 EverMemOS Reranker 差异说明

更新时间：2026-03-11

## 1. 结论摘要

- Mem0 当前使用的是 `llm_reranker`，本质是“LLM 打分重排”，默认在 `search` 阶段生效。
- EverMemOS 当前没有 `llm_reranker` 这个命名，统一叫 `rerank_service`，通过 `vllm/deepinfra` 的 rerank 接口重排。
- 两者最关键差异在“默认行为”：
  - Mem0：当前服务侧 `search` 不暴露 `rerank` 开关，底层默认 `rerank=True`。
  - EverMemOS：API 默认 `retrieve_method=keyword`，不会触发 reranker；只有 `hybrid/agentic` 会触发。

## 2. 命名与定位差异

### 2.1 Mem0

- 命名：`llm_reranker`
- 配置入口：`mem0_server/main.py` 中 `DEFAULT_CONFIG["reranker"]`
- 生效位置：`Memory.search(...)` 的向量检索结果返回前做 rerank

### 2.2 EverMemOS

- 命名：`rerank_service`（无 `llm_reranker` / `llm_ranker`）
- 配置入口：环境变量 `RERANK_PROVIDER` / `RERANK_BASE_URL` / `RERANK_MODEL`
- 生效位置：检索链路中的 `_rerank(...)`，由 `retrieve_method` 决定是否进入

## 3. 调用方式差异

### 3.1 Mem0：LLM 聊天接口逐条打分

- `llm_reranker` 对候选文档逐条构造 prompt，调用 `self.llm.generate_response(...)`。
- 当 provider 为 `openai` 时，最终调用 `client.chat.completions.create(...)`。
- 结果行为：给每条候选加 `rerank_score`，按分数排序，再按 `top_k` 截断。

特点：

- 不是独立 rerank API。
- 候选文档越多，额外延迟越明显（近似线性增长）。

### 3.2 EverMemOS：专用 rerank HTTP 接口

- 统一通过 `get_rerank_service().rerank_memories(...)` 调用。
- 主 provider 支持 `vllm` 或 `deepinfra`，并支持 fallback。
- `vllm` 走 `POST {RERANK_BASE_URL}`，请求体 `model/query/documents`。
- `deepinfra` 走 `POST {RERANK_BASE_URL}/{model}`，请求体 `queries/documents`。
- 内部支持 batch 与并发控制（`RERANK_BATCH_SIZE`、`RERANK_MAX_CONCURRENT`）。

特点：

- 是独立 rerank 服务调用。
- 不是“每条文档一次聊天补全”的模式。

## 4. 生效环节差异（检索方法维度）

### 4.1 Mem0

- 发生在 `search` 阶段（向量检索后、返回前）。
- 当前服务层未暴露 `rerank` 参数，默认会启用底层默认行为。

### 4.2 EverMemOS

- `keyword`：不走 rerank。
- `vector`：不走 rerank（直接向量检索结果）。
- `hybrid`：走 rerank（keyword + vector 合并后重排）。
- `rrf`：不走 rerank（仅 RRF 融合）。
- `agentic`：多轮流程中会走 1 次或多次 rerank。

## 5. 默认是否启用

### 5.1 Mem0

- 默认启用（当前仓库这套服务配置和调用方式下）。
- 触发原因：`search` 路径默认 `rerank=True`，且配置里存在 `reranker`。

### 5.2 EverMemOS

- API 默认不启用。
- 触发原因：`RetrieveMemRequest.retrieve_method` 默认值是 `keyword`。
- 只有请求明确指定 `retrieve_method=hybrid` 或 `retrieve_method=agentic` 才会触发 reranker。

## 6. 对当前 benchmark 的直接影响

当前 `src/framework_adapters/evermemos_adapter.py` 检索请求未传 `retrieve_method`，因此实际走 EverMemOS 默认 `keyword`，不触发 reranker。

这会导致与 Mem0 的对比出现“开关不对齐”：

- Mem0 很可能已开启 rerank。
- EverMemOS 当前默认未开启 rerank。
