# Dataset Plan Decouple Implementation Plan

> **For Claude:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task.

**Goal:** 将 `dataset` 与 `plan` 解耦，使实验运行单元变为 `dataset x plan x vllm config`，避免 plan 复制数据内容。

**Architecture:** `inputs/datasets/` 只保留数据内容，`inputs/plans/` 只保留调度配置与请求 profile。executor 通过 `--dataset-jsonl` 读取数据，通过 `--plan-dir` 读取调度配置。matrix shell 读取 datasets 列表、plans 列表、serve 配置列表，做三维笛卡尔积。

**Tech Stack:** Python 3.12, Poetry, pytest, Bash

---

### Task 1: 调整 plan schema 测试

**Files:**
- Modify: `tests/plan/test_plan_models.py`
- Modify: `tests/plan/test_plan_io.py`

**Step 1: Write the failing test**

补测试验证：
- `PlanMetadata` 不再要求 `dataset_id`
- `PlanMetadata` 不再包含 `request_file`
- `PlanMetadata` 只保留 `plan_id / plan_version / created_at / mode / schedule_config / request_profiles`

**Step 2: Run test to verify it fails**

Run: `poetry run pytest tests/plan/test_plan_models.py tests/plan/test_plan_io.py -q`
Expected: FAIL on missing fields / validation mismatch

**Step 3: Write minimal implementation**

修改 `benchmark_core/plan/models.py` 与 `benchmark_core/plan/io.py`

**Step 4: Run test to verify it passes**

Run: `poetry run pytest tests/plan/test_plan_models.py tests/plan/test_plan_io.py -q`
Expected: PASS

### Task 2: 调整 executor 读取 dataset-jsonl

**Files:**
- Modify: `benchmark_core/executor/run_fixed_concurrency.py`
- Modify: `benchmark_core/executor/run_timeline.py`
- Test: `tests/prepare/test_ws101_minimal.py`

**Step 1: Write the failing test**

补测试验证：
- 生成 plan 时不再生成 `requests.jsonl`
- executor 运行时从 CLI 的 `--dataset-jsonl` 读取数据

**Step 2: Run test to verify it fails**

Run: `poetry run pytest tests/prepare/test_ws101_minimal.py -q`
Expected: FAIL on old request_file assertions

**Step 3: Write minimal implementation**

让 `build_minimal_plan()` 只写 `plan.json`

**Step 4: Run test to verify it passes**

Run: `poetry run pytest tests/prepare/test_ws101_minimal.py -q`
Expected: PASS

### Task 3: 生成固定并发 plan shell

**Files:**
- Create: `scripts/prepare/generate_fixed_concurrency_plans.sh`
- Modify: `tests/scripts/test_script_docs.py`

**Step 1: Write the failing test**

补测试验证：
- 新脚本存在
- 语法正确
- 默认会针对 3 个 dataset 各生成 `c8/c16/c32/c64` 四套 plan

**Step 2: Run test to verify it fails**

Run: `poetry run pytest tests/scripts/test_script_docs.py -q`
Expected: FAIL on missing script

**Step 3: Write minimal implementation**

新增极简 shell，固定跑 3 个 dataset × 4 个并发。

**Step 4: Run test to verify it passes**

Run: `poetry run pytest tests/scripts/test_script_docs.py -q`
Expected: PASS

### Task 4: 调整 matrix shell 到 dataset x plan x serve

**Files:**
- Modify: `scripts/vllm/run_experiment_matrix.sh`
- Create: `configs/datasets/default_matrix.txt`

**Step 1: Write the failing test**

补测试验证：
- matrix shell 读取 datasets 列表
- executor 调用时传 `--dataset-jsonl`

**Step 2: Run test to verify it fails**

Run: `poetry run pytest tests/scripts/test_script_docs.py -q`
Expected: FAIL on missing dataset matrix content

**Step 3: Write minimal implementation**

修改 matrix shell 做 `dataset x plan x serve` 笛卡尔积。

**Step 4: Run test to verify it passes**

Run: `poetry run pytest tests/scripts/test_script_docs.py -q`
Expected: PASS

### Task 5: 生成轻量 plan 与更新运行文档

**Files:**
- Modify: `HOW_TO_RUN.md`
- Modify: `todo_check.md`

**Step 1: Generate plans**

Run:

```bash
bash scripts/prepare/generate_fixed_concurrency_plans.sh
```

Expected: 生成 3 个 dataset 各自的 4 个 fixed plan

**Step 2: Verify**

Run:

```bash
poetry run pytest tests -q
poetry run ruff check benchmark_core tests
```

Expected: PASS
