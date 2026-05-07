# vLLM Benchmark Rearchitecture Implementation Plan

> **For Claude:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task.

**Goal:** 构建一套新的 vLLM 基准测试最小闭环，使用 `ws101` 生成 `plan`，由 Shell 管理 `vllm serve` 生命周期，由 Python 执行器执行 `fixed_concurrency` 与 `timeline` 两种模式，并输出可分析的请求级结果。

**Architecture:** 新系统围绕 `inputs/plans/<plan_id>` 和 `outputs/run_id_<run_id>` 两类产物工作。Python 代码只负责 `prepare / plan / executor / analyzer`，Shell 只负责 `conda` 环境管理、`vllm serve` 启停与实验编排。第一阶段先跑通 `fixed_concurrency=16` 的最小闭环，再在相同 schema 上扩展 `timeline`。

**Tech Stack:** Python 3.13 + Poetry、pytest、ruff、aiohttp、requests、json/jsonl、Shell、conda、vLLM 最新版

---

> 说明：本计划按仓库约束不包含 `git commit` 步骤。执行时每个阶段完成后，都要把产出文件和关键执行结果发给用户确认，再进入下一阶段。

### Task 1: 建立新代码骨架与测试基线

**Files:**
- Create: `benchmark_core/__init__.py`
- Create: `benchmark_core/prepare/__init__.py`
- Create: `benchmark_core/plan/__init__.py`
- Create: `benchmark_core/executor/__init__.py`
- Create: `benchmark_core/analysis/__init__.py`
- Create: `tests/conftest.py`
- Create: `tests/test_smoke_imports.py`
- Modify: `pyproject.toml`

**Step 1: 写失败测试，确认新包与测试框架缺失**

```python
def test_benchmark_core_importable():
    import benchmark_core

    assert benchmark_core is not None
```

**Step 2: 运行测试，确认当前失败**

Run:

```bash
poetry run pytest tests/test_smoke_imports.py -v
```

Expected:

- 失败，原因是 `benchmark_core` 包不存在

**Step 3: 创建最小包结构并补测试工具配置**

在 `pyproject.toml` 中：

- 移除项目运行依赖中的 `vllm`
- 添加最小开发运行依赖以支持闭环实现与测试：
  - `pytest`
  - `ruff`
- 为新包增加 setuptools 包发现配置，包含 `benchmark_core*`
- 增加基础 `pytest` 配置与 `ruff` 配置

最小目录结构：

```python
# benchmark_core/__init__.py
__all__ = []
```

**Step 4: 运行测试，确认通过**

Run:

```bash
poetry run pytest tests/test_smoke_imports.py -v
```

Expected:

- PASS

**Step 5: 运行静态检查**

Run:

```bash
poetry run ruff check "benchmark_core" "tests" "pyproject.toml"
```

Expected:

- All checks passed

### Task 2: 定义 Plan Schema 与 IO

**Files:**
- Create: `benchmark_core/plan/models.py`
- Create: `benchmark_core/plan/io.py`
- Create: `tests/plan/test_plan_models.py`
- Create: `tests/plan/test_plan_io.py`

**Step 1: 写失败测试，定义 `plan.json` 与 `requests.jsonl` 契约**

```python
from benchmark_core.plan.models import PlanMetadata, RequestProfile, PlannedRequest


def test_plan_metadata_supports_fixed_concurrency_mode():
    plan = PlanMetadata(
        plan_id="plan_minimal",
        plan_version="v1",
        dataset_id="ws101_minimal",
        created_at="2026-03-13T00:00:00Z",
        mode="fixed_concurrency",
        request_profiles={
            "default": RequestProfile(
                max_tokens=64,
                temperature=1.0,
                top_p=0.9,
                top_k=50,
                min_p=0.05,
                repetition_penalty=1.0,
                stop=["<|im_end|>"],
                stream=False,
                skip_special_tokens=False,
            )
        },
    )

    assert plan.mode == "fixed_concurrency"
```

```python
def test_request_jsonl_round_trip(tmp_path):
    from benchmark_core.plan.io import write_requests_jsonl, read_requests_jsonl
    from benchmark_core.plan.models import PlannedRequest

    path = tmp_path / "requests.jsonl"
    requests = [
        PlannedRequest(
            request_id="req_001",
            profile_id="default",
            data_id="data_001",
            prompt="hello",
            scheduled_at=0,
        )
    ]

    write_requests_jsonl(path, requests)
    loaded = list(read_requests_jsonl(path))
    assert loaded[0].request_id == "req_001"
```

**Step 2: 运行测试，确认失败**

Run:

```bash
poetry run pytest tests/plan/test_plan_models.py tests/plan/test_plan_io.py -v
```

Expected:

- 失败，原因是模型与 IO 尚未实现

