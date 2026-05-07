# mock_full_chat

记忆系统全链路测试工具。包含数据入库、批量检索评估、有/无记忆对比回复生成，以及可视化评审页面。

---

## 完整流水线

```
ingest.py          →  pipeline.py retrieve  →  pipeline.py eval batch
                                                       ↓
server.py（页面评审）  ←  pipeline.py follow export  ←  pipeline.py follow run
```

---

## 命令速查

### 1. 数据入库 — `ingest.py`

将对话数据写入 memory API，支持 hibae 和 chaiting 两种格式。

```bash
python ingest.py \
  --session-file <JSONL 文件路径> \
  --memory-api-base http://host:8047 \
  --group-id <分组名> \
  [--format auto|hibae|chaiting]   # 默认 auto 自动检测
  [--max-session-size N]           # 最多处理前 N 个 session（冒烟用）
  [--max-chunk-size N]             # 每个 session 最多写 N 个 chunk（N × window-size 条消息）
  [--window-size 20]               # 每次 memory/write 调用包含的消息数，默认 20
  [--max-workers 4]                # 并发 session 数
  [--force]                        # 强制重跑已完成的 session
```

**重建消息缓存**（避免 server 读大型原始文件，ingest 完或新机器部署后跑一次）：

```bash
python ingest.py \
  --session-file <JSONL 文件路径> \
  --group-id <分组名> \
  --rebuild-msg-index \
  [--max-session-size N]
```

---

### 2. 批量检索 — `pipeline.py retrieve`

对所有已入库 session 的每条 user 消息跑检索，结果写入 `batch_retrieve_results.jsonl`。

```bash
python pipeline.py retrieve \
  [--modes single window_generic]  # 检索模式，可多选，默认 single
  [--workers 4]
  [--max-size N]                   # 最多处理前 N 个 session
  [--no-resume]                    # 强制重跑（默认跳过已完成）
```

---

### 3. 检索质量评估 — `pipeline.py eval`

让 LLM 判断每条检索结果是否与当前对话上下文相关，结果写入 `batch_eval_{model}_{version}.jsonl`。

```bash
# 批量评估
python pipeline.py eval batch \
  [--model gemini-xxx]   # 覆盖模型名（默认读 config1.py）
  [--workers 4]
  [--max-size N]         # 最多处理前 N 组（每组 10 条）
  [--no-resume]

# 直接用 gemini-3.pro-preview 来做预筛选
python mock_full_chat/prompts_debug.py batch --model gemini-3.1-pro-preview --workers 10 --max-size 300

# 预览单次 prompt（写到 /tmp/prompt_debug.txt，不调 LLM）
python pipeline.py eval preview [-n 10]
```

---

### 4. 有/无记忆对比生成 — `pipeline.py follow`

从 eval 结果中筛出"记忆相关"的对话点，分别生成有记忆和无记忆的回复，结果写入 `memory_follow_run_{render}_{model}_{version}.jsonl`。

```bash
# 生成对比回复
python pipeline.py follow run \
  --input batch_eval_xxx.jsonl \
  --render v0                      # render 函数名，见下方列表
  --n 3                            # 每种模式生成几条回复，默认 3
  [--workers 4]
  [--max-size N]
  [--no-resume]

python mock_full_chat/memory_follow.py run --input batch_eval_gemini-3.1-pro-preview_v1.jsonl --render v0 --n 2 --workers 20

# 导出 txt 报告（可直接给 AI 分析）
python pipeline.py follow export \
  --input memory_follow_run_xxx.jsonl \
  [--with-history]                 # 在报告中包含对话历史
  [--output result.txt]
  [--max-size N]
```

**可用 render 函数：**

| 名称 | 说明 |
|------|------|
| `render_baseline` | 无记忆（对照组） |
| `render_summary_only` | 只注入 summary |
| `render_bullets` | summary + 原始 bullets |
| `render_heuristic_rewrite` | 含否定语义的条目升级为 RULE 标签 |
| `render_user_designed` / `v0` | 明确指出记忆优先级高于 base system |
| `render_contrastive` | PREFER/AVOID 对比格式 |
| `render_self_consistency` | 末尾加自检指令 |
| `render_near_position` | system + 末尾 reminder 双注入 |

---

### 5. 启动评审页面 — `server.py`

```bash
python server.py [PORT]   # 默认 8080
```

打开 `http://localhost:8080`，包含三个 tab：

| Tab | 功能 |
|-----|------|
| **检索测试** | 点击消息实时调 memory API，查看各检索模式结果 |
| **对话测试** | 对比有/无记忆的 LLM 回复（实时生成） |
| **Follow 结果** | 加载 `memory_follow_run_*.jsonl`，浏览预生成的对比结果，支持导出 |

---

## 数据文件说明

| 文件 | 产出步骤 | 说明 |
|------|---------|------|
| `ingest_state.json` | ingest | 已入库 session 的状态跟踪 |
| `*.msg_cache.jsonl` | ingest --rebuild-msg-index | 消息列表缓存，server 读消息用 |
| `batch_retrieve_results.jsonl` | retrieve | 所有检索结果 |
| `batch_eval_{model}_{v}.jsonl` | eval batch | LLM 对检索相关性的判断 |
| `memory_follow_run_{render}_{model}_{v}.jsonl` | follow run | 有/无记忆对比回复 |

以上数据文件均在 `.gitignore` 中，不提交。

---

## 配置

`config1.py` — LLM 配置（模型名、API base、API key 环境变量名）。
