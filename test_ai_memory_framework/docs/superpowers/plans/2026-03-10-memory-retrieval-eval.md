# Memory Retrieval Eval Implementation Plan

> **For agentic workers:** REQUIRED: Use superpowers:subagent-driven-development (if subagents available) or superpowers:executing-plans to implement this plan. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 基于统一切分数据和写入产物，完成 8 个实验单元的检索评测，并实现 3 个 retrieval strategy 的标准化结果导出。

**Architecture:** retrieval 层不再直接读取原始对话或手写 query，而是消费标准化 `conversation_splits.json` 和 `write_runs/...`。通过可插拔 strategy 构造 query，再由 framework adapter 做调用，最终统一归一化到 `retrieval_runs/<strategy>/<experiment_unit>.json`。

**Tech Stack:** Python 3.12、JSON、requests、mem0、EverMemOS、本地文件协议。

---

## Context Background

这份计划依赖“入库评测计划”的交付物：
- `dataset_manifest.json`
- `conversation_splits.json`
- `write_runs/<experiment_unit>.json`
- 对应的原始存储导出

当前仓库已有一个 [test_mem0_retrieval.py](/Users/shiluan/repos/tasks_by_claudecode/test_ai_memory_framework/test_mem0_retrieval.py) 作为单点验证脚本，但它存在明显不足：
1. query 是手写的，不来自统一数据协议。
2. 不支持多 strategy。
3. 不支持 8 个实验单元统一对比。
4. 不产出可供前端使用的富结果格式。

因此本计划要把 retrieval 从临时脚本升级为可扩展实验执行器。

## Scope and Dependencies

### In scope
- retrieval strategy 抽象
- 3 个 strategy 的完整实现
- 8 个实验单元的 retrieval 执行
- request/response/raw/normalized 结果导出
- 结果归一化与错误态记录

### Out of scope
- 对话切分
- 写入执行
- 前端 UI 实现

### Upstream dependency
- `Memory Ingestion Eval` 计划必须先完成 Task 1-10

### Downstream consumer
- `Memory Comparison Frontend` 计划读取 retrieval 结果并构建 `ui_view_model.json`

---

## File Structure

### Existing files to reuse or refactor
- Reference: `test_mem0_retrieval.py`
- Modify: `run_chat_jsonl_framework_tests.py` only if retrieval-specific adapter hooks are missing
- Reference: `docs/superpowers/specs/2026-03-10-memory-eval-platform-design.md`

### New files
- Create: `schemas/retrieval_run.schema.json`
- Create: `src/retrieval_strategies/__init__.py`
- Create: `src/retrieval_strategies/base.py`
- Create: `src/retrieval_strategies/s1_raw_user_turn.py`
- Create: `src/retrieval_strategies/s2_ctx_plus_query.py`
- Create: `src/retrieval_strategies/s3_assistant_turn_probe.py`
- Create: `src/runners/retrieval_runner.py`
- Create: `scripts/run_retrieval_matrix.py`

### Tests
- Create: `tests/retrieval_strategies/test_s1_raw_user_turn.py`
- Create: `tests/retrieval_strategies/test_s2_ctx_plus_query.py`
- Create: `tests/retrieval_strategies/test_s3_assistant_turn_probe.py`
- Create: `tests/runners/test_retrieval_runner.py`

---

## Chunk 1: Retrieval Strategy Contract

### Task 1: Define retrieval strategy interface

**Files:**
- Create: `src/retrieval_strategies/base.py`
- Create: `src/retrieval_strategies/__init__.py`
- Test: `tests/retrieval_strategies/test_s1_raw_user_turn.py`

- [ ] **Step 1: Write failing test asserting the base strategy exposes `strategy_id`, `strategy_version`, `supports_role`, and `build_query_payload`**
- [ ] **Step 2: Run `pytest tests/retrieval_strategies/test_s1_raw_user_turn.py::test_base_strategy_contract -v` and confirm FAIL**
- [ ] **Step 3: Implement the abstract base strategy class**
- [ ] **Step 4: Re-run the same pytest command and confirm PASS**
- [ ] **Step 5: Commit**

```bash
git add src/retrieval_strategies/base.py src/retrieval_strategies/__init__.py tests/retrieval_strategies/test_s1_raw_user_turn.py
git commit -m "feat: define retrieval strategy contract"
```

### Task 2: Implement `s1_raw_user_turn`

**Files:**
- Create: `src/retrieval_strategies/s1_raw_user_turn.py`
- Test: `tests/retrieval_strategies/test_s1_raw_user_turn.py`

- [ ] **Step 1: Write failing test verifying the payload uses only current query turn text**
- [ ] **Step 2: Run `pytest tests/retrieval_strategies/test_s1_raw_user_turn.py -v` and confirm FAIL**
- [ ] **Step 3: Implement `RawUserTurnStrategy`**
- [ ] **Step 4: Re-run pytest and confirm PASS**
- [ ] **Step 5: Commit**

```bash
git add src/retrieval_strategies/s1_raw_user_turn.py tests/retrieval_strategies/test_s1_raw_user_turn.py
git commit -m "feat: add raw user turn retrieval strategy"
```

### Task 3: Implement `s2_ctx_plus_query`

**Files:**
- Create: `src/retrieval_strategies/s2_ctx_plus_query.py`
- Test: `tests/retrieval_strategies/test_s2_ctx_plus_query.py`

- [ ] **Step 1: Write failing test verifying the payload contains both CTX and current query**
- [ ] **Step 2: Run `pytest tests/retrieval_strategies/test_s2_ctx_plus_query.py -v` and confirm FAIL**
- [ ] **Step 3: Implement `ContextPlusQueryStrategy` with stable prompt format**
- [ ] **Step 4: Re-run pytest and confirm PASS**
- [ ] **Step 5: Commit**

