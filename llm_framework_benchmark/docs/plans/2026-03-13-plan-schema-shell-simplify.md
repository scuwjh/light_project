# Plan Schema And Shell Simplify Implementation Plan

> **For Claude:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task.

**Goal:** 将调度参数移入 `plan.json`，让 `requests.jsonl` 只承载请求实体，并把运行脚本收敛为三行配置的极简入口。

**Architecture:** `PlanMetadata` 增加 `request_file` 与 `schedule_config`，executor 只从 `plan.json` 读取调度方式和请求文件位置。prepare 负责生成新的 plan/request 结构。shell 层新增独立的空闲端口探测脚本，并提供一个单入口最小运行脚本，通过三行配置完成启动、执行和分析。

**Tech Stack:** Python 3.12, poetry, aiohttp, tqdm, bash

---

### Task 1: 调整 plan schema 与 IO

**Files:**
- Modify: `benchmark_core/plan/models.py`
- Modify: `benchmark_core/plan/io.py`
- Test: `tests/plan/test_plan_models.py`
- Test: `tests/plan/test_plan_io.py`

**Step 1: Write the failing test**
- 为 `PlanMetadata` 增加 `request_file`、`schedule_config`
- 为 `PlannedRequest` 移除 `scheduled_at`

**Step 2: Run test to verify it fails**
Run: `poetry run pytest tests/plan/test_plan_models.py tests/plan/test_plan_io.py -q`
Expected: FAIL

**Step 3: Write minimal implementation**
- 增加 `FixedConcurrencyConfig` / `TimelineConfig` 的最小 dataclass 或等价结构
- 保持 JSON round-trip

**Step 4: Run test to verify it passes**
Run: `poetry run pytest tests/plan/test_plan_models.py tests/plan/test_plan_io.py -q`
Expected: PASS

### Task 2: 调整 prepare 与调度执行读取方式

**Files:**
- Modify: `benchmark_core/prepare/ws101_minimal.py`
- Modify: `benchmark_core/executor/run_fixed_concurrency.py`
- Modify: `benchmark_core/executor/run_timeline.py`
- Modify: `benchmark_core/executor/timeline.py`
- Test: `tests/prepare/test_ws101_minimal.py`
- Test: `tests/executor/test_timeline.py`

**Step 1: Write the failing test**
- prepare 生成的新 `plan.json` 要带 `schedule_config` 和 `request_file`
- `requests.jsonl` 不再含 `scheduled_at`
- timeline executor 从 `plan.schedule_config` 读取节奏

**Step 2: Run test to verify it fails**
Run: `poetry run pytest tests/prepare/test_ws101_minimal.py tests/executor/test_timeline.py -q`
Expected: FAIL

**Step 3: Write minimal implementation**
- fixed 读取 `schedule_config.concurrency`
- timeline 读取 `schedule_config.batch_size` 和 `schedule_config.interval_ms`

**Step 4: Run test to verify it passes**
Run: `poetry run pytest tests/prepare/test_ws101_minimal.py tests/executor/test_timeline.py -q`
Expected: PASS

### Task 3: 极简 shell 与端口探测脚本

**Files:**
- Create: `scripts/vllm/find_available_port.sh`
- Create: `scripts/vllm/run_minimal_plan.sh`
- Modify: `tests/scripts/test_script_docs.py`
- Modify: `todo_check.md`

**Step 1: Write the failing test**
- 脚本存在性和 bash 语法验证切到新脚本

**Step 2: Run test to verify it fails**
Run: `poetry run pytest tests/scripts/test_script_docs.py -q`
Expected: FAIL

**Step 3: Write minimal implementation**
- 顶部只保留三行配置：`VLLM_ARGS`、`PLAN_NAME`、`VLLM_PYTHON`
- 空闲端口探测独立到 `find_available_port.sh`
- 运行脚本自动根据 plan mode 分发 executor

**Step 4: Run test to verify it passes**
Run: `poetry run pytest tests/scripts/test_script_docs.py -q`
Expected: PASS

### Task 4: 全量验证

**Files:**
- Verify only

**Step 1: Run full test suite**
Run: `poetry run pytest tests -v`
Expected: PASS

**Step 2: Run lint**
Run: `poetry run ruff check benchmark_core tests`
Expected: PASS
