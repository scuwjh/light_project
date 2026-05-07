# Fact Prompt Lab Run Matrix Implementation Plan

> **For Claude:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task.

**Goal:** 扩展 `run_fact_prompt_lab.py run`，支持多 prompt 文件与多模型交叉运行，并具备稳定输出文件名、异步追加写入、进度条展示、按 case 续跑去重能力。

**Architecture:** 在 `src/fact_prompt_lab/runner.py` 增加稳定 run key、结果文件索引、按 `case_id` 续跑过滤、并发执行与逐条追加落盘；CLI 只负责解析多值参数并顺序调度每个组合。唯一运行单元固定为 `fact_cases_md5 + prompt_file_name + prompt_md5 + model_name`，避免重复跑同一组合。

**Tech Stack:** Python、click、tqdm、pytest、ruff

---

### Task 1: 先写失败测试

**Files:**
- Modify: `tests/fact_prompt_lab/test_runner.py`
- Modify: `tests/fact_prompt_lab/test_cli.py`

**Step 1:** 写 runner 失败测试，约束稳定 run key 包含输入 md5 / prompt / model，并且同一组合重复运行时不追加重复 case。

**Step 2:** 写 CLI 失败测试，约束 `--prompt-file` / `--model-name` 支持多次传入并做交叉运行。

**Step 3:** 写 resume 失败测试，约束第二次运行时跳过已完成 `case_id`，结果 JSONL 不重复增长。

### Task 2: 实现 runner 核心能力

**Files:**
- Modify: `src/fact_prompt_lab/runner.py`

**Step 1:** 添加输入文件 md5 / prompt md5 计算和稳定 run token 生成。

**Step 2:** 添加 JSONL 已完成结果索引，按 `case_id` 过滤待跑任务。

**Step 3:** 添加线程池并发执行，future 完成后立即 append 到 JSONL。

**Step 4:** 返回更完整的 summary：`scheduled_count / skipped_count / written_count / error_count / run_key`。

### Task 3: 实现 CLI 多组合调度和进度条

**Files:**
- Modify: `run_fact_prompt_lab.py`

**Step 1:** `--prompt-file` 改成 `multiple=True`。

**Step 2:** `--model-name` 改成 `multiple=True`。

**Step 3:** 为每个 prompt x model 组合顺序执行一轮 runner。

**Step 4:** 用 `tqdm` 展示每个组合的进度条。

### Task 4: 自测与文档

**Files:**
- Modify: `docs/fact-prompt-lab.md`

**Step 1:** 跑定向 pytest。

**Step 2:** 跑本地 `--debug` 多组合闭环，验证：
- 交叉运行生效
- 结果文件稳定
- 第二次运行会跳过已完成 case
- JSONL 不重复追加

**Step 3:** 运行 `ruff check`。
