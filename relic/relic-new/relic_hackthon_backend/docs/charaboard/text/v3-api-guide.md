# V3 接口 - OpenAI/Anthropic 兼容

## 概述

V3 接口是一个兼容 **OpenAI** 和 **Anthropic** 官方规范的统一网关接口。通过 V3 接口，您可以使用标准的 OpenAI 或 Anthropic SDK 来调用我们的服务，无需修改任何代码。

### 核心特性

- ✅ **完全兼容 OpenAI 格式**：支持 `/v3/chat/completions` 端点
- ✅ **完全兼容 Anthropic 格式**：支持 `/v1/messages` 端点
- ✅ **MiniMax 原生 Anthropic API**：支持 `/anthropic/v1/messages` 端点（仅 MiniMax）
- ✅ **API Key 参数传递**：通过特殊格式的 API Key 传递业务参数（如 `gpt_type`）
- ✅ **流式响应支持**：支持 OpenAI SSE 和 Anthropic Event Stream 格式
- ✅ **工具调用支持**：支持 Function Calling 和 Tool Use

**平台域名**：`https://api-chat.charaboard.com`

> ⚠️ **重要提示**：V3 接口与 V1 接口的主要区别是**模型选择方式不同**。V3 接口不从请求体读取 `gpt_type`，而是要求通过特殊格式的 API Key 传递 `gpt_type` 参数。请求体中的 `model` 字段会被完全忽略。

---

## API Key 格式（必读）

V3 接口使用特殊的 API Key 格式来传递业务参数：

```
cky_<原始密钥>|gpt_type=<模型ID>|app_id=<应用ID>|platform=<平台ID>|quality=<质量>
```

### 格式说明

| 参数 | 类型 | 必需 | 说明 | 示例 |
|------|------|------|------|------|
| `gpt_type` | int | ✅ 是 | 模型类型ID | `gpt_type=8207` |
| `app_id` | int64 | ❌ 否 | 应用ID | `app_id=1001` |
| `platform` | string | ❌ 否 | 平台标识 | `platform=1` |
| `quality` | string | ❌ 否 | 质量设置 | `quality=speed` |

### 示例

```bash
# 基础格式（仅指定模型）
cky_xxxxxxxxxxxxxxxx|gpt_type=8207

# 完整格式
cky_xxxxxxxxxxxxxxxx|gpt_type=8207|app_id=1|platform=1|quality=speed
```

---

## 接口定义

### OpenAI 格式端点

**接口地址**：`POST /v3/chat/completions`
**认证方式**：Bearer Token
**Content-Type**：`application/json`

### Anthropic 格式端点

**接口地址**：`POST /v1/messages`
**认证方式**：Bearer Token 或 `x-api-key`
**Content-Type**：`application/json`

### MiniMax Anthropic 原生端点

**接口地址**：`POST /anthropic/v1/messages`
**认证方式**：Bearer Token
**Content-Type**：`application/json`
**支持的 Provider**：仅 MiniMax

> ⚠️ **重要说明**：此端点专门用于 MiniMax 的 Anthropic 兼容 API，直接透传请求到 MiniMax，不做任何格式转换。如果 `gpt_type` 未配置 MiniMax provider，将返回错误。

---

## OpenAI 格式

### 请求参数

| 参数 | 类型 | 必需 | 说明 |
|------|------|------|------|
| `model` | string | ❌ | **忽略**，实际模型由 API Key 中的 `gpt_type` 决定 |
| `messages` | array | ✅ | 消息数组，支持 `system`、`user`、`assistant` 角色 |
| `max_tokens` | int | ❌ | 最大生成 token 数 |
| `temperature` | float | ❌ | 采样温度 (0-2) |
| `top_p` | float | ❌ | 核采样参数 |
| `stop` | array | ❌ | 停止序列 |
| `stream` | bool | ❌ | 是否流式返回 |
| `tools` | array | ❌ | 工具定义数组 |
| `tool_choice` | string/object | ❌ | 工具选择策略 |
| `response_format` | object | ❌ | 响应格式 |

### 完整请求示例

> **重要**：V3 接口的模型选择**完全由 API Key 决定**，请求体中的 `model` 字段会被忽略。必须使用带 `gpt_type` 参数的 API Key 才能正常调用。

```bash
curl --location 'https://api-chat.charaboard.com/v3/chat/completions' \
--header 'Content-Type: application/json' \
--header 'Authorization: Bearer cky_xxxxxxxxxxxxxxxx|gpt_type=8207|app_id=1|quality=cost' \
--data '{
  "model": "gpt-4",
  "messages": [
    {"role": "system", "content": "You are a helpful assistant."},
    {"role": "user", "content": "Hello, how are you?"}
  ],
  "max_tokens": 1000,
  "temperature": 0.7,
  "stream": false
}'
```

