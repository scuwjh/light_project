# Chat JSONL 评测开发计划

> **给 Claude：** 必须使用子技能 `superpowers:executing-plans` 按任务逐步实现本计划。

**目标：** 将现有 chat JSONL 评测入口收敛为一个单入口 `run_chat_jsonl_benchmark.py`，只负责数据准备、纯 HTTP 写入、纯 HTTP 检索和统一报告导出；服务启动完全移出测试代码。

**架构：** 保留已经验证过的 turn 合并、split/query sampling 和 `mem0` / `EverMemOS` adapter，但把入口层简化成一个 Click CLI。两个 adapter 都改成纯 HTTP benchmark client，只做 ready check、写入、检索和原始结果抓取，不再负责启动或停止服务。CLI 用 `prepare -> write -> retrieve -> report` 四个子命令组成可并行的测试流程，并保留 `query_only` 与 `ctx_plus_query` 两种 query 模式。

**技术栈：** Python 3.12、click、requests、pydantic、pytest、ruff、bash

> 说明：按仓库约束，本计划刻意省略 git commit 步骤。

---

## 范围决策

### 保留内容

- `src/data_prep/turns.py`
- `src/data_prep/splitter.py`
- `src/data_prep/query_sampler.py`
- `src/data_prep/build_dataset.py`
- `src/framework_adapters/base.py`
- `src/framework_adapters/mem0_adapter.py`
- `src/framework_adapters/evermemos_adapter.py`
- `tests/data_prep/*`
- `tests/framework_adapters/*`
- `tests/runners/test_retrieval_runner.py` 里的归一化和错误保留思路

### 退出主路径的内容

- `run_chat_jsonl_parallel_matrix.py`
- `scripts/run_write_matrix.py`
- `src/runners/write_runner.py`
- `src/retrieval_strategies/*`
- 前端和 `ui_view_model` 相关产物

### 行为约束

- benchmark 脚本不得启动或停止 `mem0` / `EverMemOS`
- `Mem0Adapter` 与 `EverMemOSAdapter` 都必须尽可能走纯 HTTP 调用
- 服务启动脚本单独放在 `scripts/services/`
- CLI 必须使用 Click 子命令，保证 `mem0` 与 `evermemos` 的写入可分别并行执行
- CLI 必须有进度条；优先使用 `click.progressbar`，避免引入额外进度条依赖
- CLI 额外提供 `--debug` 调试模式，只用于开发完成后的最小闭环验证，不单独新增 smoke test 脚本
- benchmark 流程不得调用 reset 类接口；需要隔离实验数据时，优先使用新的 collection / run label / group_id
- query mode 仅保留两个：
  - `query_only`
  - `ctx_plus_query`
- 不再保留 `assistant_turn_probe` 作为第一版主流程
- 不再保留旧脚本里的 `max-user-turns-per-user` / `max-pairs-per-user` 入口；统一使用协议化 split 结果

## 目标 CLI 形态

```bash
poetry run python "run_chat_jsonl_benchmark.py" prepare "chat_len_gt_1000_10_users.jsonl" --output-dir "outputs/bench"

poetry run python "run_chat_jsonl_benchmark.py" prepare "chat_len_gt_1000_10_users.jsonl" \
  --output-dir "outputs/debug_bench" \
  --debug

poetry run python "run_chat_jsonl_benchmark.py" write \
  --framework mem0 \
  --prepared-file "outputs/bench/prepared_cases.json" \
  --output-dir "outputs/bench" \
  --run-label "bench_20260311_120000"

poetry run python "run_chat_jsonl_benchmark.py" write \
  --framework evermemos \
  --prepared-file "outputs/bench/prepared_cases.json" \
  --output-dir "outputs/bench" \
  --run-label "bench_20260311_120000"

poetry run python "run_chat_jsonl_benchmark.py" retrieve \
  --prepared-file "outputs/bench/prepared_cases.json" \
  --write-result "outputs/bench/write_runs/mem0__gpt-4o-mini__pair_slice__bench_20260311_120000.json" \
  --query-mode query_only \
  --output-dir "outputs/bench"

poetry run python "run_chat_jsonl_benchmark.py" retrieve \
  --prepared-file "outputs/bench/prepared_cases.json" \
  --write-result "outputs/bench/write_runs/evermemos__gpt-4o-mini__pair_slice__bench_20260311_120000.json" \
  --query-mode ctx_plus_query \
  --output-dir "outputs/bench"

poetry run python "run_chat_jsonl_benchmark.py" retrieve \
  --prepared-file "outputs/debug_bench/prepared_cases.json" \
  --write-result "outputs/debug_bench/write_runs/mem0__gpt-4o-mini__pair_slice__debug_20260311_120000.json" \
  --query-mode query_only \
  --output-dir "outputs/debug_bench" \
  --debug

poetry run python "run_chat_jsonl_benchmark.py" report \
  --prepared-file "outputs/bench/prepared_cases.json" \
  --output-dir "outputs/bench"
```