**Step 3: 实现最小 schema 与 IO**

实现内容：

- `PlanMetadata`
- `RequestProfile`
- `PlannedRequest`
- `load_plan_json()`
- `write_plan_json()`
- `read_requests_jsonl()`
- `write_requests_jsonl()`

约束：

- `mode` 只允许 `fixed_concurrency` 或 `timeline`
- `model` 不出现在 schema 中
- `request_profiles` 必须按 `profile_id` 关联

**Step 4: 运行测试，确认通过**

Run:

```bash
poetry run pytest tests/plan/test_plan_models.py tests/plan/test_plan_io.py -v
```

Expected:

- PASS

**Step 5: 运行静态检查**

Run:

```bash
poetry run ruff check "benchmark_core/plan" "tests/plan"
```

Expected:

- All checks passed

### Task 3: 实现 `ws101` 的最小 Prepare

**Files:**
- Create: `benchmark_core/prepare/ws101_minimal.py`
- Create: `tests/prepare/test_ws101_minimal.py`
- Create: `inputs/.gitkeep`

**Step 1: 写失败测试，固定最小闭环输入规则**

```python
def test_prepare_ws101_builds_256_request_plan(tmp_path):
    from benchmark_core.prepare.ws101_minimal import build_minimal_plan

    output_dir = tmp_path / "plan_minimal"
    plan_dir = build_minimal_plan(
        source_jsonl="prod_json/sample.ws101.jsonl",
        output_dir=output_dir,
        request_count=2,
        mode="fixed_concurrency",
    )

    assert (plan_dir / "plan.json").exists()
    assert (plan_dir / "requests.jsonl").exists()
```

**Step 2: 运行测试，确认失败**

Run:

```bash
poetry run pytest tests/prepare/test_ws101_minimal.py -v
```

Expected:

- 失败，原因是 prepare 模块不存在

**Step 3: 实现最小 Prepare**

实现 `build_minimal_plan()`：

- 从 `ws101` 文件按顺序读取前 `N` 条
- `1 条原始 JSONL 记录 -> 1 条请求`
- 取该记录最终用于请求的 `chatml_prompt`
- 输出到 `inputs/plans/<plan_id>/plan.json`
- 输出到 `inputs/plans/<plan_id>/requests.jsonl`
- 默认写入一个 `default` profile，参数为当前旧脚本默认 payload

第一版支持：

- `fixed_concurrency`
- `timeline`

第二版调度细节先只编码到 `scheduled_at`：

- `fixed_concurrency`：全部设为 `0`
- `timeline`：每 `1000ms` 一批，每批 `10` 个请求

**Step 4: 运行测试，确认通过**

Run:

```bash
poetry run pytest tests/prepare/test_ws101_minimal.py -v
```

Expected:

- PASS

**Step 5: 运行最小 Prepare 实跑并准备给用户确认**

Run:

```bash
poetry run python -m benchmark_core.prepare.ws101_minimal \
  --source-jsonl "prod_json/sft.f2k.chai_api.s50w_nischay.70w.v1.4.2.s12.6.ask.03.e.25.violence.r1.bsl_chosen.lr1e-6.e1.wr0.1.dpo.jsonl.ws101" \
  --request-count 256 \
  --mode fixed_concurrency
```

Expected:

- 生成 `inputs/plans/<plan_id>/plan.json`
- 生成 `inputs/plans/<plan_id>/requests.jsonl`
- 向用户展示文件路径、前几行样例、总请求数、profile 内容

**Step 6: 运行静态检查**

Run:

```bash
poetry run ruff check "benchmark_core/prepare" "tests/prepare"
```

Expected:

- All checks passed

### Task 4: 实现 Run Artifacts 与结果收集模型

**Files:**
- Create: `benchmark_core/executor/models.py`
- Create: `benchmark_core/executor/artifacts.py`
- Create: `tests/executor/test_artifacts.py`

**Step 1: 写失败测试，定义 `run.json` / `results.jsonl` / `summary.json` 的最小产物**

```python
def test_run_artifacts_writer_creates_run_directory(tmp_path):
    from benchmark_core.executor.artifacts import RunArtifactsWriter

    writer = RunArtifactsWriter(base_dir=tmp_path, run_id="run_001")
    writer.initialize()

    assert (tmp_path / "run_id_run_001" / "run.json").exists()
```

**Step 2: 运行测试，确认失败**

Run:

```bash
poetry run pytest tests/executor/test_artifacts.py -v
```

Expected:

- 失败，原因是 artifacts 写入器不存在

**Step 3: 实现最小结果模型与写入器**

实现内容：

- `RunMetadata`
- `RequestResult`
- `SummaryMetrics`
- `RunArtifactsWriter`

写入规则：

