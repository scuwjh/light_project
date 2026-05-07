# Full-Chain Memory Demo Design

> 验证记忆系统检索内容及其嵌入 chatbot prompt 后的实际效果

## Background

当前测试框架关注记忆的提取和存储，缺少对以下问题的端到端验证：
1. 检索出来的记忆内容质量和相关性
2. 检索内容嵌入 system prompt 后对机器人回复的影响

hibae-bot 集成方式（参考 `mock_full_chat/hibae_memory_integration_report.md`）：
- 以用户最新消息为 query 做语义检索
- 检索结果追加到 system prompt 末尾（`\n` 分隔）

## Architecture

```
mock_full_chat/
├── ingest.py            # CLI: 记忆入库 + 进度跟踪
├── ingest_state.json    # 入库进度（自动生成）
├── server.py            # FastAPI: REST API + 静态文件服务
├── static/
│   └── index.html       # 单文件 SPA（HTML + CSS + JS 内联）
├── config1.py           # 机器人配置（已有）
└── hibae_memory_integration_report.md  # 参考文档（已有）
```

Tech stack: FastAPI (已有依赖) + 纯 HTML/Vanilla JS + CSS Grid

---

## Module 1: ingest.py — Memory Ingestion Script

### CLI Interface

```bash
python mock_full_chat/ingest.py \
  --session-file data/hibae_chat_records.jsonl \
  --memory-api-base http://192.168.12.226:8047 \
  --group-id demo_001 \
  --max-session-size 3 \      # 最多处理几个 session（JSONL 行数）
  --max-chunk-size 50 \       # 每个 session 最多写入多少个 chunk
  --window-size 20            # 每个 chunk 的消息数（默认 20）
```

### Key Decisions

- `product` 固定为 `"hibae"`
- `user_id`、`bot_id`、`user_name`、`bot_name` 从 JSONL 数据解析
- 复用 `prepare_rounds._build_rounds()` 的消息分片逻辑（按 window_size 切分）
- 每个 chunk = `window_size` 条连续消息 = 1 次 `/memory/write` 调用

### Write API Payload

```python
POST {memory_api_base}/memory/write
{
    "log_id": f"{group_id}_{user_id}_r{round_index}",
    "user_id": user_id,       # 从 JSONL info.user_id
    "assistant_id": bot_id,   # 从 JSONL 推断
    "group_id": group_id,
    "product": "hibae",
    "user_name": user_name,
    "bot_name": bot_name,     # 从 JSONL info.bot_name
    "bot_prompt": "",
    "msgs": [{"role": "user"|"assistant", "text": "...", "ts_ms": 1234}]
}
```

### Progress Tracking — ingest_state.json

```json
{
  "sessions": {
    "demo_001_675653741973651456": {
      "session_file": "data/hibae_chat_records.jsonl",
      "case_index": 0,
      "user_id": "675653741973651456",
      "assistant_id": "...",
      "group_id": "demo_001",
      "total_messages": 500,
      "ingested_messages": 500,
      "ingested_rounds": 25,
      "status": "completed",
      "last_updated": "2026-04-20T10:30:00"
    }
  }
}
```

重跑时检查此文件，跳过已完成的 session/chunk。

---

## Module 2: server.py — FastAPI Backend

### API Endpoints

| Method | Path | Description |
|--------|------|-------------|
| GET | `/api/sessions` | 返回已入库 session 列表（读 ingest_state.json） |
| GET | `/api/sessions/{key}/messages` | 返回指定 session 的原始对话消息列表 |
| POST | `/api/chat/fetch` | 核心：传入 session_key + msg_cursor，返回有/无记忆两版回复 |

### `/api/chat/fetch` — Core Endpoint

**Request:**
```json
{
  "session_key": "demo_001_675653741973651456",
  "msg_cursor": 120,
  "config_file": "config1.py"
}
```

**Internal Flow:**
1. 读取 config 文件 → `system_prompt`, `model_name`, `model_api_base`, `model_api_key_env_name`
2. 模板替换 `{{.bae_name}}`, `{{.user_name}}` 等（未提供的变量用空字符串替换）
3. 从 JSONL 取 msg_cursor 之前的对话历史
4. **并行两路 LLM 调用：**
   - **无记忆**：纯 system_prompt + 对话历史 → LLM
   - **有记忆**：先调 `/memory/retrieve`（`max_extract_msg_cursor=120`）拿 `formatted_prompt` → 追加到 system_prompt → LLM
