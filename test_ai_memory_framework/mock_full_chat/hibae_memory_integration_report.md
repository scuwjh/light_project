# hibae-bot Memory → System Prompt 集成报告

> 用于指导 mock_full_chat 对接 memory 系统

---

## 一、Memory 追加机制

### 核心代码

文件：`src/cmd/bot/internal/logic/completions_prompt.go`，第 235-257 行

```go
func (s *CompletionsPrompt) GetParsedPromptMessage(c *middlewares.Context, content string) *completions.ChatMessageRawText {
    prompt := s.PromptMsg.Content  // 原始 system prompt（模板已替换）

    promptMsg := &completions.ChatMessageRawText{
        Role:    completions.RoleSystem,
        Content: prompt,
    }

    if content == "" {
        return promptMsg
    }

    memory := dal.GetMemory(c, &conversation.GetMemoryInput{
        UserId:    s.Conversation.UserId,
        PeerId:    s.Conversation.BotId,
        SessionId: s.Conversation.SessionId,
        Content:   content,   // 最后一条用户消息，用于语义检索
    })

    if memory == "" {
        return promptMsg
    }

    // ← 关键：一个换行符拼接
    promptMsg.Content = fmt.Sprintf("%v\n%v", prompt, memory)
    return promptMsg
}
```

### 结论

| 项目 | 内容 |
|------|------|
| Memory 数据类型 | 纯文本字符串（非 JSON/TOML） |
| 追加位置 | system prompt 末尾 |
| 分隔符 | 单个换行符 `\n` |
| 条件 | memory 为空时不追加 |
| 检索触发 | 以最后一条用户消息作为 query 做语义检索 |

---

## 二、最终发送给 LLM 的消息结构

```
messages = [
    {
        "role": "system",
        "content": "<原始 system prompt（模板变量已替换）>\n<memory 纯文本>"
    },
    {
        "role": "user",
        "content": "..."
    },
    {
        "role": "assistant",
        "content": "..."
    },
    ...
]
```

### 示例

```
role: system
content:
---
# Role Definition
You are **Alice**.
...
（原始 prompt 内容）
...
**Reply to Bob:**
（换行）
User mentioned they love photography and Japanese culture. Bob had a rough week at work last Tuesday. Previously discussed favorite travel destinations.
---
```

---

## 三、对接 mock_full_chat 的修改方案

### 当前 config1.py 问题

`system_prompt` 是静态字符串，没有 memory 注入逻辑。

### 修改方案

在 `config1.py` 中增加一个 `build_system_prompt()` 函数，对应 hibae-bot 的 `GetParsedPromptMessage`：

```python
def build_system_prompt(template_vars: dict, memory: str = "") -> str:
    """
    模拟 hibae-bot GetParsedPromptMessage 逻辑：
    1. 对 system_prompt 做模板变量替换
    2. 若 memory 非空，以换行符拼接到末尾
    """
    prompt = system_prompt
    for key, value in template_vars.items():
        prompt = prompt.replace("{{." + key + "}}", str(value))

    if memory:
        prompt = f"{prompt}\n{memory}"

    return prompt
```

### 调用示例

```python
template_vars = {
    "bae_name": "Alice",
    "user_name": "Bob",
    "user_gender": "male",
    "bae_gender": "female",
    "personality": "Outgoing, curious, playful",
    "backstory": "...",
    "relationship": "girlfriend",
}

memory = "Bob mentioned loving photography. Had a rough week last Tuesday."

final_system_prompt = build_system_prompt(template_vars, memory)

messages = [
    {"role": "system", "content": final_system_prompt},
    # ... 历史消息 ...
    {"role": "user", "content": user_input},
]
```

---

## 四、Memory 检索时序

```
用户发送消息
    ↓
取最后一条用户消息内容作为 query
    ↓
调用 memory 服务（语义检索）
    ↓
返回纯文本 memory 字符串
    ↓
拼接到 system prompt 末尾（\n 分隔）
    ↓
构建完整 messages 列表
    ↓
调用 LLM API
```

> **注意**：memory 检索发生在每次调用 LLM 之前，以当次用户消息为 query，确保检索到最相关的记忆片段。

---

## 五、参考文件（hibae-bot 源码）

| 文件 | 说明 |
|------|------|
| `src/cmd/bot/internal/logic/completions_prompt.go:235` | Memory 追加核心逻辑 |
| `src/cmd/bot/internal/logic/completions_prompt.go:259` | 构建完整消息列表 |
| `src/cmd/bot/internal/dal/hibae_conversation.go:83` | Memory gRPC 调用 |
| `src/cmd/bot/internal/logic/router_first_sentence.go:97` | 特殊场景（带标记的格式） |
| `configs/bot/prompts/behavior_prompt.yaml` | Prompt 模板示例 |
