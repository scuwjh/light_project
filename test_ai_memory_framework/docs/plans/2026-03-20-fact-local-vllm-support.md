# Fact Prompt Lab Local vLLM Support Implementation Plan

> **For Claude:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task.

**Goal:** 为 `run_fact_prompt_lab.py` 增加 `--local-vllm-endpoint`，并沿用 `memory simulator` 的正式调用路径完成文档和最小闭环验证。

**Architecture:** CLI 负责解析本地 vLLM endpoint 并从 `/v1/models` 自动解析模型名，然后把解析后的 `model_name` 和 `openai_base_url` 传给 `src/fact_prompt_lab/runner.py`。runner 继续复用已有 OpenAI 兼容请求逻辑，不新增旁路入口。

**Tech Stack:** Click、requests、pytest、ruff、现有 fact prompt lab runner

---

### Task 1: 为 CLI 添加失败测试

**Files:**
- Modify: `tests/fact_prompt_lab/test_cli.py`

**Step 1: 写一个失败测试**

- 新增 `test_run_command_supports_local_vllm_endpoint`
- 断言 CLI 会：
  - 调用 `resolve_openai_model_name(base_url=...)`
  - 用解析出的模型名覆盖 `--model-name`
  - 把 `openai_base_url` 透传给 `run_openai_fact_cases(...)`

**Step 2: 运行单测验证失败**

Run: `pytest "tests/fact_prompt_lab/test_cli.py::test_run_command_supports_local_vllm_endpoint" -q --import-mode=importlib`

Expected: FAIL，提示 `run` 命令不接受该参数或没有透传逻辑。

### Task 2: 实现 local vLLM 正式入口

**Files:**
- Modify: `run_fact_prompt_lab.py`
- Modify: `src/fact_prompt_lab/runner.py`

**Step 1: 最小实现**

- 在 CLI 上增加 `--local-vllm-endpoint`
- 若传入该参数：
  - 调用 `resolve_openai_model_name(base_url=...)`
  - 打印解析出的模型名
  - 覆盖传入的 `--model-name`
- 在 `run_openai_fact_cases(...)` 增加 `openai_base_url`
- 在内部调用 `build_openai_response_fn(..., base_url_override=openai_base_url)`

**Step 2: 运行相关测试**

Run: `pytest "tests/fact_prompt_lab/test_runner.py" "tests/fact_prompt_lab/test_cli.py" -q --import-mode=importlib`

Expected: PASS

### Task 3: 更新运行文档

**Files:**
- Modify: `HOW_TO_RUN.md`

**Step 1: 补充命令行文档**

- 给 `fact prompt lab` 增加 `--local-vllm-endpoint` 示例
- 给 `memory simulator` 增加对应说明
- 明确：
  - 默认空，空则走现有环境变量/网关
  - 指定后自动请求 `/v1/models`
  - `--model-name` 会被解析结果覆盖

### Task 4: 做真实小样本闭环

**Files:**
- Read/Write: `outputs/prompt_lab/`

**Step 1: 跑真实命令**

Run: `poetry run python "run_fact_prompt_lab.py" run --fact-cases-file "outputs/prompt_lab/fact_cases.json" --prompt-file "prompts/fact_lab/v2.3.txt" --model-name "ignored-model-name" --local-vllm-endpoint "http://192.168.12.229:8000/v1" --output-dir "outputs/prompt_lab" --max-size 3`

**Step 2: 验证结果**

- 确认 CLI 打印解析模型名
- 确认 `outputs/prompt_lab/results/*.jsonl` 和 `outputs/prompt_lab/runs/*.json` 落盘
- 抽查至少一条结果内容和 `error_count`

### Task 5: 完成前验证

**Files:**
- Modify: `run_fact_prompt_lab.py`
- Modify: `src/fact_prompt_lab/runner.py`
- Modify: `tests/fact_prompt_lab/test_cli.py`
- Modify: `HOW_TO_RUN.md`

**Step 1: 运行静态检查和语法检查**

Run: `ruff check "run_fact_prompt_lab.py" "src/fact_prompt_lab/runner.py" "tests/fact_prompt_lab/test_cli.py" "tests/fact_prompt_lab/test_runner.py"`

Run: `poetry run python -m py_compile "run_fact_prompt_lab.py" "src/fact_prompt_lab/runner.py"`

**Step 2: 整理实际结果**

- 明确哪些命令已通过
- 明确真实闭环的输出文件路径