5. 返回两版回复 + 检索到的记忆

### Memory Retrieve API Call

```python
POST {memory_api_base}/memory/retrieve
{
    "user_id": "675653741973651456",
    "assistant_id": "...",
    "product": "hibae",
    "group_id": "demo_001",
    "retrieve_range": "session",
    "retrieve_type": "all",
    "query": "第120条用户消息内容",
    "top_k": 10,
    "max_extract_msg_cursor": 120
}
```

**Response fields used:**
- `memories[]` — 检索到的记忆列表（含 content, score, memory_layer, formatted）
- `formatted_prompt` — 拼装好的文本，直接追加到 system prompt 末尾

### `/api/chat/fetch` Response

```json
{
  "query_message": "第120条用户消息内容",
  "msg_cursor": 120,
  "memories": [
    {"content": "...", "score": 0.87, "memory_layer": "fact", "formatted": "..."}
  ],
  "formatted_prompt": "拼装好的记忆文本",
  "response_without_memory": "无记忆版本的回复",
  "response_with_memory": "有记忆版本的回复",
  "system_prompt_with_memory": "完整 system prompt（含记忆）"
}
```

### System Prompt Composition

```python
# 1. 加载 config
config = exec_config(config_file)
prompt = config["system_prompt"]

# 2. 模板替换（未找到的变量替换为空字符串）
import re
prompt = re.sub(r'\{\{\.\w+\}\}', '', prompt)  # fallback

# 3. 追加记忆（hibae-bot 方式）
if formatted_prompt:
    prompt = f"{prompt}\n{formatted_prompt}"
```

---

## Module 3: static/index.html — Frontend UI

### Three-Column Layout (1:1:4)

```
┌────────────┬──────────────┬──────────────────────────────────────────┐
│ Sessions   │ 对话预览      │ 对比区域                                  │
│ (1/6)      │ (1/6)        │ (4/6)                                    │
│            │              │ ┌─────────────────┬─────────────────────┐ │
│ [s1] ◄──   │ msg1 (user)  │ │ 无记忆           │ 有记忆              │ │
│  s2        │ msg2 (bot)   │ │                 │ ┌─── 检索记忆 ────┐ │ │
│  s3        │ msg3 (user)◄ │ │                 │ │ [0.87] mem1     │ │ │
│            │ msg4 (bot)   │ │                 │ │ [0.72] mem2     │ │ │
│            │ msg5 (user)  │ │                 │ └────────────────┘ │ │
│            │   ...        │ │ Bot: ...        │ Bot: ...           │ │
│            │              │ │                 │                     │ │
│            │              │ │          [Fetch]                      │ │
│            │              │ └─────────────────┴─────────────────────┘ │
└────────────┴──────────────┴──────────────────────────────────────────┘
```

### Interaction Flow

1. **左列**：点击 session → 中间列加载对话消息
2. **中间列**：点击某条**用户消息** → 高亮为"当前对话点"，记录 msg_cursor
3. **Fetch 按钮**：调用 `/api/chat/fetch` → 右侧对比区域同时显示两版回复
4. **右列上方**：展示检索到的记忆（content + score）
5. **右列下方**：左右对比 — 无记忆 vs 有记忆的 bot 回复

### Implementation

- CSS Grid: `grid-template-columns: 1fr 1fr 4fr`
- 纯 Vanilla JS，fetch() 调用 API
- 单文件 index.html（HTML + CSS + JS 内联）
- 消息列表用 overflow-y: auto 滚动

---

## Reused Code

| Source | What to reuse |
|--------|--------------|
| `src/memory_simulator/prepare_rounds.py` | `_build_rounds()` — 消息分片逻辑 |
| `src/memory_simulator/runner.py` | `post_memory_write()` — HTTP 调用 |
| `run_memory_simulator.py` | `build_simulation_cases_from_hibae_file()` — JSONL 解析 |

---

## Verification

1. `ingest.py` 完成后，确认 ingest_state.json 记录正确
2. 启动 server.py，访问 `/api/sessions` 确认 session 列表正确
3. 在 UI 中选择 session → 选择第 120 条消息 → Fetch
4. 验证：检索到的记忆与该用户在前 120 条消息中的实际信息一致
5. 验证：有记忆版本的回复比无记忆版本更具个性化/上下文感知
6. 尝试不同 msg_cursor（30、60、120）观察记忆内容变化
