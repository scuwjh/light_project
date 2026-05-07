# Memory Simulator Implementation Plan

> **For Claude:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task.

**Goal:** 构建一个离线 memory simulator，用 `prepared_cases` 按 `window_10` 多轮模拟 fact 提取、embedding 召回、官方/自定义 update 决策与内存状态演化，并提供结果 demo。

**Architecture:** 复用现有 `fact_prompt_lab` 的 prompt/model 调用、run identity、JSONL 续跑逻辑，新建 `memory_simulator` 模块承接多轮会话模拟。内存不落向量数据库，只保存在进程内结构，并在每轮将输入、facts、召回、update 决策、memory before/after 逐条落盘到 JSONL，供 Streamlit 回放。

**Tech Stack:** Python, click, requests, pydantic, tqdm, streamlit, pytest, ruff

---

### Task 1: 轮次切分与 schema

**Files:**
- Create: `src/memory_simulator/schema.py`
- Create: `src/memory_simulator/prepare_rounds.py`
- Test: `tests/memory_simulator/test_prepare_rounds.py`

**Step 1: Write the failing test**
- 验证从 `prepared_cases` 中按 `window_10` 生成 conversation round 序列。
- 验证 `--max-size` 语义是限制 conversation 数，不是 round 数。

**Step 2: Run test to verify it fails**
Run: `pytest "tests/memory_simulator/test_prepare_rounds.py" -q`
Expected: FAIL，模块不存在。

**Step 3: Write minimal implementation**
- 定义 simulator 的 round/case/result schema。
- 实现 `build_simulation_cases_from_prepared_bundle(...)`。

**Step 4: Run test to verify it passes**
Run: `pytest "tests/memory_simulator/test_prepare_rounds.py" -q`
Expected: PASS。

### Task 2: 召回与内存状态机

**Files:**
- Create: `src/memory_simulator/retriever.py`
- Create: `src/memory_simulator/memory_state.py`
- Test: `tests/memory_simulator/test_retriever.py`
- Test: `tests/memory_simulator/test_memory_state.py`

**Step 1: Write the failing test**
- 验证余弦相似度 top-k 召回。
- 验证 `UPDATE/DELETE/ADD/NONE` 应用到内存状态后的 before/after 行为。

**Step 2: Run tests to verify they fail**
Run: `pytest "tests/memory_simulator/test_retriever.py" "tests/memory_simulator/test_memory_state.py" -q`
Expected: FAIL，模块不存在。

**Step 3: Write minimal implementation**
- 实现 embedding 相似度检索。
- 实现内存状态机和 action history。

**Step 4: Run tests to verify they pass**
Run: `pytest "tests/memory_simulator/test_retriever.py" "tests/memory_simulator/test_memory_state.py" -q`
Expected: PASS。

### Task 3: Simulator runner 与 CLI

**Files:**
- Create: `src/memory_simulator/runner.py`
- Create: `run_memory_simulator.py`
- Test: `tests/memory_simulator/test_cli.py`

**Step 1: Write the failing test**
- 验证 debug 模式下可以不访问真实 LLM/embedding，完整产出 summary + results。
- 验证多 prompt / 多 model 交叉运行与 `--max-size`。

**Step 2: Run test to verify it fails**
Run: `pytest "tests/memory_simulator/test_cli.py" -q`
Expected: FAIL，CLI 不存在。

**Step 3: Write minimal implementation**
- 复用 `fact_prompt_lab.runner` 的 prompt 调用能力。
- 接入默认官方 update prompt 与可选自定义 update prompt。
- 落盘 `outputs/memory_simulator/runs/*.json` 与 `results/*.jsonl`。

**Step 4: Run test to verify it passes**
Run: `pytest "tests/memory_simulator/test_cli.py" -q`
Expected: PASS。

### Task 4: Streamlit demo

**Files:**
- Create: `src/memory_simulator/viewer.py`
- Create: `streamlit_memory_simulator.py`
- Test: `tests/memory_simulator/test_viewer.py`

**Step 1: Write the failing test**
- 验证能发现 run summary。
- 验证可按 prompt/model/case/round 聚合并读取 JSONL。

**Step 2: Run test to verify it fails**
Run: `pytest "tests/memory_simulator/test_viewer.py" -q`
Expected: FAIL。

**Step 3: Write minimal implementation**
- 实现 run summary 发现、结果加载、round 过滤。
- 页面展示 input/facts/retrieval/update/memory before-after。

**Step 4: Run test to verify it passes**
Run: `pytest "tests/memory_simulator/test_viewer.py" -q`
Expected: PASS。

### Task 5: 文档与验证

**Files:**
- Create: `docs/memory-simulator.md`
- Modify: `README.md`

**Step 1: Write docs**
- 说明 CLI 用法、输入文件要求、输出目录、demo 启动方式。

**Step 2: Run targeted verification**
Run: `pytest "tests/memory_simulator" -q`
Expected: PASS。
Run: `ruff check "run_memory_simulator.py" "streamlit_memory_simulator.py" "src/memory_simulator" "tests/memory_simulator"`
Expected: PASS。

**Step 3: Run debug smoke**
Run: `poetry run python "run_memory_simulator.py" run ... --debug`
Expected: 产出 summary + results，前端可读。
