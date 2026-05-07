# Fact Prompt Lab

`Fact Prompt Lab` 用来单独调试 `mem0` 风格的事实抽取 prompt，不触发正式记忆入库。

它的目标是把这条链路拆出来单独迭代：

1. 从 `prepared_cases.json` 切出事实抽取 case
2. 用指定 `prompt + model` 跑事实抽取
3. 把逐条结果落成 `JSONL`
4. 用 `streamlit` 并排对比不同实验输出

## 一、准备 fact cases

```bash
poetry run python "run_fact_prompt_lab.py" prepare-cases \
  --prepared-file "outputs/bench/prepared_cases.json" \
  --output-dir "outputs/prompt_lab" \
  --prepared-name "fact_cases.json" \
  --ingest-mode "pair_slice" \
  --max-size 100
```

### 参数说明

- `--prepared-file`: 上游 `run_chat_jsonl_benchmark.py prepare` 生成的 `prepared_cases.json`
- `--output-dir`: fact cases 输出目录
- `--prepared-name`: fact cases 文件名，默认 `fact_cases.json`
- `--ingest-mode`: 当前支持 `pair_slice` 和 `window_10`
- `--max-size`: 限制本次 prepare 生成的 fact case 数量
- `--max-cases`: 兼容旧参数，语义与 `--max-size` 相同

### 产物

- `outputs/prompt_lab/fact_cases.json`

文件结构示例：

```json
{
  "source_prepared_file": "outputs/bench/prepared_cases.json",
  "generated_at": "2026-03-16T09:45:00+00:00",
  "ingest_mode": "pair_slice",
  "fact_cases": [
    {
      "case_id": "conv_xxx__chunk_001",
      "conversation_id": "conv_xxx",
      "source_row_index": 1,
      "ingest_mode": "pair_slice",
      "chunk_index": 1,
      "messages": [
        {"role": "user", "content": "..."},
        {"role": "assistant", "content": "..."}
      ],
      "input_text": "user: ...\nassistant: ...\n"
    }
  ]
}
```

## 二、运行事实抽取实验

```bash
poetry run python "run_fact_prompt_lab.py" run \
  --fact-cases-file "outputs/prompt_lab/fact_cases.json" \
  --prompt-file "prompts/fact_lab/mem0_user_official.txt" \
  --output-dir "outputs/prompt_lab" \
  --model-name "gpt-4o-mini"
```

如果要一次交叉跑多个 prompt 文件和多个模型，可以重复传参：

```bash
poetry run python "run_fact_prompt_lab.py" run \
  --fact-cases-file "outputs/prompt_lab/fact_cases.json" \
  --prompt-file "prompts/fact_lab/mem0_user_official.txt" \
  --prompt-file "prompts/fact_lab/mem0_user_v2.txt" \
  --model-name "gpt-4o-mini" \
  --model-name "gpt-5-mini" \
  --output-dir "outputs/prompt_lab" \
  --max-size 100 \
  --max-workers 8
```

### 参数说明

- `--fact-cases-file`: 上一步生成的 fact cases 文件
- `--prompt-file`: 要实验的 prompt 文本文件，可重复传入多个值
- `--prompt-name`: 可选；仅单个 `--prompt-file` 场景使用，不传时默认用 prompt 文件名
- `--model-name`: 事实抽取模型名，可重复传入多个值，CLI 会自动做 prompt x model 交叉运行
- `--output-dir`: 实验结果输出目录，默认 `outputs/prompt_lab`
- `--max-size`: 限制本次 run 实际处理的 fact case 数量
- `--max-cases`: 兼容旧参数，语义与 `--max-size` 相同
- `--max-workers`: 单个 prompt x model 组合内部的 case 并发数，默认 `10`
- `--task-workers`: prompt x model 组合任务并发数
- `--debug`: 本地 smoke 模式，不请求外部模型网关

### 默认基线 prompt

仓库内已经提供一份官方对齐基线：

- `prompts/fact_lab/mem0_user_official.txt`

这份 prompt 对齐当前环境中的 `mem0` 官方用户事实抽取 prompt。

### 产物

运行后会生成两类文件：

- `outputs/prompt_lab/results/*.jsonl`: 逐条 case 的原始实验结果
- `outputs/prompt_lab/runs/*.json`: 本次实验的 summary

### 稳定文件名与续跑

`run` 现在会基于下面这组信息生成稳定的唯一运行单元：

- `fact_cases` 文件内容 md5
- prompt 文件名
- prompt 文件内容 md5
- `model_name`

这意味着：

- 同一份输入、同一个 prompt、同一个模型会稳定落到同一个 `results/*.jsonl`
- 第二次执行相同命令时，会自动跳过已经完成的 `case_id`
- `JSONL` 会按完成顺序逐条追加，不会整批结束后一次性写入
- 如果中途中断，重新执行同一个命令即可续跑

`JSONL` 单条结果示例：

```json
{
  "case_id": "conv_xxx__chunk_001",
  "conversation_id": "conv_xxx",
  "prompt_name": "mem0_user_official",
  "prompt_file": "prompts/fact_lab/mem0_user_official.txt",
  "model_name": "gpt-4o-mini",
  "ingest_mode": "pair_slice",
  "messages": [
    {"role": "user", "content": "..."},
    {"role": "assistant", "content": "..."}
  ],
  "input_text": "user: ...\nassistant: ...\n",
  "raw_response": "{\"facts\": [\"...\"]}",
  "facts": ["..."],
  "latency_ms": 1820.5,
  "usage": {
    "prompt_tokens": 421,
    "completion_tokens": 96,
    "total_tokens": 517
  },
  "error": null
}
```

## 三、本地 smoke 模式

如果当前环境里还没有配置这些变量：

- `LLM_API_KEY`
- `OPENAI_API_KEY`
- `LLM_BASE_URL`
- `OPENAI_BASE_URL`

可以先跑一遍本地 smoke 模式，验证 CLI 和结果落盘：

```bash
poetry run python "run_fact_prompt_lab.py" run \
  --fact-cases-file "outputs/prompt_lab/fact_cases.json" \
  --prompt-file "prompts/fact_lab/mem0_user_official.txt" \
  --output-dir "outputs/prompt_lab" \
  --model-name "gpt-4o-mini" \
  --debug
```

### `--debug` 的边界

- 不请求外部模型网关
- 只验证：fact cases 读取、prompt 装配、结果 JSONL / summary 落盘、viewer 读取
- 不代表真实模型效果

## 四、打开 streamlit viewer

```bash
poetry run streamlit run "streamlit_fact_prompt_lab.py"
```

默认读取目录：

- `outputs/prompt_lab/runs`

页面支持：

- 同时选择多个实验结果
- 按 `case_id` 模糊筛选
- 并排查看同一个 case 在不同 `prompt / model` 下的 `facts`
- 展示：原始 `input_text`、`messages`、`facts`、`raw_response`、`usage`、`latency_ms`

## 五、推荐调参顺序

建议按这个节奏来：

1. 先用 `pair_slice + max-size 30~100` 做小样本实验
2. 先只改事实抽取 prompt，不碰正式入库链路
3. 先看 `facts` 的召回和噪声，再决定是否扩大样本
4. 稳定后再接回 `mem0 custom_fact_extraction_prompt`
