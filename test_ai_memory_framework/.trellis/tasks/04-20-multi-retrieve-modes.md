# Task: 多检索模式 + 前端双模式重构

## 目标

在 `mock_full_chat/` 检索测试网页中新增 5 种检索模式，并将前端重构为"检索测试"和"对话测试"两种模式。

## 范围

- `mock_full_chat/server.py`：扩展 `/api/retrieve` 接口，增加 `query_mode` / `retrieve_window` 参数
- `mock_full_chat/static/index.html`：前端重构为双 Tab 模式，检索测试支持多模式并发展示

## 设计

### 5 种检索模式

| query_mode | 说明 | query 构造 |
|------------|------|-----------|
| `single` | 单句检索（现有） | `msg.content` |
| `prefixed` | Prefix + 消息 | `"User: {msg.content}"` |
| `window_generic` | Window 拼接 (generic) | 最近 retrieve_window 条消息，`"User: xxx\nAssistant: xxx"` |
| `window_named` | Window 拼接 (named) | 同上但 `User`/`Assistant` 替换为固定值 `"User"`/`"Assistant"`（当前数据无具体名字，先用固定值） |
| `llm_generated` | LLM 生成 query | 用 config1.py 里的 LLM + 占位 prompt 生成 `{"should_retrieve": bool, "query_content": str}` |

> 注：模式 3/4 当前数据中 bot_name/user_name 无具体值，统一用 `"User"` / `"Assistant"` 作固定前缀。

### 后端 `POST /api/retrieve` 扩展

新增请求字段（`RetrieveRequest`）：
- `query_mode: str = "single"`
- `retrieve_window: int = 10`（模式 3/4/5 取 cursor 前 retrieve_window 条消息）
- `llm_prompt: str | None = None`（模式 5 可选占位 prompt，None 时用后端默认值）

新增响应字段：
- `query_mode: str`（回显）
- `constructed_query: str`（实际传给检索接口的 query，方便调试）
- `llm_result: dict | None`（模式 5 专用：`{"should_retrieve": bool, "query_content": str}`）
- `llm_raw_response: str | None`（模式 5 专用：LLM 原始输出，方便调试）

模式 5 流程：
1. 取 cursor 前 retrieve_window 条消息拼接为上下文
2. 调用 LLM（复用 `_call_llm` + config1.py 配置），prompt 用 `llm_prompt` 或默认
3. 解析 JSON 响应 `{"should_retrieve": bool, "query_content": str}`
4. 若 `should_retrieve=false`：不调检索，memories 返回 `[]`，响应中带 `llm_result`
5. 若 `should_retrieve=true`：用 `query_content` 调检索

模式 5 默认占位 prompt：
```
You are a memory retrieval assistant. Given the recent conversation messages below, decide whether retrieving long-term memories would be helpful for generating the next response.

Output a JSON object with exactly two fields:
- "should_retrieve": true if memory retrieval would help, false otherwise
- "query_content": a concise search query summarizing what to look up (even if should_retrieve is false, provide a best-effort query)

Conversation:
{messages}
```

### 前端重构

**顶栏：**
- 左侧：`Memory Demo` 标题 + Tab 按钮组：`检索测试 | 对话测试`
- 检索测试下：显示 `Retrieve Window` 数字输入框（默认 10）
- 对话测试下：保留 Config 选择、Context Window 20|100、Fetch 按钮

**三列保持不变**（Session 列 + 消息列共用，第三列随 Tab 切换）

**检索测试模式（第三列）：**
- 顶部：5 个 checkbox 多选模式（默认全选），选择状态存 `localStorage`
- 点击用户消息 → 对选中模式并发发送 `/api/retrieve`（`Promise.all`）
- 每种模式结果纵向堆叠为卡片，卡片包含：
  - 标题：模式名 + 状态（loading / done / error）
  - `constructed_query` 文本（实际 query 内容）
  - 模式 5 额外展示 `llm_result`（should_retrieve + query_content）
  - memories 列表（score + content）或"无需检索"提示

**对话测试模式（第三列）：**
- 沿用现有双列 No Memory | With Memory 布局
- 检索固定用模式 `single`

## 实施步骤

- [ ] 1. 扩展 `server.py`：`RetrieveRequest` 增加新字段，`retrieve_only` 函数路由到 5 种模式的 query 构造逻辑
- [ ] 2. 实现 `_build_query()` 函数：根据 mode 构造 query 字符串
- [ ] 3. 实现模式 5 的 LLM 调用 + JSON 解析（复用 `_call_llm`，加载 config1.py）
- [ ] 4. 前端：顶栏增加 Tab 切换逻辑，两套第三列内容切换
- [ ] 5. 前端：检索测试模式 — checkbox 多选、localStorage 缓存、并发请求、纵向卡片渲染
- [ ] 6. 前端：对话测试模式 — 保持现有逻辑，确保 Tab 切换不影响已有功能

## 验收标准

- [ ] 检索测试模式下，选中多种模式点击用户消息，并发发送请求，结果纵向堆叠展示
- [ ] 模式 5 当 `should_retrieve=false` 时显示"无需检索"提示，不调检索接口
- [ ] 模式 5 当 `should_retrieve=true` 时显示 LLM 生成的 query + 检索结果
- [ ] checkbox 选择状态在刷新后保持（localStorage）
- [ ] 对话测试模式行为与改动前完全一致
- [ ] 后端 `constructed_query` 字段正确回显各模式实际使用的 query 内容