### 响应示例

```json
{
  "id": "chatcmpl-123",
  "object": "chat.completion",
  "created": 1677652288,
  "model": "gpt-4",
  "choices": [
    {
      "index": 0,
      "message": {
        "role": "assistant",
        "content": "Hello! I'm doing well, thank you for asking."
      },
      "finish_reason": "stop"
    }
  ],
  "usage": {
    "prompt_tokens": 10,
    "completion_tokens": 12,
    "total_tokens": 22
  }
}
```

---

## Anthropic 格式

### 请求参数

| 参数 | 类型 | 必需 | 说明 |
|------|------|------|------|
| `model` | string | ❌ | **忽略**，实际模型由 API Key 中的 `gpt_type` 决定 |
| `messages` | array | ✅ | 消息数组，**不能包含 `system` 角色** |
| `max_tokens` | int | ✅ | 最大生成 token 数（**必填**） |
| `system` | string/object | ❌ | System Prompt（顶层字段） |
| `temperature` | float | ❌ | 采样温度 (0-1) |
| `top_p` | float | ❌ | 核采样参数 |
| `top_k` | int | ❌ | Top-K 采样 |
| `stop_sequences` | array | ❌ | 停止序列 |
| `stream` | bool | ❌ | 是否流式返回 |
| `tools` | array | ❌ | 工具定义数组（使用 `input_schema`） |

### 完整请求示例

> **重要**：V3 接口的模型选择**完全由 API Key 决定**，请求体中的 `model` 字段会被忽略。必须使用带 `gpt_type` 参数的 API Key 才能正常调用。

```bash
curl --location 'https://api-chat.charaboard.com/v1/messages' \
--header 'Content-Type: application/json' \
--header 'Authorization: Bearer cky_xxxxxxxxxxxxxxxx|gpt_type=8207|app_id=1|quality=cost' \
--data '{
  "model": "claude-3-opus",
  "max_tokens": 1000,
  "system": "You are a helpful assistant.",
  "messages": [
    {"role": "user", "content": "Hello, how are you?"}
  ],
  "temperature": 0.7,
  "stream": false
}'
```

### 响应示例

```json
{
  "id": "msg_01XFDUDYJgAACzvnptvVoYEL",
  "type": "message",
  "role": "assistant",
  "content": [
    {
      "type": "text",
      "text": "Hello! I'm doing well, thank you for asking."
    }
  ],
  "model": "claude-3-opus",
  "stop_reason": "end_turn",
  "stop_sequence": null,
  "usage": {
    "input_tokens": 10,
    "output_tokens": 12
  }
}
```

### 重要说明

1. **`max_tokens` 是必填字段**：与 V1 接口不同，Anthropic 格式要求必须指定 `max_tokens`
2. **`messages` 中不能包含 `system` 角色**：必须使用顶层 `system` 字段传递系统提示词
3. **工具定义使用 `input_schema`**：而不是 OpenAI 的 `parameters`

---

## MiniMax Anthropic 原生端点

### 概述

`/anthropic/v1/messages` 是专门为 MiniMax 提供的 Anthropic 原生 API 端点。此端点直接透传请求到 MiniMax 的 Anthropic 兼容 API，不做任何格式转换，提供最佳的性能和完整的功能支持。

### 核心特性

- ✅ **直接透传**：不做任何格式转换，直接转发到 MiniMax
- ✅ **原生工具调用**：完整支持 Anthropic 的 Tool Use 功能
- ✅ **高性能**：无转换开销，响应更快
- ✅ **完整支持**：支持 thinking、reasoning 等 MiniMax 特有功能
- ⚠️ **仅限 MiniMax**：`gpt_type` 必须配置 MiniMax provider

### 请求参数

与标准 Anthropic API 完全一致：

| 参数 | 类型 | 必需 | 说明 |
|------|------|------|------|
| `model` | string | ❌ | 会被 provider 配置中的 `model_name` 覆盖 |
| `messages` | array | ✅ | 消息数组，不能包含 `system` 角色 |
| `max_tokens` | int | ✅ | 最大生成 token 数（必填） |
| `system` | string/object | ❌ | System Prompt |
| `temperature` | float | ❌ | 采样温度 (0-1) |
| `stream` | bool | ❌ | 是否流式返回 |
| `tools` | array | ❌ | 工具定义数组 |

### 非流式请求示例