```bash
git add src/retrieval_strategies/s2_ctx_plus_query.py tests/retrieval_strategies/test_s2_ctx_plus_query.py
git commit -m "feat: add ctx plus query retrieval strategy"
```

### Task 4: Implement `s3_assistant_turn_probe`

**Files:**
- Create: `src/retrieval_strategies/s3_assistant_turn_probe.py`
- Test: `tests/retrieval_strategies/test_s3_assistant_turn_probe.py`

- [ ] **Step 1: Write failing test asserting assistant-only support and payload generation**
- [ ] **Step 2: Run `pytest tests/retrieval_strategies/test_s3_assistant_turn_probe.py -v` and confirm FAIL**
- [ ] **Step 3: Implement `AssistantTurnProbeStrategy`**
- [ ] **Step 4: Re-run pytest and confirm PASS**
- [ ] **Step 5: Commit**

```bash
git add src/retrieval_strategies/s3_assistant_turn_probe.py tests/retrieval_strategies/test_s3_assistant_turn_probe.py
git commit -m "feat: add assistant turn probe retrieval strategy"
```

---

## Chunk 2: Retrieval Runner and Result Normalization

### Task 5: Define retrieval result schema and normalizer

**Files:**
- Create: `schemas/retrieval_run.schema.json`
- Create: `src/runners/retrieval_runner.py`
- Test: `tests/runners/test_retrieval_runner.py`

- [ ] **Step 1: Write failing test verifying normalized result items always keep `rank`, `title`, `content`, `score`, and `raw_item`**
- [ ] **Step 2: Run `pytest tests/runners/test_retrieval_runner.py::test_normalize_response_item_keeps_required_fields -v` and confirm FAIL**
- [ ] **Step 3: Implement a result normalizer that maps framework-specific responses into the shared shape**
- [ ] **Step 4: Re-run pytest and confirm PASS**
- [ ] **Step 5: Commit**

```bash
git add schemas/retrieval_run.schema.json src/runners/retrieval_runner.py tests/runners/test_retrieval_runner.py
git commit -m "feat: add retrieval result normalization"
```

### Task 6: Implement matrix retrieval runner over 8 experiment units

**Files:**
- Modify: `src/runners/retrieval_runner.py`
- Create: `scripts/run_retrieval_matrix.py`
- Test: `tests/runners/test_retrieval_runner.py`

- [ ] **Step 1: Write failing test that the runner emits one file per `strategy x experiment_unit` combination**
- [ ] **Step 2: Run pytest and confirm FAIL**
- [ ] **Step 3: Implement retrieval loop reading `conversation_splits.json` and `write_runs/...`**
- [ ] **Step 4: Ensure output path follows `retrieval_runs/<strategy>/<experiment_unit>.json`**
- [ ] **Step 5: Re-run pytest and confirm PASS, then commit**

```bash
git add src/runners/retrieval_runner.py scripts/run_retrieval_matrix.py tests/runners/test_retrieval_runner.py
git commit -m "feat: add retrieval matrix runner"
```

### Task 7: Record request payloads, timing, and error states explicitly

**Files:**
- Modify: `src/runners/retrieval_runner.py`
- Test: `tests/runners/test_retrieval_runner.py`

- [ ] **Step 1: Write failing test verifying a failed retrieval still produces a structured result record with `error` and `request_payload`**
- [ ] **Step 2: Run targeted pytest and confirm FAIL**
- [ ] **Step 3: Implement error-preserving runner behavior**
- [ ] **Step 4: Re-run pytest and confirm PASS**
- [ ] **Step 5: Commit**

```bash
git add src/runners/retrieval_runner.py tests/runners/test_retrieval_runner.py
git commit -m "feat: preserve retrieval error states in results"
```

---

## Chunk 3: Execution and Review Readiness

### Task 8: Add a small-sample retrieval smoke command

**Files:**
- Modify: `scripts/run_retrieval_matrix.py`
- Reference: `chat_len_gt_1000_10_users.jsonl`

- [ ] **Step 1: Add CLI options for sampling a small subset of conversations and queries**
- [ ] **Step 2: Run the retrieval matrix on a small sample against already-written experiment units**
- [ ] **Step 3: Verify outputs appear under each strategy directory**
- [ ] **Step 4: Save a short run note under `outputs/` for reviewer reference**
- [ ] **Step 5: Commit**

```bash
git add scripts/run_retrieval_matrix.py outputs
git commit -m "chore: add retrieval smoke execution path"
```

---

## Execution Order

### Must finish first
1. Task 1-4
- Strategy contract and three strategy implementations

### Can start after Task 1-4
2. Task 5-7
- Retrieval runner and normalization

### Can start last
3. Task 8
- Smoke execution and artifact capture

### Parallel notes
- `s1`, `s2`, `s3` can be assigned to three different agents after Task 1.
- Result normalization and matrix runner should be done by a separate agent familiar with adapter contracts.

---

## Reviewer Focus

Review these points first:
1. `s1/s2/s3` 是否真的是独立 strategy，而不是脚本里的 if/else 分支。
2. `query_role`, `strategy_id`, `strategy_version` 是否在每条结果中显式记录。
3. `raw request`, `raw response`, `normalized response`, `error` 是否清晰分层。
4. assistant probe 是否只在设计允许的 query 上运行。

---

Plan complete and saved to `docs/superpowers/plans/2026-03-10-memory-retrieval-eval.md`. Ready to execute?