## 目标代码形态

```python
class BaseBenchmarkAdapter(ABC):
    framework: str
    model_name: str
    ingest_mode: str

    def check_ready(self) -> None: ...
    def write_conversation(self, case: dict[str, Any]) -> dict[str, Any]: ...
    def retrieve(self, runtime_record: dict[str, Any], request_payload: dict[str, Any]) -> dict[str, Any]: ...
    def export_raw_storage(self, runtime_records: list[dict[str, Any]], output_dir: Path) -> Path: ...
```

```python
@click.group()
def cli() -> None:
    pass


@cli.command()
def prepare(...): ...


@cli.command()
def write(...): ...


@cli.command()
def retrieve(...): ...


@cli.command()
def report(...): ...
```

### 任务 1：冻结简化后的数据集契约

**涉及文件：**
- Create: `src/benchmark_models.py`
- Modify: `src/data_prep/build_dataset.py`
- Test: `tests/data_prep/test_build_dataset.py`
- Test: `tests/benchmark/test_models.py`

**步骤 1：先写失败测试**

```python
def test_build_dataset_bundle_supports_max_users_and_filters(tmp_path):
    bundle = build_dataset_bundle(
        input_jsonl,
        seed=7,
        query_ratio=0.3,
        max_users=2,
        include_deleted=False,
        include_folded=False,
        easy_only=False,
    )
    assert bundle["dataset_manifest"]["conversation_count"] == 2


def test_build_dataset_bundle_honors_deleted_folded_and_easy_filters(tmp_path):
    bundle = build_dataset_bundle(
        input_jsonl,
        include_deleted=True,
        include_folded=True,
        easy_only=True,
    )
    turns = bundle["conversation_splits"]["conversations"][0]["turns"]
    assert all(turn["metadata"]["is_easy"] is True for turn in turns)
    assert any(turn["metadata"]["is_del"] is True for turn in turns)
    assert any(turn["metadata"]["is_fold"] is True for turn in turns)


def test_build_dataset_bundle_can_limit_messages_per_conversation(tmp_path):
    bundle = build_dataset_bundle(input_jsonl, max_messages_per_conversation=100)
    assert bundle["conversation_splits"]["conversations"][0]["stats"]["message_count"] <= 100


def test_benchmark_report_models_require_query_modes_and_framework_runs():
    report = BenchmarkReport(
        source_file="sample.jsonl",
        generated_at="2026-03-11T00:00:00+00:00",
        config={"query_modes": ["query_only", "ctx_plus_query"]},
        framework_runs=[],
    )
    assert report.config["query_modes"] == ["query_only", "ctx_plus_query"]
```

**步骤 2：运行测试，确认它们先失败**

运行：

```bash
pytest "tests/data_prep/test_build_dataset.py" "tests/benchmark/test_models.py" -v
```

预期：

- FAIL，因为 `build_dataset_bundle()` 还不支持新的过滤参数
- FAIL，因为 `BenchmarkReport` 模型文件还不存在

**步骤 3：编写最小实现**

- 在 `src/data_prep/build_dataset.py` 中保留现有 turn merge / split / query sampling 逻辑
- 仅新增这些可选参数：
  - `max_users`
  - `max_messages_per_conversation`
  - `include_deleted`
  - `include_folded`
  - `easy_only`
