# Mix Window Source Prepare Implementation Plan

> **For Claude:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task.

**Goal:** 构建一个可配置比例、支持去重的 `ws11/ws101` 混合 prepare，并完成 `N=1000` 的最小闭环验证。

**Architecture:** 新增一个独立的 prepare 模块负责读取两份源文件、按业务语义去重、按比例混合并输出中间数据集与统计清单。再复用现有 `ws101_minimal` 的 plan 生成逻辑，从混合数据集继续产出 `plan.json + requests.jsonl` 做最小闭环调试。

**Tech Stack:** Python 3.12, Poetry, pytest, ruff, JSONL

---

### Task 1: 为混合 prepare 写失败测试

**Files:**
- Create: `tests/prepare/test_mix_window_sources.py`
- Test: `tests/prepare/test_mix_window_sources.py`

**Step 1: Write the failing test**

编写测试覆盖：
- 去重时同一业务样本优先保留 `ws101`
- 支持按 `8:2` 比例生成固定数量样本
- 支持一次性生成多个比例目录
- `manifest.json` 记录去重与实际配比统计

**Step 2: Run test to verify it fails**

Run: `poetry run pytest tests/prepare/test_mix_window_sources.py -q`
Expected: FAIL with module/function not found

**Step 3: Write minimal implementation**

先创建空模块与最小 API：
- `benchmark_core/prepare/mix_window_sources.py`

**Step 4: Run test to verify it passes**

Run: `poetry run pytest tests/prepare/test_mix_window_sources.py -q`
Expected: PASS

### Task 2: 复用最小 plan 生成链路

**Files:**
- Modify: `benchmark_core/prepare/ws101_minimal.py`
- Modify: `tests/prepare/test_ws101_minimal.py`

**Step 1: Write the failing test**

补测试验证：
- `build_minimal_plan()` 能从混合后的 `source_mix.jsonl` 读取 prompt
- `data_id` 可优先复用源数据集中的 `data_id`

**Step 2: Run test to verify it fails**

Run: `poetry run pytest tests/prepare/test_ws101_minimal.py -q`
Expected: FAIL on new assertions

**Step 3: Write minimal implementation**

在 `ws101_minimal.py` 中补充对混合数据集字段的兼容读取。

**Step 4: Run test to verify it passes**

Run: `poetry run pytest tests/prepare/test_ws101_minimal.py tests/prepare/test_mix_window_sources.py -q`
Expected: PASS

### Task 3: 生成默认三套比例数据集

**Files:**
- Modify: `benchmark_core/prepare/mix_window_sources.py`
- Create: `inputs/datasets/ws11_ws101_r8_2_n1000/.gitkeep`
- Create: `inputs/datasets/ws11_ws101_r7_3_n1000/.gitkeep`
- Create: `inputs/datasets/ws11_ws101_r5_5_n1000/.gitkeep`

**Step 1: Write the failing test**

在 `test_mix_window_sources.py` 中补充：
- 支持 `--mix 8:2 --mix 7:3 --mix 5:5`
- 产出目录命名稳定

**Step 2: Run test to verify it fails**

Run: `poetry run pytest tests/prepare/test_mix_window_sources.py -q`
Expected: FAIL on missing CLI behavior

**Step 3: Write minimal implementation**

补齐 CLI，多比例批量生成数据集。

**Step 4: Run test to verify it passes**

Run: `poetry run pytest tests/prepare/test_mix_window_sources.py -q`
Expected: PASS

### Task 4: 最小闭环验证

**Files:**
- Modify: `todo_check.md`

**Step 1: Generate mixed dataset**

Run:

```bash
poetry run python -m benchmark_core.prepare.mix_window_sources \
  --source-a "prod_json/...ws11" \
  --source-b "prod_json/...ws101" \
  --source-a-name "ws11" \
  --source-b-name "ws101" \
  --request-count 1000 \
  --mix 8:2 \
  --mix 7:3 \
  --mix 5:5
```

Expected: 生成三套 `inputs/datasets/...` 目录

**Step 2: Build one debug plan**

Run:

```bash
poetry run python -m benchmark_core.prepare.ws101_minimal \
  --source-jsonl "inputs/datasets/ws11_ws101_r8_2_n1000/source_mix.jsonl" \
  --output-dir "inputs" \
  --request-count 1000 \
  --mode fixed_concurrency \
  --fixed-concurrency 16
```

Expected: 生成 `inputs/plans/...`

**Step 3: Verify tests and static checks**

Run:

```bash
poetry run pytest tests -q
poetry run ruff check benchmark_core tests
```

Expected: PASS