```bash
curl --location 'https://api-chat.charaboard.com/anthropic/v1/messages' \
--header 'Content-Type: application/json' \
--header 'Authorization: Bearer cky_xxxxxxxxxxxxxxxx|gpt_type=8602|app_id=1' \
--data '{
  "model": "claude-3-5-sonnet-20241022",
  "max_tokens": 1024,
  "messages": [
    {"role": "user", "content": "Hello, how are you?"}
  ]
}'
```

### 流式请求示例

```bash
curl -N --location 'https://api-chat.charaboard.com/anthropic/v1/messages' \
--header 'Content-Type: application/json' \
--header 'Authorization: Bearer cky_xxxxxxxxxxxxxxxx|gpt_type=8602|app_id=1' \
--data '{
  "model": "claude-3-5-sonnet-20241022",
  "max_tokens": 1024,
  "stream": true,
  "messages": [
    {"role": "user", "content": "Count from 1 to 5"}
  ]
}'
```

### 工具调用示例

```bash
curl --location 'https://api-chat.charaboard.com/anthropic/v1/messages' \
--header 'Content-Type: application/json' \
--header 'Authorization: Bearer cky_xxxxxxxxxxxxxxxx|gpt_type=8602|app_id=1' \
--data '{
  "model": "claude",
  "max_tokens": 1024,
  "tools": [
    {
      "name": "get_weather",
      "description": "Get the current weather in a given location",
      "input_schema": {
        "type": "object",
        "properties": {
          "location": {
            "type": "string",
            "description": "The city and state, e.g. San Francisco, CA"
          }
        },
        "required": ["location"]
      }
    }
  ],
  "messages": [
    {"role": "user", "content": "What is the weather like in Tokyo?"}
  ]
}'
```

### SDK 使用示例

#### Python (Anthropic SDK)

```python
from anthropic import Anthropic

client = Anthropic(
    api_key="cky_xxxxxxxxxxxxxxxx|gpt_type=8602|app_id=1",
    base_url="https://api-chat.charaboard.com/anthropic"
)

message = client.messages.create(
    model="claude",
    max_tokens=1024,
    messages=[
        {"role": "user", "content": "Hello, how are you?"}
    ]
)

print(message.content[0].text)
```

---

## 工具调用 (Function Calling)

### OpenAI 格式工具调用

```bash
curl --location 'https://api-chat.charaboard.com/v3/chat/completions' \
--header 'Content-Type: application/json' \
--header 'Authorization: Bearer cky_xxxxxxxxxxxxxxxx|gpt_type=8602|app_id=1' \
--data '{
  "max_tokens": 1000,
  "messages": [{"role": "user", "content": "What is the weather in Beijing?"}],
  "tools": [
    {
      "type": "function",
      "function": {
        "name": "get_weather",
        "description": "Get the current weather",
        "parameters": {
          "type": "object",
          "properties": {
            "location": {"type": "string", "description": "The city name"}
          },
          "required": ["location"]
        }
      }
    }
  ],
  "tool_choice": "auto"
}'
```

### Anthropic 格式工具调用

```bash
curl --location 'https://api-chat.charaboard.com/v1/messages' \
--header 'Content-Type: application/json' \
--header 'Authorization: Bearer cky_xxxxxxxxxxxxxxxx|gpt_type=8602|app_id=1' \
--data '{
  "max_tokens": 1000,
  "messages": [{"role": "user", "content": "What is the weather in Beijing?"}],
  "tools": [
    {
      "name": "get_weather",
      "description": "Get the current weather",
      "input_schema": {
        "type": "object",
        "properties": {
          "location": {"type": "string", "description": "The city name"}
        },
        "required": ["location"]
      }
    }
  ],
  "tool_choice": {"type": "auto"}
}'
```

---

## SDK 使用示例

### OpenAI SDK (Python)

```python
from openai import OpenAI

client = OpenAI(
    api_key="cky_xxxxxxxxxxxxxxxx|gpt_type=8207|app_id=1001",
    base_url="https://api-chat.charaboard.com/v3"
)

response = client.chat.completions.create(
    model="gpt-4",  # 此字段会被忽略，实际使用 gpt_type=8207
    messages=[
        {"role": "system", "content": "You are a helpful assistant."},
        {"role": "user", "content": "Hello, how are you?"}
    ],
    max_tokens=1000,
    temperature=0.7
)

print(response.choices[0].message.content)
```

#### 流式请求

```python
stream = client.chat.completions.create(
    model="gpt-4",
    messages=[{"role": "user", "content": "Tell me a story"}],
    stream=True
)

for chunk in stream:
    if chunk.choices[0].delta.content is not None:
        print(chunk.choices[0].delta.content, end="", flush=True)
```