- `normalize_message()` 需要显式保留 `is_del` / `is_fold` / `is_easy`，便于后续过滤测试可断言
- 在 `src/benchmark_models.py` 中定义第一版统一报告模型：
  - `PreparedCaseRecord`
  - `WriteRunSummary`
  - `QueryBenchmarkResult`
  - `ConversationBenchmarkResult`
  - `FrameworkRun`
  - `BenchmarkReport`

**步骤 4：运行测试和静态检查**

运行：

```bash
pytest "tests/data_prep/test_build_dataset.py" "tests/benchmark/test_models.py" -v
ruff check "src/data_prep/build_dataset.py" "src/benchmark_models.py" "tests/data_prep/test_build_dataset.py" "tests/benchmark/test_models.py"
```

预期：

- PASS
- `ruff check` returns 0

### 任务 2：将 Adapter 收敛为纯 HTTP Benchmark Client

**涉及文件：**
- Modify: `src/framework_adapters/base.py`
- Modify: `src/framework_adapters/mem0_adapter.py`
- Modify: `src/framework_adapters/evermemos_adapter.py`
- Modify: `mem0_server/main.py`
- Test: `tests/framework_adapters/test_mem0_adapter.py`
- Test: `tests/framework_adapters/test_evermemos_adapter.py`

**步骤 1：先写失败测试**

```python
def test_mem0_adapter_uses_http_endpoints_for_write_search_and_export(monkeypatch):
    adapter = Mem0Adapter(...)
    adapter.check_ready()
    write_result = adapter.write_conversation(sample_case)
    adapter.retrieve({"runtime_user_id": "u1"}, {"query": "hello"})
    adapter.export_raw_storage([write_result], tmp_path)
    assert recorded_calls == [
        ("GET", "/health"),
        ("POST", "/configure"),
        ("POST", "/memories"),
        ("POST", "/search"),
        ("GET", "/memories"),
    ]


def test_evermemos_adapter_has_no_process_lifecycle_methods():
    adapter = EverMemOSAdapter(...)
    assert not hasattr(adapter, "start_if_needed")
    assert not hasattr(adapter, "stop")


def test_adapter_sources_do_not_keep_sdk_db_or_process_control_coupling():
    mem0_source = Path("src/framework_adapters/mem0_adapter.py").read_text(encoding="utf-8")
    ever_source = Path("src/framework_adapters/evermemos_adapter.py").read_text(encoding="utf-8")
    forbidden = ["psycopg2", "Memory.from_config", "from mem0 import", "subprocess", "lsof", "SIGKILL", "SIGTERM"]
    for token in forbidden:
        assert token not in mem0_source
        assert token not in ever_source
```

**步骤 2：运行测试，确认它们先失败**

运行：

```bash
pytest "tests/framework_adapters/test_mem0_adapter.py" "tests/framework_adapters/test_evermemos_adapter.py" -v
```

预期：

- FAIL，因为 adapter 仍然保留旧生命周期行为或 SDK/DB 耦合
- FAIL，因为 `mem0_server` 还没有统一 `GET /health`

**步骤 3：编写最小实现**

- 在 `mem0_server/main.py` 新增 `GET /health`，返回固定健康状态
- 修改 `BaseWriteAdapter` 为 `BaseBenchmarkAdapter` 风格接口，至少包含：
  - `check_ready()`
  - `write_conversation()`
  - `retrieve()`
  - `export_raw_storage()`
- `Mem0Adapter` 改为纯 HTTP：
  - ready check: `GET /health`
  - runtime config: `POST /configure`
  - write: `POST /memories`
  - retrieval: `POST /search`
  - raw export: 对 `write_conversation()` 返回的每条 runtime record，逐条 `GET /memories?user_id=<runtime_user_id>`
- `EverMemOSAdapter` 保留：
  - ready check: `GET /health`
  - conversation-meta 初始化
  - write: `POST /api/v1/memories`
  - retrieval: `GET /api/v1/memories/search`
  - raw export: 对 `write_conversation()` 返回的每条 runtime record，逐条 `GET /api/v1/memories?group_id=<group_id>`
