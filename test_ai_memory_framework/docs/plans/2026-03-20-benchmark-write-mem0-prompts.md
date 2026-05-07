# Benchmark Write Mem0 Prompt Override Implementation Plan

> **For Claude:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task.

**Goal:** 为 `run_chat_jsonl_benchmark.py write` 增加 mem0 专用的 fact prompt、update prompt 和本地 vLLM endpoint 参数，并让这些配置进入正式的 mem0 adapter/configure 链路。

**Architecture:** CLI 只负责收集 `write` 命令的 mem0 专用参数并放入 `adapter_config`。`build_adapter()` 将这些参数收敛到 `Mem0Adapter.args` 与 `env_map`，再由 `Mem0Adapter.build_config()` 显式生成 mem0 官方配置字段，避免新增旁路调用。

**Tech Stack:** Click、pytest、requests、现有 benchmark pipeline 和 mem0 adapter

---

### Task 1: 为 CLI 与 adapter 写失败测试

**Files:**
- Modify: `tests/benchmark/test_cli.py`
- Modify: `tests/framework_adapters/test_mem0_adapter.py`

**Step 1: 写 failing tests**

- 新增 `build_adapter()` 测试，断言：
  - `adapter.args.mem0_fact_prompt` / `mem0_update_prompt` 能收到 CLI 透传值
  - `adapter.env_map["LLM_BASE_URL"]` 在传入 `local_vllm_endpoint` 后被覆盖
  - `adapter.args.mem0_llm_model` 会被 `/v1/models` 解析出的模型名覆盖
- 新增 `Mem0Adapter.build_config()` 测试，断言：
  - `custom_fact_extraction_prompt`
  - `custom_update_memory_prompt`
  - `llm.config.openai_base_url`
  - `llm.config.model`

**Step 2: 运行测试确认失败**

Run: `pytest "tests/benchmark/test_cli.py" "tests/framework_adapters/test_mem0_adapter.py" -q --import-mode=importlib`

Expected: FAIL，提示缺少新字段或没有透传逻辑。

### Task 2: 实现 write 命令参数与 adapter 配置

**Files:**
- Modify: `run_chat_jsonl_benchmark.py`
- Modify: `src/framework_adapters/mem0_adapter.py`

**Step 1: 最小实现**

- 给 `write` 命令新增：
  - `--mem0-fact-prompt-file`
  - `--mem0-update-prompt-file`
  - `--local-vllm-endpoint`
- 仅在 `framework == "mem0"` 时读取这些参数
- 若传入 `--local-vllm-endpoint`：
  - 自动请求 `/v1/models`
  - 用第一个模型 ID 覆盖 mem0 的 LLM model
  - 同时把 `LLM_BASE_URL` 覆盖到该 endpoint
- `Mem0Adapter.build_config()` 增加：
  - `custom_fact_extraction_prompt`
  - `custom_update_memory_prompt`
  - 用 `mem0_llm_model` 优先覆盖 `self.model_name`

**Step 2: 运行测试**

Run: `pytest "tests/benchmark/test_cli.py" "tests/framework_adapters/test_mem0_adapter.py" -q --import-mode=importlib`

Expected: PASS

### Task 3: 更新运行文档

**Files:**
- Modify: `HOW_TO_RUN.md`

**Step 1: 补写 mem0 write 示例**

- 增加带 prompt 文件和 `--local-vllm-endpoint` 的正式命令示例
- 明确这些参数当前只对 `mem0` 生效

### Task 4: 做最小 debug 闭环

**Files:**
- Read/Write: `outputs/debug/`

**Step 1: 真实跑最小样本**

- 使用小 prepared file
- 跑 `framework=mem0`
- 显式传入：
  - `--mem0-fact-prompt-file`
  - `--mem0-update-prompt-file`
  - `--local-vllm-endpoint`

**Step 2: 验证结果**

- CLI 能正常完成
- mem0 server 能成功接收配置
- write 结果正常落盘

### Task 5: 完成前验证

**Files:**
- Modify: `run_chat_jsonl_benchmark.py`
- Modify: `src/framework_adapters/mem0_adapter.py`
- Modify: `tests/benchmark/test_cli.py`
- Modify: `tests/framework_adapters/test_mem0_adapter.py`
- Modify: `HOW_TO_RUN.md`

**Step 1: 跑验证命令**

Run: `pytest "tests/benchmark/test_cli.py" "tests/framework_adapters/test_mem0_adapter.py" -q --import-mode=importlib`

Run: `ruff check "run_chat_jsonl_benchmark.py" "src/framework_adapters/mem0_adapter.py" "tests/benchmark/test_cli.py" "tests/framework_adapters/test_mem0_adapter.py"`

Run: `poetry run python -m py_compile "run_chat_jsonl_benchmark.py" "src/framework_adapters/mem0_adapter.py"`
