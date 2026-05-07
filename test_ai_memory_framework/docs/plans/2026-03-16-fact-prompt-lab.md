# Fact Prompt Lab Implementation Plan

> **For Claude:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task.

**Goal:** 实现一个独立于正式入库链路的事实抽取实验台，用于快速迭代 mem0 风格事实抽取 prompt，并通过 streamlit 对比不同 prompt/model 的输出结果。

**Architecture:** 复用现有 `prepared_cases` 作为上游输入，新增一套轻量 `fact_prompt_lab` 模块，职责只包含消息渲染、LLM 调用、JSON 解析和结果落盘。对比查看统一走 streamlit，CLI 只负责 prepare/run 两类可复现实验动作。

**Tech Stack:** Python、click、streamlit、pytest、ruff

---

### Task 1: 定义最小结构和失败测试

**Files:**
- Create: `tests/fact_prompt_lab/test_renderer.py`
- Create: `tests/fact_prompt_lab/test_runner.py`
- Create: `tests/fact_prompt_lab/test_prepare_cases.py`

**Step 1:** 写 `renderer` 失败测试，约束官方格式输出为 `role: content` 按顺序拼接。

**Step 2:** 写 `runner` 失败测试，约束能解析 `{"facts": [...]}`、代码块 JSON、空响应三种情况。

**Step 3:** 写 `prepare-cases` 失败测试，约束能从 `prepared_cases` 中切出事实实验 case，并保留 `conversation_id/messages/input_text`。

### Task 2: 实现核心模块

**Files:**
- Create: `src/fact_prompt_lab/__init__.py`
- Create: `src/fact_prompt_lab/schema.py`
- Create: `src/fact_prompt_lab/renderer.py`
- Create: `src/fact_prompt_lab/runner.py`
- Create: `src/fact_prompt_lab/prepare_cases.py`

**Step 1:** 在 `schema.py` 中定义 `FactCase`、`FactRunResult`、`PromptSpec`。

**Step 2:** 在 `renderer.py` 中实现 `render_official_messages()`，只复用官方 `parse_messages()` 的文本格式，不直接依赖 mem0 源码。

**Step 3:** 在 `runner.py` 中实现：
- prompt 加载
- 消息渲染
- LLM 调用
- JSON 清洗和 `facts` 解析
- latency / usage / raw_response 结果记录

**Step 4:** 在 `prepare_cases.py` 中实现：
- 从 `prepared_cases.json` 抽取 fact cases
- 支持 `pair_slice` / `window_10`
- 支持限制 case 数量，便于快速调试

### Task 3: 实现 CLI 入口

**Files:**
- Create: `run_fact_prompt_lab.py`

**Step 1:** 添加 `prepare-cases` 子命令。

**Step 2:** 添加 `run` 子命令。

**Step 3:** `run` 支持基础参数：
- `--fact-cases-file`
- `--prompt-file`
- `--prompt-name`
- `--model-name`
- `--output-dir`
- `--max-cases`
- `--debug`

**Step 4:** 结果输出到 `outputs/prompt_lab/`，使用 JSONL 存逐条结果，JSON 存 run summary。

### Task 4: 实现 streamlit 对比界面

**Files:**
- Create: `streamlit_fact_prompt_lab.py`

**Step 1:** 支持选择多个结果文件。

**Step 2:** 支持按 `case_id/conversation_id/prompt_name/model_name` 过滤。

**Step 3:** 每个 case 展示：
- 原始 messages
- rendered input
- facts
- raw_response
- latency / usage

**Step 4:** 多结果文件并排展示同一个 case 的差异。

### Task 5: 最小闭环验证

**Files:**
- Modify: `HOW_TO_RUN.md`
- Modify: `README.md`

**Step 1:** 运行定向 pytest，确认核心结构正确。

**Step 2:** 用一个小 prompt 文件和少量 fact cases 跑一次 `run_fact_prompt_lab.py run --debug`。

**Step 3:** 启动 `streamlit_fact_prompt_lab.py`，人工确认 compare 页面能正常筛选和查看。

**Step 4:** 运行 `ruff check` 覆盖新文件。

**Step 5:** 更新文档，只补充命令行使用和 streamlit 入口，不扩散到正式 benchmark 主流程。