- 两个 adapter 都不再包含：
  - 启停进程
  - 杀端口
  - 直接连数据库
  - 直接调用本地 SDK
- `EverMemOSAdapter` 中的 `scene` 改为显式参数，不再硬编码隐藏默认值

**步骤 4：运行测试和静态检查**

运行：

```bash
pytest "tests/framework_adapters/test_mem0_adapter.py" "tests/framework_adapters/test_evermemos_adapter.py" -v
rg -n "psycopg2|Memory\\.from_config|from mem0 import|subprocess|lsof|SIGKILL|SIGTERM" \
  "src/framework_adapters/mem0_adapter.py" \
  "src/framework_adapters/evermemos_adapter.py"
ruff check "src/framework_adapters/base.py" "src/framework_adapters/mem0_adapter.py" "src/framework_adapters/evermemos_adapter.py" "mem0_server/main.py" "tests/framework_adapters/test_mem0_adapter.py" "tests/framework_adapters/test_evermemos_adapter.py"
```

预期：

- PASS
- `rg` 无匹配
- `ruff check` returns 0

### 任务 3：增加独立的服务启动脚本

**涉及文件：**
- Create: `scripts/services/start_mem0_server.sh`
- Create: `scripts/services/start_evermemos.sh`
- Modify: `README.md`

**步骤 1：先写失败校验**

运行：

```bash
bash -n "scripts/services/start_mem0_server.sh" "scripts/services/start_evermemos.sh"
```

预期：

- FAIL，因为脚本还不存在

**步骤 2：编写最小实现**

- `start_mem0_server.sh`:
  - 只负责在 `mem0_server/` 内启动 `poetry run python -m uvicorn main:app --host 0.0.0.0 --port <port>`
  - 支持 `--daemon` / `--foreground`，默认后台启动
  - 支持 `--log-file` / `--pid-file`
  - 默认把日志写到 `logs/services/mem0_server.log`
  - 不包含 benchmark 逻辑
- `start_evermemos.sh`:
  - 只负责在 `EverMemOS/` 内启动服务
  - 使用 `uv run python src/run.py`
  - 支持 `--daemon` / `--foreground`，默认后台启动
  - 支持 `--log-file` / `--pid-file`
  - 读取 `.env`
  - 默认把日志写到 `logs/services/evermemos.log`
  - 不包含 benchmark 逻辑
- 在 `README.md` 中新增“服务启动与 benchmark 执行分离”的说明

**步骤 3：运行校验**

运行：

```bash
bash -n "scripts/services/start_mem0_server.sh" "scripts/services/start_evermemos.sh"
rg -n "服务启动与 benchmark 执行分离|后台启动|--log-file|--pid-file" \
  "README.md" \
  "scripts/services/start_mem0_server.sh" \
  "scripts/services/start_evermemos.sh"
```

预期：

- `bash -n` passes
- `rg` 能找到已记录的启动语义

### 任务 4：实现 Query Builder 与 Benchmark Pipeline

**涉及文件：**
- Create: `src/benchmark_pipeline.py`
- Test: `tests/benchmark/test_pipeline.py`
- Reuse: `src/benchmark_models.py`

**步骤 1：先写失败测试**

```python
def test_query_only_mode_uses_current_turn_text_only():
    payload = build_query_payload(
        query_mode="query_only",
        query_turn={"role": "user", "content": "current"},
        ctx_window=[{"role": "assistant", "content": "ctx"}],
    )
    assert payload["query_text"] == "current"


def test_ctx_plus_query_mode_includes_ctx_and_query():
    payload = build_query_payload(
        query_mode="ctx_plus_query",
        query_turn={"role": "user", "content": "current"},
        ctx_window=[{"role": "assistant", "content": "ctx"}],
    )
    assert "CTX:" in payload["query_text"]
    assert "QUERY:" in payload["query_text"]


def test_failed_retrieval_keeps_request_payload_and_error():
    result = run_single_query(...)
    assert result.request_payload["query"] == "current"
    assert result.error["message"] == "boom"
```

