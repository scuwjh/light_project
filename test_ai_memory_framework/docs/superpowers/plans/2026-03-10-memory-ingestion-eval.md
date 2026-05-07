# Memory Ingestion Eval Implementation Plan

> **For agentic workers:** REQUIRED: Use superpowers:subagent-driven-development (if subagents available) or superpowers:executing-plans to implement this plan. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 构建统一的对话切分与记忆入库评测流水线，稳定产出 8 个实验单元的写入结果与原始存储导出。

**Architecture:** 先把原始 JSONL 统一转换成 turn 级协议数据，再由写入执行器调用 `mem0` / `EverMemOS` adapter 跑 8 个实验单元，输出标准化 `write_runs` 与 raw storage 文件。保留现有已验证写入逻辑，但把切分、adapter、runner 解耦。

**Tech Stack:** Python 3.12、JSON/JSONL、requests、mem0、EverMemOS、本地文件协议。

---

## Context Background

当前仓库已有可运行的写入测试脚本：
- `run_chat_jsonl_framework_tests.py`
- `run_chat_jsonl_parallel_matrix.py`

这些脚本已经证明如下组合可运行：
- `mem0` / `EverMemOS`
- `gpt-4o-mini` / `gpt-5-mini`
- `user_only` / `pair_slice`

但当前问题是：
1. 数据切分、框架调用、结果导出耦合在单个脚本内。
2. 输出还是实验临时结果，不是协议化资产。
3. 后续 retrieval 和前端都需要稳定的写入基座。

本计划只解决“入库评测”这条线，不实现 retrieval，也不实现前端。它的交付物将作为另外两份计划的上游输入。

## Scope and Dependencies

### In scope
- turn 归并
- `900/100` 与自适应比例切分
- 固定 query 抽样清单生成
- 8 个实验单元的写入
- 写入结果标准化导出
- 原始存储导出

### Out of scope
- retrieval strategy 执行
- 前端页面开发
- 自动化评分

### Downstream consumers
- `Memory Retrieval Eval` 计划读取 `dataset_manifest.json`、`conversation_splits.json`、`write_runs/...`
- `Memory Comparison Frontend` 计划后续读取 `ui_view_model.json`，但该文件不在本计划内实现

---

## File Structure

### Existing files to reuse or refactor
- Modify: `run_chat_jsonl_framework_tests.py`
- Modify: `run_chat_jsonl_parallel_matrix.py`
- Reference: `chat_len_gt_1000_10_users.jsonl`

### New files
- Create: `schemas/dataset_manifest.schema.json`
- Create: `schemas/conversation_splits.schema.json`
- Create: `schemas/write_run.schema.json`
- Create: `src/experiment_protocol/__init__.py`
- Create: `src/experiment_protocol/ids.py`
- Create: `src/experiment_protocol/io.py`
- Create: `src/experiment_protocol/models.py`
- Create: `src/data_prep/__init__.py`
- Create: `src/data_prep/turns.py`
- Create: `src/data_prep/splitter.py`
- Create: `src/data_prep/query_sampler.py`
- Create: `src/data_prep/build_dataset.py`
- Create: `src/framework_adapters/__init__.py`
- Create: `src/framework_adapters/base.py`
- Create: `src/framework_adapters/mem0_adapter.py`
- Create: `src/framework_adapters/evermemos_adapter.py`
- Create: `src/runners/__init__.py`
- Create: `src/runners/write_runner.py`
- Create: `scripts/build_conversation_splits.py`
- Create: `scripts/run_write_matrix.py`

### Tests
- Create: `tests/experiment_protocol/test_ids.py`
- Create: `tests/experiment_protocol/test_models.py`
- Create: `tests/data_prep/test_turns.py`
- Create: `tests/data_prep/test_splitter.py`
- Create: `tests/data_prep/test_query_sampler.py`
- Create: `tests/framework_adapters/test_mem0_adapter.py`
- Create: `tests/framework_adapters/test_evermemos_adapter.py`
- Create: `tests/runners/test_write_runner.py`

---

## Chunk 1: Protocol and Split Dataset

### Task 1: Add protocol schemas for manifest, conversation splits, and write runs

**Files:**
- Create: `schemas/dataset_manifest.schema.json`
- Create: `schemas/conversation_splits.schema.json`
- Create: `schemas/write_run.schema.json`
- Test: `tests/experiment_protocol/test_models.py`

