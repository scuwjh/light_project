# Memory Simulator

`Memory Simulator v2` 用来离线回放独立 `light_memory` / `mem0-api` 的多轮记忆形成过程：`window_10` 分轮、每轮调用正式写接口、再从 `mem0_llm_log.jsonl` 解析 fact 提取和 update 决策细节，并做本地 memory 演化回放。

## 运行 CLI

多 fact prompt / 多 update prompt 会自动做交叉运行：
```bash
poetry run python "run_memory_simulator_v2.py" run \
  --input-file "data/chaiting_model175_long_context.raw.merge.ctx_gt200.h1k.jsonl" \
  --fact-prompt-file "prompts/fact_lab/v2.2.txt" \
  --update-prompt-file "prompts/update_lab/mem0_official_update.txt" \
  --memory-api-base-url "http://127.0.0.1:8091" \
  --memory-api-label "light_memory" \
  --llm-log-file "/data/shi/online/release/light_memory/logs/mem0_llm_log.jsonl" \
  --output-dir "outputs/memory_simulator" \
  --max-size 10 \
  --max-rounds 5 \
  --task-workers 2 \
  --max-workers 4
```

如果不传 `--update-prompt-file`，默认直接走：

- `prompts/update_lab/mem0_official_update.txt`

注意：当前 `memory simulator` 已经把 mem0 的 `get_update_memory_messages(...)` 运行时拼装逻辑搬到了仓库内实现，位置在：

- `src/memory_simulator/update_prompt.py`

所以你后续只需要替换 `--update-prompt-file` 指向的 base prompt 文件内容，就能沿用同一套官方 runtime wrapper，不需要再改 site-packages。
## 参数说明

- `--input-file`: 原始对话 `jsonl` 文件
- `--fact-prompt-file`: fact 提取 prompt 文件，可重复传入
- `--fact-prompt-name`: 单个 fact prompt 场景下可覆盖展示名
- `--update-prompt-file`: update prompt 文件，可重复传入；不传默认用 mem0 官方 update prompt
- `--update-prompt-name`: 单个 update prompt 场景下可覆盖展示名
- `--memory-api-base-url`: `light_memory` 服务地址
- `--memory-api-label`: 结果页展示标签
- `--llm-log-file`: `mem0` 的请求响应日志文件
- `--output-dir`: 输出目录，默认 `outputs/memory_simulator`
- `--max-size`: 限制 conversation 数
- `--max-rounds`: 每个 conversation 最多模拟多少轮，默认 `5`
- `--task-workers`: fact prompt x update prompt x model 组合并发数
- `--max-workers`: 单个组合内部 conversation 并发数
- `--use-filp-prefix`: 是否使用原始数据中的 `user_name / bot_name` 作为消息前缀，默认开启

## 当前输入逻辑

- 入口现在直接读取原始对话 `jsonl`
- 不再依赖上游 `prepared_cases.json`
- 每行原始对话会先做同角色连续消息合并
- 合并后的 turn 再按 `window_10` 切 round
- `build_msc_prompt(...)` 默认使用原始 `user_name / bot_name` 做前缀；关闭 `--use-filp-prefix` 时才回退到 `user / assistant`
- `v2` 每一轮只调用一次正式 `POST /memory/write`
- fact 提取结果、update prompt、update response 都从 `--llm-log-file` 里按 trace marker 反解析
- `memory_before / memory_after` 是 simulator 本地回放态，用于对比每轮记忆演化

## 输出结构

- `outputs/memory_simulator/runs/*.json`: run summary
- `outputs/memory_simulator/results/*.jsonl`: 每个 case 每一轮的模拟结果

单条 `JSONL` 里会保留：

- `input_text`
- `facts`
- `retrieved_old_memories`
- `update_prompt_text`
- `update_raw_response`
- `actions`
- `memory_before`
- `memory_after`
- `write_api_response`

## 打开 Demo

```bash
poetry run streamlit run "streamlit_memory_simulator.py"
```

默认读取：

- `outputs/memory_simulator/runs`

页面支持：

- 先筛 `fact prompt`
- 再筛 `update prompt`
- 再筛 `model`
- 再选 `case`
- 再选 `round`
- 并排对比不同实验在同一轮的 facts、旧记忆、actions、memory before/after