**步骤 2：运行测试，确认它们先失败**

运行：

```bash
pytest "tests/benchmark/test_pipeline.py" -v
```

预期：

- FAIL，因为 pipeline 模块还不存在

**步骤 3：编写最小实现**

- 在 `src/benchmark_pipeline.py` 中实现纯函数：
  - `build_ctx_window(...)`
  - `build_query_payload(...)`
  - `run_write_pass(...)`
  - `run_retrieve_pass(...)`
  - `build_framework_report(...)`
  - `build_benchmark_report(...)`
- 明确保留两个 query mode：
  - `query_only`
  - `ctx_plus_query`
- 统一结果归一化逻辑沿用 `tests/runners/test_retrieval_runner.py` 中已经验证过的规则：
  - `rank`
  - `title`
  - `content`
  - `score`
  - `raw_item`
- 失败态必须保留：
  - `request_payload`
  - `error`
  - `timing_ms`

**步骤 4：运行测试和静态检查**

运行：

```bash
pytest "tests/benchmark/test_pipeline.py" "tests/runners/test_retrieval_runner.py" -v
ruff check "src/benchmark_pipeline.py" "tests/benchmark/test_pipeline.py"
```

预期：

- PASS
- `ruff check` returns 0

### 任务 5：实现带进度条的 Click CLI

**涉及文件：**
- Create: `run_chat_jsonl_benchmark.py`
- Create: `requirements-benchmark.txt`
- Test: `tests/benchmark/test_cli.py`

**步骤 1：先写失败测试**

```python
def test_prepare_command_writes_prepared_cases_file(tmp_path):
    result = runner.invoke(cli, ["prepare", "sample.jsonl", "--output-dir", str(tmp_path)])
    assert result.exit_code == 0
    assert (tmp_path / "prepared_cases.json").exists()


def test_write_command_requires_framework_and_emits_progress_summary(tmp_path):
    result = runner.invoke(
        cli,
        [
            "write",
            "--framework",
            "mem0",
            "--prepared-file",
            str(tmp_path / "prepared_cases.json"),
            "--output-dir",
            str(tmp_path),
        ],
    )
    assert result.exit_code == 0
    assert "completed" in result.output.lower()
```

**步骤 2：运行测试，确认它们先失败**

运行：

```bash
pytest "tests/benchmark/test_cli.py" -v
```

预期：

- FAIL，因为 CLI 文件和 Click 依赖清单还不存在

**步骤 3：编写最小实现**

- `requirements-benchmark.txt` 只新增 benchmark CLI 必需依赖：
  - `click>=8.1,<9`
- `run_chat_jsonl_benchmark.py` 使用 Click group，并提供这 4 个子命令：
  - `prepare`
  - `write`
  - `retrieve`
  - `report`
- 四个子命令都支持 `--debug`，但第一版只做固定调试收敛，不暴露额外 matrix 参数：
  - `prepare --debug`：只保留 1 个用户，且只取该用户前 100 条消息进入 prepared dataset
  - `write --debug`：沿用 debug prepared dataset，并输出更明确的 framework/base URL/目标文件摘要
  - `retrieve --debug`：只跑 1 条 query，并把 top hits 摘要打印到 stdout，方便人工检查
  - `report --debug`：允许只汇总 debug run 产物，不触碰正式 run 目录
- `write` / `retrieve` 命令都必须支持：
  - `--framework mem0|evermemos`
  - `--model-name`（仅 `write`，默认 `gpt-4o-mini`）
  - `--ingest-mode user_only|pair_slice`（仅 `write`，默认 `pair_slice`）
  - `--run-label`（仅 `write`；未传时自动生成时间戳，`--debug` 时自动加 `debug_` 前缀）
  - `--query-mode query_only|ctx_plus_query`（仅 `retrieve`）
- `retrieve` 不再额外接收 `--framework` / `--model-name` / `--ingest-mode`：
  - 统一从 `--write-result` 的元数据中恢复 framework/model/run_label/ingest_mode
  - 避免 CLI 双重来源发生冲突