- [ ] **Step 1: Write the failing schema existence test**
- [ ] **Step 2: Run `pytest tests/experiment_protocol/test_models.py::test_ingestion_schema_files_exist -v` and confirm FAIL**
- [ ] **Step 3: Add minimal JSON schema placeholders with correct `title` and `type`**
- [ ] **Step 4: Re-run the same pytest command and confirm PASS**
- [ ] **Step 5: Commit**

```bash
git add schemas tests/experiment_protocol/test_models.py
git commit -m "docs: add ingestion protocol schemas"
```

### Task 2: Define stable IDs and protocol models

**Files:**
- Create: `src/experiment_protocol/ids.py`
- Create: `src/experiment_protocol/models.py`
- Create: `src/experiment_protocol/__init__.py`
- Test: `tests/experiment_protocol/test_ids.py`
- Test: `tests/experiment_protocol/test_models.py`

- [ ] **Step 1: Write failing tests for stable `conversation_id`, `turn_id`, and `experiment_unit` generation**
- [ ] **Step 2: Run targeted pytest and confirm import failure**
- [ ] **Step 3: Implement minimal stable ID helpers and protocol dataclasses/pydantic models**
- [ ] **Step 4: Re-run pytest for `tests/experiment_protocol` and confirm PASS**
- [ ] **Step 5: Commit**

```bash
git add src/experiment_protocol tests/experiment_protocol
git commit -m "feat: add ingestion protocol ids and models"
```

### Task 3: Extract and test turn merge logic

**Files:**
- Create: `src/data_prep/turns.py`
- Create: `src/data_prep/__init__.py`
- Test: `tests/data_prep/test_turns.py`

- [ ] **Step 1: Write failing test for consecutive same-role messages merging into one turn**
- [ ] **Step 2: Run `pytest tests/data_prep/test_turns.py -v` and confirm FAIL**
- [ ] **Step 3: Move the already validated merge logic out of `run_chat_jsonl_framework_tests.py` into `src/data_prep/turns.py`**
- [ ] **Step 4: Re-run `pytest tests/data_prep/test_turns.py -v` and confirm PASS**
- [ ] **Step 5: Commit**

```bash
git add src/data_prep/turns.py tests/data_prep/test_turns.py
git commit -m "feat: extract turn merge logic"
```

### Task 4: Implement fixed and adaptive split rules

**Files:**
- Create: `src/data_prep/splitter.py`
- Test: `tests/data_prep/test_splitter.py`

- [ ] **Step 1: Write failing tests for `fixed_900_100` and `adaptive_ratio` modes**
- [ ] **Step 2: Run `pytest tests/data_prep/test_splitter.py -v` and confirm FAIL**
- [ ] **Step 3: Implement `split_turns(...)` with exact rule behavior**
- [ ] **Step 4: Re-run `pytest tests/data_prep/test_splitter.py -v` and confirm PASS**
- [ ] **Step 5: Commit**

```bash
git add src/data_prep/splitter.py tests/data_prep/test_splitter.py
git commit -m "feat: implement ingestion split rules"
```

### Task 5: Implement fixed-seed query sampler

**Files:**
- Create: `src/data_prep/query_sampler.py`
- Test: `tests/data_prep/test_query_sampler.py`

- [ ] **Step 1: Write failing tests for deterministic query sampling and role filtering**
- [ ] **Step 2: Run `pytest tests/data_prep/test_query_sampler.py -v` and confirm FAIL**
- [ ] **Step 3: Implement ratio-based sampling with explicit `seed` recording and assistant probe support**
- [ ] **Step 4: Re-run `pytest tests/data_prep/test_query_sampler.py -v` and confirm PASS**
- [ ] **Step 5: Commit**

```bash
git add src/data_prep/query_sampler.py tests/data_prep/test_query_sampler.py
git commit -m "feat: add deterministic query sampler"
```

### Task 6: Export dataset bundle CLI

**Files:**
- Create: `src/data_prep/build_dataset.py`
- Create: `src/experiment_protocol/io.py`
- Create: `scripts/build_conversation_splits.py`
- Test: `tests/data_prep/test_splitter.py`

- [ ] **Step 1: Write a failing test that `build_dataset_bundle(...)` returns manifest and split payloads**
- [ ] **Step 2: Run targeted pytest and confirm FAIL**
- [ ] **Step 3: Implement bundle builder and CLI command that writes `dataset_manifest.json` and `conversation_splits.json`**
- [ ] **Step 4: Re-run relevant pytest suite and confirm PASS**
- [ ] **Step 5: Commit**

```bash
git add src/data_prep/build_dataset.py src/experiment_protocol/io.py scripts/build_conversation_splits.py tests/data_prep
git commit -m "feat: export ingestion dataset bundle"
```