### Anthropic SDK (Python)

```python
from anthropic import Anthropic

# 注意：Anthropic SDK 会自动在 base_url 后追加 /v1/messages
# 所以 base_url 应该是根路径，不要加 /v3
client = Anthropic(
    api_key="cky_xxxxxxxxxxxxxxxx|gpt_type=8207|app_id=1001",
    base_url="https://api-chat.charaboard.com"  # 不要加 /v3
)

message = client.messages.create(
    model="claude-3-opus",  # 此字段会被忽略
    max_tokens=1000,
    system="You are a helpful assistant.",
    messages=[
        {"role": "user", "content": "Hello, how are you?"}
    ]
)

print(message.content[0].text)
```

#### 流式请求

```python
# 方式一：使用 text_stream（推荐）
with client.messages.stream(
    model="claude-3-opus",
    max_tokens=1000,
    messages=[{"role": "user", "content": "Tell me a story"}]
) as stream:
    for text in stream.text_stream:
        print(text, end="", flush=True)

# 方式二：使用 create + stream=True 遍历原始事件
stream = client.messages.create(
    model="claude-3-opus",
    max_tokens=1000,
    messages=[{"role": "user", "content": "Tell me a story"}],
    stream=True
)

for event in stream:
    if event.type == "content_block_delta" and hasattr(event.delta, 'text'):
        print(event.delta.text, end="", flush=True)
```

### OpenAI SDK (JavaScript/TypeScript)

```typescript
import OpenAI from 'openai';

const client = new OpenAI({
  apiKey: 'cky_xxxxxxxxxxxxxxxx|gpt_type=8207|app_id=1001',
  baseURL: 'https://api-chat.charaboard.com/v3',
});

const completion = await client.chat.completions.create({
  model: 'gpt-4',
  messages: [
    { role: 'system', content: 'You are a helpful assistant.' },
    { role: 'user', content: 'Hello, how are you?' },
  ],
  max_tokens: 1000,
});

console.log(completion.choices[0].message.content);
```

#### 流式请求

```typescript
const stream = await client.chat.completions.create({
  model: 'gpt-4',
  messages: [{ role: 'user', content: 'Tell me a story' }],
  max_tokens: 1000,
  stream: true,
});

for await (const chunk of stream) {
  if (chunk.choices[0]?.delta?.content) {
    process.stdout.write(chunk.choices[0].delta.content);
  }
}
```

### Anthropic SDK (JavaScript/TypeScript)

```typescript
import Anthropic from '@anthropic-ai/sdk';

// 注意：base_url 不要加 /v3
const client = new Anthropic({
  apiKey: 'cky_xxxxxxxxxxxxxxxx|gpt_type=8207|app_id=1001',
  baseURL: 'https://api-chat.charaboard.com',
});

const message = await client.messages.create({
  model: 'claude-3-opus',
  max_tokens: 1000,
  system: 'You are a helpful assistant.',
  messages: [
    { role: 'user', content: 'Hello, how are you?' },
  ],
});

console.log(message.content[0].text);
```

#### 流式请求

```typescript
// 方式一：使用事件监听（推荐）
const stream = client.messages.stream({
  model: 'claude-3-opus',
  max_tokens: 1000,
  messages: [{ role: 'user', content: 'Tell me a story' }],
});

stream.on('text', (text) => {
  process.stdout.write(text);
});

const finalMessage = await stream.finalMessage();

// 方式二：使用 async iterator 遍历原始事件
const stream2 = await client.messages.create({
  model: 'claude-3-opus',
  max_tokens: 1000,
  messages: [{ role: 'user', content: 'Tell me a story' }],
  stream: true,
});

for await (const event of stream2) {
  if (event.type === 'content_block_delta' && event.delta.type === 'text_delta') {
    process.stdout.write(event.delta.text);
  }
}
```

---

## cURL 示例

### OpenAI 格式

```bash
curl --location 'https://api-chat.charaboard.com/v3/chat/completions' \
--header 'Content-Type: application/json' \
--header 'Authorization: Bearer cky_xxxxxxxxxxxxxxxx|gpt_type=8207|app_id=1' \
--data '{
  "model": "gpt-4",
  "messages": [
    {"role": "user", "content": "Hello, how are you?"}
  ],
  "max_tokens": 1000
}'
```

### Anthropic 格式