- 在长循环上使用 `click.progressbar`：
  - write: 按 conversation 进度
  - retrieve: 按 query 进度
- 输出目录约定：
  - `prepared_cases.json`
  - `write_runs/<framework>__<model>__<ingest_mode>__<run_label>.json`
  - `retrieval_runs/<framework>__<model>__<ingest_mode>__<run_label>__<query_mode>.json`
  - `benchmark_report.json`

**步骤 4：运行测试和静态检查**

运行：

```bash
pytest "tests/benchmark/test_cli.py" -v
ruff check "run_chat_jsonl_benchmark.py" "tests/benchmark/test_cli.py"
```

预期：

- PASS
- `ruff check` returns 0

### 任务 6：调整旧入口脚本定位并更新文档

**涉及文件：**
- Modify: `README.md`
- Modify: `run_chat_jsonl_framework_tests.py`
- Modify: `run_chat_jsonl_parallel_matrix.py`

**步骤 1：先写失败的文档/行为校验**

运行：

```bash
rg -n "run_chat_jsonl_benchmark.py|deprecated|服务启动与 benchmark 执行分离" "README.md" "run_chat_jsonl_framework_tests.py" "run_chat_jsonl_parallel_matrix.py"
```

预期：

- FAIL，因为新的 benchmark 入口和 deprecated 说明还不存在

**步骤 2：编写最小实现**

- 在 `README.md` 中把推荐入口切换为 `run_chat_jsonl_benchmark.py`
- 明确说明：
  - 服务启动走 `scripts/services/*.sh`
  - benchmark 脚本不再负责起服务
  - 旧脚本进入 deprecated 状态
- 在旧脚本顶部加简短注释：
  - `run_chat_jsonl_framework_tests.py` 是历史一站式脚本
  - `run_chat_jsonl_parallel_matrix.py` 是旧 matrix 包装器，不再作为推荐入口

**步骤 3：运行校验**

运行：

```bash
rg -n "run_chat_jsonl_benchmark.py|deprecated|服务启动与 benchmark 执行分离" "README.md" "run_chat_jsonl_framework_tests.py" "run_chat_jsonl_parallel_matrix.py"
ruff check "run_chat_jsonl_framework_tests.py" "run_chat_jsonl_parallel_matrix.py"
```

预期：

- `rg` finds all required notes
- `ruff check` returns 0

### 任务 7：实现完成后跑一轮 Debug 验证

**涉及文件：**
- Reuse: `run_chat_jsonl_benchmark.py`
- Reuse: `scripts/services/start_mem0_server.sh`
- Reuse: `scripts/services/start_evermemos.sh`
- Inspect: `logs/services/mem0_server.log`
- Inspect: `logs/services/evermemos.log`

**步骤 1：用专用日志启动服务**

运行：

```bash
RUN_LABEL="debug_$(date +%Y%m%d_%H%M%S)"
MEM0_LOG="logs/services/${RUN_LABEL}_mem0_server.log"
EVER_LOG="logs/services/${RUN_LABEL}_evermemos.log"

poetry run bash "scripts/services/start_mem0_server.sh" \
  --daemon \
  --log-file "${MEM0_LOG}" \
  --pid-file "run/${RUN_LABEL}_mem0_server.pid"

poetry run bash "scripts/services/start_evermemos.sh" \
  --daemon \
  --log-file "${EVER_LOG}" \
  --pid-file "run/${RUN_LABEL}_evermemos.pid"
```

预期：

- `mem0` 服务后台启动成功，并输出到本次 debug 专用日志文件
- `EverMemOS` 服务后台启动成功，并输出到本次 debug 专用日志文件

**步骤 2：准备最小 debug 数据集**

运行：

```bash
poetry run python "run_chat_jsonl_benchmark.py" prepare "chat_len_gt_1000_10_users.jsonl" \
  --output-dir "outputs/debug_bench" \
  --debug
```

预期：

- 只保留 1 个用户
- 只包含该用户前 100 条消息
- prepared 数据中只保留 1 条检索 query，用于后续手动检查

**步骤 3：向每个 framework 写入 debug 数据**

运行：