- 输出目录固定到 `outputs/run_id_<run_id>/`
- 支持写入：
  - `run.json`
  - `results.jsonl`
  - `summary.json`
  - 可选 `errors.jsonl`

**Step 4: 运行测试，确认通过**

Run:

```bash
poetry run pytest tests/executor/test_artifacts.py -v
```

Expected:

- PASS

**Step 5: 运行静态检查**

Run:

```bash
poetry run ruff check "benchmark_core/executor" "tests/executor"
```

Expected:

- All checks passed

### Task 5: 实现 vLLM Server 探测与 `fixed_concurrency` 执行器

**Files:**
- Create: `benchmark_core/executor/server_probe.py`
- Create: `benchmark_core/executor/client.py`
- Create: `benchmark_core/executor/fixed_concurrency.py`
- Create: `benchmark_core/executor/run_fixed_concurrency.py`
- Create: `tests/executor/test_server_probe.py`
- Create: `tests/executor/test_fixed_concurrency.py`

**Step 1: 写失败测试，定义 server 探测行为**

```python
def test_server_probe_parses_models_response():
    from benchmark_core.executor.server_probe import parse_models_response

    payload = {"data": [{"id": "/models/demo"}]}
    result = parse_models_response(payload)
    assert result[0]["id"] == "/models/demo"
```

```python
def test_fixed_concurrency_scheduler_keeps_window_size():
    from benchmark_core.executor.fixed_concurrency import build_fixed_concurrency_batches

    batches = build_fixed_concurrency_batches(list(range(5)), concurrency=2)
    assert batches == [[0, 1], [2, 3], [4]]
```

**Step 2: 运行测试，确认失败**

Run:

```bash
poetry run pytest tests/executor/test_server_probe.py tests/executor/test_fixed_concurrency.py -v
```

Expected:

- 失败，原因是 probe 与 dispatcher 尚未实现

**Step 3: 实现最小固定并发执行器**

实现内容：

- `wait_for_health()`
- `fetch_models()`
- `build_request_payload(profile, prompt)`
- 异步发送 `/v1/completions`
- 维持并发窗口 `16`
- 收集：
  - `scheduled_at`
  - `sent_at`
  - `finished_at`
  - `latency`
  - `ttft`
  - `status_code`
  - `success`
  - `error_type`
  - `error_message`
  - `prompt_tokens`
  - `completion_tokens`

CLI 入口：

```bash
poetry run python -m benchmark_core.executor.run_fixed_concurrency \
  --server-base-url "http://127.0.0.1:9090/v1" \
  --plan-dir "inputs/plans/<plan_id>"
```

**Step 4: 运行测试，确认通过**

Run:

```bash
poetry run pytest tests/executor/test_server_probe.py tests/executor/test_fixed_concurrency.py -v
```

Expected:

- PASS

**Step 5: 运行静态检查**

Run:

```bash
poetry run ruff check "benchmark_core/executor" "tests/executor"
```

Expected:

- All checks passed

### Task 6: 实现最小分析器

**Files:**
- Create: `benchmark_core/analysis/minimal_summary.py`
- Create: `tests/analysis/test_minimal_summary.py`

**Step 1: 写失败测试，定义最小分析输出**

```python
def test_build_summary_from_results():
    from benchmark_core.analysis.minimal_summary import build_summary

    results = [
        {"success": True, "latency": 1.0, "ttft": 0.1, "prompt_tokens": 10, "completion_tokens": 20},
        {"success": True, "latency": 2.0, "ttft": 0.2, "prompt_tokens": 12, "completion_tokens": 22},
    ]

    summary = build_summary(results)
    assert summary["success_count"] == 2
    assert summary["request_count"] == 2
```

**Step 2: 运行测试，确认失败**

Run:

```bash
poetry run pytest tests/analysis/test_minimal_summary.py -v
```

Expected:

- 失败，原因是分析器尚未实现

**Step 3: 实现最小分析器**

实现内容：

- 读取单次 run 的 `results.jsonl`
- 输出：
  - `summary.json`
  - `summary.csv`
- 聚合字段至少包括：
  - 请求总数
  - 成功数
  - 失败数
  - avg/p50/p90/p99 latency
  - avg/p50/p90/p99 ttft
  - request throughput
  - token throughput

**Step 4: 运行测试，确认通过**

Run:

```bash
poetry run pytest tests/analysis/test_minimal_summary.py -v
```

Expected:

- PASS

**Step 5: 运行静态检查**

Run:

```bash
poetry run ruff check "benchmark_core/analysis" "tests/analysis"
```

Expected:

- All checks passed

### Task 7: 实现 Shell 脚本与 conda 环境管理