---

## Chunk 2: Adapters and Write Runner

### Task 7: Define framework adapter interface

**Files:**
- Create: `src/framework_adapters/base.py`
- Create: `src/framework_adapters/__init__.py`
- Test: `tests/framework_adapters/test_mem0_adapter.py`

- [ ] **Step 1: Write failing contract test for `write_conversation`, `export_raw_storage`, and `experiment_unit`**
- [ ] **Step 2: Run targeted pytest and confirm FAIL**
- [ ] **Step 3: Implement abstract base adapter**
- [ ] **Step 4: Re-run pytest and confirm PASS**
- [ ] **Step 5: Commit**

```bash
git add src/framework_adapters/base.py src/framework_adapters/__init__.py tests/framework_adapters/test_mem0_adapter.py
git commit -m "feat: define write adapter interface"
```

### Task 8: Extract `mem0` adapter

**Files:**
- Create: `src/framework_adapters/mem0_adapter.py`
- Modify: `run_chat_jsonl_framework_tests.py`
- Test: `tests/framework_adapters/test_mem0_adapter.py`

- [ ] **Step 1: Write failing test for `mem0__model__mode` experiment unit naming and config creation**
- [ ] **Step 2: Run pytest and confirm FAIL**
- [ ] **Step 3: Move validated mem0 config, add flow, and raw storage export into `Mem0Adapter`**
- [ ] **Step 4: Re-run pytest and confirm PASS**
- [ ] **Step 5: Commit**

```bash
git add src/framework_adapters/mem0_adapter.py run_chat_jsonl_framework_tests.py tests/framework_adapters/test_mem0_adapter.py
git commit -m "refactor: extract mem0 ingestion adapter"
```

### Task 9: Extract `EverMemOS` adapter

**Files:**
- Create: `src/framework_adapters/evermemos_adapter.py`
- Modify: `run_chat_jsonl_framework_tests.py`
- Test: `tests/framework_adapters/test_evermemos_adapter.py`

- [ ] **Step 1: Write failing test for `EverMemOSAdapter` naming and port binding metadata**
- [ ] **Step 2: Run pytest and confirm FAIL**
- [ ] **Step 3: Move validated lifecycle, health-check, write, fetch, and raw export logic into `EverMemOSAdapter`**
- [ ] **Step 4: Re-run pytest and confirm PASS**
- [ ] **Step 5: Commit**

```bash
git add src/framework_adapters/evermemos_adapter.py run_chat_jsonl_framework_tests.py tests/framework_adapters/test_evermemos_adapter.py
git commit -m "refactor: extract evermemos ingestion adapter"
```

### Task 10: Implement standardized write runner for 8 experiment units

**Files:**
- Create: `src/runners/__init__.py`
- Create: `src/runners/write_runner.py`
- Create: `scripts/run_write_matrix.py`
- Modify: `run_chat_jsonl_parallel_matrix.py`
- Test: `tests/runners/test_write_runner.py`

- [ ] **Step 1: Write failing test that unit enumeration returns exactly 8 experiment units**
- [ ] **Step 2: Run pytest and confirm FAIL**
- [ ] **Step 3: Implement write runner that consumes split bundle and exports `write_runs/<experiment_unit>.json`**
- [ ] **Step 4: Adapt the parallel launcher to delegate to the new runner**
- [ ] **Step 5: Re-run `pytest tests/runners/test_write_runner.py -v` and confirm PASS, then commit**

```bash
git add src/runners/write_runner.py scripts/run_write_matrix.py run_chat_jsonl_parallel_matrix.py tests/runners/test_write_runner.py
git commit -m "feat: add ingestion write runner"
```

---

## Execution Order

### Must finish first
1. Task 1-6
- Protocol and split bundle

### Can start after Task 1-6
2. Task 7-10
- Adapters and write runner

### Parallel notes
- `mem0` adapter and `EverMemOS` adapter can be implemented in parallel after Task 7.
- `run_chat_jsonl_parallel_matrix.py` integration can wait until both adapters and write runner are stable.

---

## Reviewer Focus

Review these points first:
1. 切分规则是否精确实现了 `900/100` 与 `adaptive_ratio`。
2. query 抽样是否固定 seed、可复现。
3. adapter 是否只负责框架差异，不掺入 retrieval 或前端逻辑。
4. `write_runs` 是否足够稳定供 retrieval 阶段复用。

---

Plan complete and saved to `docs/superpowers/plans/2026-03-10-memory-ingestion-eval.md`. Ready to execute?