```bash
poetry run python "run_chat_jsonl_benchmark.py" write \
  --framework mem0 \
  --prepared-file "outputs/debug_bench/prepared_cases.json" \
  --output-dir "outputs/debug_bench" \
  --run-label "${RUN_LABEL}" \
  --debug

poetry run python "run_chat_jsonl_benchmark.py" write \
  --framework evermemos \
  --prepared-file "outputs/debug_bench/prepared_cases.json" \
  --output-dir "outputs/debug_bench" \
  --run-label "${RUN_LABEL}" \
  --debug
```

预期：

- 两个 framework 都能完成最小写入
- stdout 会打印基础运行信息，便于确认目标服务和输出文件是否正确
- `mem0` 写入使用独立 collection 名称或等价命名空间，不污染正式实验数据
- `EverMemOS` 写入使用带 `run_label` 的 `group_id`

**步骤 4：检索 1 条 query，并人工检查 top hits**

运行：

```bash
poetry run python "run_chat_jsonl_benchmark.py" retrieve \
  --prepared-file "outputs/debug_bench/prepared_cases.json" \
  --write-result "outputs/debug_bench/write_runs/mem0__gpt-4o-mini__pair_slice__${RUN_LABEL}.json" \
  --query-mode query_only \
  --output-dir "outputs/debug_bench" \
  --debug

poetry run python "run_chat_jsonl_benchmark.py" retrieve \
  --prepared-file "outputs/debug_bench/prepared_cases.json" \
  --write-result "outputs/debug_bench/write_runs/evermemos__gpt-4o-mini__pair_slice__${RUN_LABEL}.json" \
  --query-mode query_only \
  --output-dir "outputs/debug_bench" \
  --debug
```

预期：

- 每个 framework 只检索 1 次
- stdout 至少打印：
  - query 文本摘要
  - top hits 的 `title/content/score` 摘要
- 需要人工核对检索内容是否与该用户前 100 条消息上下文基本一致

**步骤 5：检查本次 debug 专用日志**

运行：

```bash
rg -n "ERROR|Traceback|Exception| 500 |schema|failed" "${MEM0_LOG}" "${EVER_LOG}" || true
cat "${MEM0_LOG}"
cat "${EVER_LOG}"
```

预期：

- 直接检查本次 debug run 的专用日志全文，而不是只看最后 100 行
- 没有明显的 5xx、traceback、连接失败或 schema 校验错误
- 日志中的写入与检索请求数量与 debug run 基本一致

**步骤 6：如果 debug 验证失败，先停止并汇报**

- 如果最小 debug 验证出现任何问题：
  - 先整理问题现象
  - 给出定位结论和修复方案
  - 等用户批准后再继续修改或扩大测试范围
- 如果最小 debug 验证通过：
  - 再继续正式数据集运行或 README 收尾

## 验收检查清单

- `prepare` 命令只做数据准备，不触碰服务
- `write` 命令只写入一个 framework，允许用户并行启动两个进程
- `retrieve` 命令只检索一个 framework + 一个 query mode
- `report` 命令只做汇总，不重跑写入或检索
- `--debug` 模式只服务于开发后的最小闭环验证，不演变成新的 matrix 入口
- `retrieve` 的 framework/model/ingest_mode 只来自 `write-result`，避免多处参数来源冲突
- `Mem0Adapter` 与 `EverMemOSAdapter` 都没有进程生命周期方法
- `query_only` 和 `ctx_plus_query` 两种模式都被保留并有测试覆盖
- 关键长循环都有进度条
- 失败检索会保留 `request_payload` 和 `error`
- 最小 debug 验证会覆盖：
  - 1 个用户
  - 前 100 条消息写入
  - 1 次检索
  - `mem0` / `EverMemOS` 本次 run 专用日志全文检查
- 不重置数据库，debug 与正式实验数据通过 collection / run label / group_id 隔离
- 如果 debug 验证失败，必须先汇报问题和方案，等待批准后再继续

## 建议执行顺序

1. Task 1
2. Task 2
3. Task 4
4. Task 5
5. Task 3
6. Task 6
7. Task 7