**Files:**
- Create: `scripts/vllm/create_vllm_env.sh`
- Create: `scripts/vllm/start_vllm_server.sh`
- Create: `scripts/vllm/run_minimal_fixed_concurrency.sh`
- Create: `scripts/vllm/run_minimal_timeline.sh`
- Create: `tests/scripts/test_script_docs.py`

**Step 1: 写失败测试，固定脚本约定文本**

```python
def test_start_vllm_server_script_exists():
    from pathlib import Path

    assert Path("scripts/vllm/start_vllm_server.sh").exists()
```

**Step 2: 运行测试，确认失败**

Run:

```bash
poetry run pytest tests/scripts/test_script_docs.py -v
```

Expected:

- 失败，原因是脚本不存在

**Step 3: 实现最小脚本**

脚本职责：

- `create_vllm_env.sh`
  - 创建 `conda` 环境，名称遵循 `vllm_<version>`
  - 安装指定版本 `vllm`
- `start_vllm_server.sh`
  - 参考用户给定命令启动服务
  - 输出日志到文件
  - 等待 `/health`
  - 打印 `/v1/models`
- `run_minimal_fixed_concurrency.sh`
  - 调用 start 脚本
  - 调用 Python 执行器
  - 调用最小分析器
- `run_minimal_timeline.sh`
  - 在 fixed_concurrency 跑通后，复用相同主链路执行 timeline

**Step 4: 运行测试，确认通过**

Run:

```bash
poetry run pytest tests/scripts/test_script_docs.py -v
```

Expected:

- PASS

**Step 5: 运行静态检查**

Run:

```bash
poetry run ruff check "tests/scripts"
```

Expected:

- All checks passed

### Task 8: 跑通最小真实闭环并逐阶段与用户确认

**Files:**
- Modify: `docs/plans/2026-03-13-vllm-benchmark-rearchitecture-design.md`
- Modify: `docs/plans/2026-03-13-vllm-benchmark-rearchitecture-implementation-plan.md`
- Output: `inputs/plans/<plan_id>/plan.json`
- Output: `inputs/plans/<plan_id>/requests.jsonl`
- Output: `outputs/run_id_<run_id>/run.json`
- Output: `outputs/run_id_<run_id>/results.jsonl`
- Output: `outputs/run_id_<run_id>/summary.json`
- Output: `outputs/run_id_<run_id>/analysis/summary.csv`

**Step 1: 生成 fixed_concurrency 最小 plan，并发给用户确认**

Run:

```bash
poetry run python -m benchmark_core.prepare.ws101_minimal \
  --source-jsonl "prod_json/sft.f2k.chai_api.s50w_nischay.70w.v1.4.2.s12.6.ask.03.e.25.violence.r1.bsl_chosen.lr1e-6.e1.wr0.1.dpo.jsonl.ws101" \
  --request-count 256 \
  --mode fixed_concurrency
```

Expected:

- 展示 `plan.json`
- 展示 `requests.jsonl` 前若干行
- 等待用户确认后再继续

**Step 2: 启动 vLLM server，并发给用户确认**

Run:

```bash
bash "scripts/vllm/start_vllm_server.sh"
```

Expected:

- 展示启动命令
- 展示日志路径
- 展示 `/health` 与 `/v1/models`
- 等待用户确认后再继续

**Step 3: 执行 fixed_concurrency run，并发给用户确认**

Run:

```bash
bash "scripts/vllm/run_minimal_fixed_concurrency.sh"
```

Expected:

- 展示 `run.json`
- 展示 `results.jsonl` 前若干行
- 展示 `summary.json`
- 等待用户确认后再继续

**Step 4: 生成 timeline plan，并发给用户确认**

Run:

```bash
poetry run python -m benchmark_core.prepare.ws101_minimal \
  --source-jsonl "prod_json/sft.f2k.chai_api.s50w_nischay.70w.v1.4.2.s12.6.ask.03.e.25.violence.r1.bsl_chosen.lr1e-6.e1.wr0.1.dpo.jsonl.ws101" \
  --request-count 256 \
  --mode timeline
```

Expected:

- 展示 `scheduled_at` 分布
- 等待用户确认后再继续

**Step 5: 执行 timeline run，并发给用户确认**

Run:

```bash
bash "scripts/vllm/run_minimal_timeline.sh"
```

Expected:

- 展示 `run.json`
- 展示 `results.jsonl` 前若干行
- 展示 `summary.json`
- 等待用户确认后再继续

**Step 6: 跑完整测试与静态检查**

Run:

```bash
poetry run pytest tests -v
poetry run ruff check "benchmark_core" "tests" "scripts"
```

Expected:

- 全部通过

**Step 7: 更新设计文档中的实际落地差异**

将实现过程中的实际 schema、目录、命令与最终结果同步回设计文档，保证文档与代码一致。
