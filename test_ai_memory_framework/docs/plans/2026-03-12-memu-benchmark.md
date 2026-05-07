# MemU Benchmark 接入实施计划

> **For Claude:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task.

**Goal:** 在当前 benchmark 框架下新增 MemU 支持，包括独立启动脚本、写入适配、检索适配，以及配套文档与验证。

**Architecture:** 继续沿用现有 `mem0` / `EverMemOS` 的纯 HTTP 适配模式。新增一个 `MemUAdapter`，benchmark 只负责把 prepared cases 转成 MemU HTTP 请求，并把检索结果统一归一化，不在测试脚本中承担服务拉起职责。

**Tech Stack:** Python 3.12、Click、pytest、requests、tqdm、MemU 官方 `memU-server`

---

### Task 1: 锁定 MemU 接口契约

**Files:**
- Modify: `README.md`
- Modify: `HOW_TO_RUN.md`
- Create: `docs/plans/2026-03-12-memu-benchmark.md`

**Step 1: 确认官方接口与运行方式**

- 参考官方主仓库与 `memU-server` README，确认：
  - FastAPI 默认端口
  - `POST /memorize`
  - `POST /retrieve`
  - Docker 依赖与本地启动方式

**Step 2: 固化本仓库接入边界**

- 约定：
  - benchmark 仅调用 MemU HTTP API
  - MemU 服务通过仓库内独立 `sh` 启动脚本管理
  - benchmark 输出统一结构，保留 MemU 原始响应

### Task 2: 先写失败测试

**Files:**
- Create: `tests/framework_adapters/test_memu_adapter.py`
- Modify: `tests/benchmark/test_cli.py`
- Modify: `tests/benchmark/test_pipeline.py`

**Step 1: 写 `MemUAdapter` 构造与 base_url 失败测试**

- 验证：
  - 默认端口解析
  - 显式 `api_base` 优先
  - `check_ready()` 调用健康接口

**Step 2: 写写入失败测试**

- 验证：
  - `write_conversation()` 会把 prepared case 转成 MemU `/memorize` 请求
  - 返回 runtime 标识与原始响应快照

**Step 3: 写检索失败测试**

- 验证：
  - `retrieve()` 会调用 `/retrieve`
  - 返回结果可以被现有 pipeline 归一化

**Step 4: 跑测试确认失败**

- Run: `pytest -q "tests/framework_adapters/test_memu_adapter.py" "tests/benchmark/test_cli.py" "tests/benchmark/test_pipeline.py"`

### Task 3: 实现 MemU adapter

**Files:**
- Create: `src/framework_adapters/memu_adapter.py`
- Modify: `src/framework_adapters/__init__.py`
- Modify: `run_chat_jsonl_benchmark.py`

**Step 1: 实现最小 adapter**

- 包含：
  - `base_url`
  - `check_ready()`
  - `write_conversation()`
  - `capture_write_result()`
  - `retrieve()`
  - `export_raw_storage()`

**Step 2: 对齐 benchmark 参数**

- 在 CLI 中新增：
  - `--framework memu`
  - `--memu-api-port`
  - `--memu-api-base`

**Step 3: 只做必要字段映射**

- 写入映射：
  - `train_turns -> content[]`
- 检索映射：
  - MemU 返回文本命中列表 -> `title/content/raw_item`

### Task 4: 接入 MemU 服务脚本

**Files:**
- Create: `scripts/services/start_memu_server.sh`
- Modify: `.env`
- Modify: `.gitignore`

**Step 1: 接入官方源码目录**

- 将 `memU-server` 收到仓库根目录相邻位置，作为本地服务源码目录使用

**Step 2: 编写统一启动脚本**

- 约定：
  - 支持 `--daemon` / `--foreground`
  - 日志写入 `logs/services/memu_current.log`
  - PID 写入 `run/memu.pid`
  - 优先读取根目录 `.env`

**Step 3: 补齐 MemU 所需环境变量**

- 以 `.env` 作为唯一入口
- 不再从临时文档读取配置

### Task 5: 文档与验证

**Files:**
- Modify: `README.md`
- Modify: `HOW_TO_RUN.md`

**Step 1: 更新使用说明**

- 增加：
  - 如何启动 MemU 依赖与服务
  - 如何执行 MemU 写入
  - 如何执行 MemU 检索

**Step 2: 完成验证**

- Run: `pytest -q "tests/framework_adapters/test_memu_adapter.py" "tests/benchmark/test_cli.py" "tests/benchmark/test_pipeline.py"`
- Run: `ruff check "run_chat_jsonl_benchmark.py" "src" "tests/framework_adapters" "tests/benchmark"`

**Step 3: 最小联调**

- 用现有 `prepared_cases.json` 或 `--debug` 数据：
  - 启动 MemU 服务
  - 跑一次 `write`
  - 跑一次 `retrieve`
  - 检查输出文件与服务日志