```bash
curl --location 'https://api-chat.charaboard.com/v1/messages' \
--header 'Content-Type: application/json' \
--header 'Authorization: Bearer cky_xxxxxxxxxxxxxxxx|gpt_type=8207|app_id=1' \
--data '{
  "model": "claude-3-opus",
  "max_tokens": 1000,
  "system": "You are a helpful assistant.",
  "messages": [
    {"role": "user", "content": "Hello, how are you?"}
  ]
}'
```

#### 使用 x-api-key 认证 (Anthropic 格式)

```bash
curl --location 'https://api-chat.charaboard.com/v1/messages' \
--header 'Content-Type: application/json' \
--header 'x-api-key: cky_xxxxxxxxxxxxxxxx|gpt_type=8207|app_id=1' \
--data '{
  "model": "claude-3-opus",
  "max_tokens": 1000,
  "messages": [
    {"role": "user", "content": "Hello, how are you?"}
  ]
}'
```

#### 流式请求 (Anthropic 格式)

```bash
curl -N --location 'https://api-chat.charaboard.com/v1/messages' \
--header 'Content-Type: application/json' \
--header 'Authorization: Bearer cky_xxxxxxxxxxxxxxxx|gpt_type=8207|app_id=1' \
--data '{
  "model": "claude-3-opus",
  "max_tokens": 1000,
  "stream": true,
  "messages": [
    {"role": "user", "content": "Hello, how are you?"}
  ]
}'
```

> **提示**：`-N` 参数禁用 curl 缓冲，可以实时看到流式输出。

#### 流式请求 (OpenAI 格式)

```bash
curl -N --location 'https://api-chat.charaboard.com/v3/chat/completions' \
--header 'Content-Type: application/json' \
--header 'Authorization: Bearer cky_xxxxxxxxxxxxxxxx|gpt_type=8207|app_id=1' \
--data '{
  "model": "gpt-4",
  "max_tokens": 1000,
  "stream": true,
  "messages": [
    {"role": "user", "content": "Hello, how are you?"}
  ]
}'
```

---

## Strands Agents 集成

V3 接口完全兼容 [Strands Agents](https://strandsagents.com/) 框架：

```python
from strands import Agent
from strands.models.anthropic import AnthropicModel

model = AnthropicModel(
    client_args={
        "api_key": "cky_xxxxxxxxxxxxxxxx|gpt_type=8207",
        "base_url": "https://api-chat.charaboard.com"  # Anthropic SDK 会自动追加 /v1/messages
    },
    model_id="claude-3-opus-20240229",  # 此字段会被忽略，实际使用 gpt_type=8207
    params={
        "temperature": 0.7,
        "max_tokens": 1024,
    }
)

agent = Agent(model=model)
response = agent("What is 2+2?")
print(response)

# 使用工具
from strands_tools import calculator

agent_with_tools = Agent(model=model, tools=[calculator])
response = agent_with_tools("What is 25 * 4?")
print(response)
```

---

## 错误处理

### OpenAI 格式错误响应

```json
{
  "error": {
    "message": "gpt_type is required in API Key",
    "type": "invalid_request_error",
    "code": 400
  }
}
```

### Anthropic 格式错误响应

```json
{
  "error": {
    "type": "error",
    "message": "gpt_type is required in API Key"
  }
}
```

### 常见错误

| HTTP 状态码 | 错误类型 | 说明 |
|------------|---------|------|
| 400 | `invalid_request_error` | 请求格式错误或缺少必需参数 |
| 401 | `authentication_error` | API Key 无效或格式错误 |
| 404 | `not_found` | 模型不存在 |

---

## V1 与 V3 接口对比

| 特性 | V1 接口 | V3 接口 |
|------|---------|---------|
| 请求格式 | 内部格式 | OpenAI/Anthropic 标准格式 |
| 模型指定 | `gpt_type` 在请求体中 | `gpt_type` 在 API Key 中 |
| 响应格式 | 内部格式 | OpenAI/Anthropic 标准格式 |
| SDK 兼容 | 需要 `extra_body` | 原生兼容 |
| Header 参数 | `x-app-id` 等必填 | 可通过 API Key 传递 |

---

## 最佳实践

1. **API Key 管理**
   - 将 API Key 存储在环境变量中
   - 为不同环境使用不同的 API Key
   - 定期轮换 API Key

2. **错误处理**
   - 检查 HTTP 状态码
   - 处理网络超时和重试
   - 记录错误信息以便调试

3. **性能优化**
   - 使用流式响应处理长文本
   - 合理设置 `max_tokens`
   - 使用连接池复用 HTTP 连接

4. **安全建议**
   - 使用 HTTPS 传输
   - 不要在客户端代码中暴露 API Key
