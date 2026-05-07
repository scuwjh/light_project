# 工具调用 (Function Call)

## 概述

本文档描述了基于 **V1 接口** 的工具调用（Function Call）能力。该接口支持标准的 OpenAI 格式工具调用，允许模型调用用户定义的函数来完成复杂任务。

**平台域名**：`https://api-chat.charaboard.com`

---

## 接口定义

**接口地址**：`POST /v1/chat/completions`  
**认证方式**：Bearer Token  
**Content-Type**：`application/json`

### 请求头 (Headers)

与文本生成接口相同，参考 [文本生成文档](./api-guide.md#请求头-headers)。

### 请求体 (Body)

工具调用需要在请求中包含以下字段：

| 参数 | 类型 | 必需 | 描述 |
| --- | --- | --- | --- |
| `gpt_type` | int | 是 | 模型类型标识符 (如 `8602` 代表 MiniMax M2.1) |
| `messages` | array | 是 | 对话历史列表 (见下方说明) |
| `tools` | array | 否 | **工具定义列表**。描述模型可调用的函数签名 |
| `tool_choice` | string/object | 否 | 工具选择策略。`auto` (自动), `none` (禁用), 或指定函数对象 |

其他参数（如 `temperature`, `max_tokens` 等）与文本生成接口相同, 暂不支持流式返回 。

---

## Messages 结构说明

在工具调用场景中，`messages` 数组可能包含以下类型的消息：

### 1. 用户消息 (User Message)

```json
{
  "role": "user",
  "content": "北京今天天气怎么样？"
}
```

### 2. Assistant 消息 (Assistant Message)

当模型决定调用工具时，assistant 消息会包含 `tool_calls` 字段：

```json
{
  "role": "assistant",
  "content": "我帮您查一下。",
  "tool_calls": [
    {
      "id": "call_123456",
      "type": "function",
      "function": {
        "name": "get_weather",
        "arguments": "{\"city\": \"北京\"}"
      }
    }
  ]
}
```

**重要提示**：
- 如果上一轮响应包含 `tool_calls`，必须在回传 assistant 消息时完整保留
- 如果上一轮响应包含 `reasoning_content`，也必须保留该字段（用于多轮对话中保持思考连续性）

### 3. Tool 消息 (Tool Message)

工具执行结果需要封装为 `role: tool` 的消息：

```json
{
  "role": "tool",
  "tool_call_id": "call_123456",
  "content": "{\"temperature\": \"25℃\", \"condition\": \"Sunny\", \"humidity\": \"45%\"}"
}
```

**注意**：
- `tool_call_id` 必须对应 assistant 消息中 `tool_calls[].id`
- `content` 可以是 JSON 字符串或纯文本

---

## 工具调用流程

工具调用流程分为两步：**模型决策** -> **客户端执行并回填**。

### 第一步：发起调用 (Round 1)

在请求中定义 `tools`。模型会判断是否需要调用工具。

**请求示例**：

```json
{
  "gpt_type": 8602,
  "messages": [
    {"role": "user", "content": "北京今天天气怎么样？"}
  ],
  "tools": [
    {
      "type": "function",
      "function": {
        "name": "get_weather",
        "description": "获取指定城市的天气信息",
        "parameters": {
          "type": "object",
          "properties": {
            "city": {
              "type": "string",
              "description": "城市名称，例如：北京、上海、纽约"
            },
            "unit": {
              "type": "string",
              "enum": ["celsius", "fahrenheit"],
              "description": "温度单位，celsius 表示摄氏度，fahrenheit 表示华氏度",
              "default": "celsius"
            }
          },
          "required": ["city"]
        }
      }
    }
  ],
  "tool_choice": "auto"
}
```

**响应示例 (模型返回调用指令)**：

注意 `finish_reason` 为 `tool_calls`。

```json
{
  "id": "chatcmpl-123",
  "object": "chat.completion",
  "created": 1703123456,
  "model": "LLM-8602",
  "gpt_type": 8602,
  "choices": [
    {
      "index": 0,
      "message": {
        "role": "assistant",
        "content": "",
        "tool_calls": [
          {
            "id": "call_123456",
            "type": "function",
            "function": {
              "name": "get_weather",
              "arguments": "{\"city\": \"北京\"}"
            }
          }
        ]
      },
      "finish_reason": "tool_calls"
    }
  ],
  "usage": {
    "prompt_tokens": 19,
    "completion_tokens": 10,
    "total_tokens": 29
  }
}
```

### 第二步：回填结果 (Round 2)

客户端在本地执行 `get_weather` 函数后，需将结果封装为 `role: tool` 的消息发回给服务器。**必须包含上一轮的 assistant 消息**。

**重要提示**：
- 如果上一轮响应包含 `tool_calls`，必须完整保留在 assistant 消息中
- **如果上一轮响应包含 `reasoning_content`，也必须保留该字段**（系统会自动将其转换为 MiniMax 的 `reasoning_details` 格式，以保持思考过程的连续性）

**请求示例**：

```json
{
  "gpt_type": 8602,
  "messages": [
    {"role": "user", "content": "北京今天天气怎么样？"},
    // 1. 必须带上模型刚才返回的调用指令（完整保留 tool_calls 和 reasoning_content）
    {
      "role": "assistant",
      "content": "我帮您查一下。",
      "reasoning_content": "用户询问天气...我需要先调用工具...（这是模型的思考过程）",
      "tool_calls": [
        {
          "id": "call_123456",
          "type": "function",
          "function": {
            "name": "get_weather",
            "arguments": "{\"city\": \"北京\"}"
          }
        }
      ]
    },
    // 2. 新增一条 tool 消息，tool_call_id 必须与上面的 id 对应
    {
      "role": "tool",
      "tool_call_id": "call_123456",
      "content": "{\"temperature\": \"25℃\", \"condition\": \"Sunny\", \"humidity\": \"45%\"}"
    }
  ],
  "tools": [
    {
      "type": "function",
      "function": {
        "name": "get_weather",
        "description": "获取指定城市的天气信息",
        "parameters": {
          "type": "object",
          "properties": {
            "city": {"type": "string", "description": "城市名称"},
            "unit": {"type": "string", "enum": ["celsius", "fahrenheit"], "default": "celsius"}
          },
          "required": ["city"]
        }
      }
    }
  ],
  "tool_choice": "auto"
}
```

**最终响应**：

模型将根据工具结果生成最终回答。

```json
{
  "id": "chatcmpl-456",
  "object": "chat.completion",
  "created": 1703123457,
  "model": "LLM-8602",
  "gpt_type": 8602,
  "choices": [
    {
      "index": 0,
      "message": {
        "role": "assistant",
        "content": "北京今天天气晴朗，气温 25℃，湿度 45%。"
      },
      "finish_reason": "stop"
    }
  ],
  "usage": {
    "prompt_tokens": 50,
    "completion_tokens": 20,
    "total_tokens": 70
  }
}
```

---

## Tool Choice 参数说明

`tool_choice` 支持三种模式：

### 1. `"auto"` (默认)

模型自动决定是否调用工具。

```json
{
  "tool_choice": "auto"
}
```

### 2. `"none"`

禁止调用任何工具，模型直接回复。

```json
{
  "tool_choice": "none"
}
```

### 3. 指定函数对象

强制调用特定函数。

```json
{
  "tool_choice": {
    "type": "function",
    "function": {
      "name": "get_weather"
    }
  }
}
```

---

## 工具定义格式

### Tool 对象结构

```json
{
  "type": "function",
  "function": {
    "name": "function_name",
    "description": "函数描述",
    "parameters": {
      "type": "object",
      "properties": {
        "param1": {
          "type": "string",
          "description": "参数1描述"
        },
        "param2": {
          "type": "integer",
          "description": "参数2描述"
        }
      },
      "required": ["param1"]
    }
  }
}
```

### Parameters Schema

`parameters` 字段遵循 [JSON Schema](https://json-schema.org/) 规范：

- `type`: 参数类型（`string`, `integer`, `number`, `boolean`, `object`, `array`）
- `properties`: 参数属性定义
- `required`: 必需参数列表
- `enum`: 枚举值（可选）
- `default`: 默认值（可选）

---

## 响应字段说明

### choices 字段

| 字段 | 类型 | 描述 |
| --- | --- | --- |
| `index` | integer | 聊天完成选择的索引 |
| `message` | object | 生成的消息内容 |
| `message.role` | string | 消息角色：`assistant` |
| `message.content` | string | 模型生成的文本内容（可能为空） |
| `message.tool_calls` | array | 模型生成的工具调用指令 |
| `message.tool_calls[].id` | string | 工具调用 ID，用于后续回传结果 |
| `message.tool_calls[].type` | string | 固定为 `"function"` |
| `message.tool_calls[].function.name` | string | 函数名 |
| `message.tool_calls[].function.arguments` | string | 函数参数（JSON 字符串） |
| `message.reasoning_content` | string | 模型的思考过程（如果启用 reasoning） |
| `finish_reason` | string | 结束原因：`stop` (正常), `tool_calls` (需调工具), `length` (超长) |

---

## 调用示例

### Curl 工具调用示例

```bash
curl -X POST "https://api-chat.charaboard.com/v1/chat/completions" \
  -H "Authorization: Bearer your-api-key" \
  -H "Content-Type: application/json" \
  -H "x-app-id: 4" \
  -H "x-platform-id: 5" \
  -d '{
    "gpt_type": 8602,
    "messages": [
      {
        "role": "user",
        "content": "北京今天天气怎么样？"
      }
    ],
    "tools": [
      {
        "type": "function",
        "function": {
          "name": "get_weather",
          "description": "获取指定城市的天气信息",
          "parameters": {
            "type": "object",
            "properties": {
              "city": {
                "type": "string",
                "description": "城市名称"
              }
            },
            "required": ["city"]
          }
        }
      }
    ],
    "tool_choice": "auto"
  }'
```

### Python SDK 示例

```python
from openai import OpenAI

client = OpenAI(
    api_key="your_api_key",
    base_url="https://api-chat.charaboard.com/v1"
)

# 第一轮：发起工具调用
response = client.chat.completions.create(
    model="xxx",  # model字段任意，可为空
    messages=[
        {"role": "user", "content": "北京今天天气怎么样？"}
    ],
    tools=[
        {
            "type": "function",
            "function": {
                "name": "get_weather",
                "description": "获取指定城市的天气信息",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "city": {
                            "type": "string",
                            "description": "城市名称"
                        }
                    },
                    "required": ["city"]
                }
            }
        }
    ],
    tool_choice="auto",
    extra_headers={
        "x-app-id": "4",
        "x-platform-id": "5",
    },
    extra_body={
        "gpt_type": 8602,
    }
)

# 检查是否需要调用工具
message = response.choices[0].message
if message.tool_calls:
    # 执行工具
    tool_call = message.tool_calls[0]
    function_name = tool_call.function.name
    arguments = json.loads(tool_call.function.arguments)
    
    # 调用本地函数
    if function_name == "get_weather":
        result = get_weather(arguments["city"])
    
    # 第二轮：回填结果
    response2 = client.chat.completions.create(
        model="xxx",
        messages=[
            {"role": "user", "content": "北京今天天气怎么样？"},
            message,  # 保留上一轮的 assistant 消息
            {
                "role": "tool",
                "tool_call_id": tool_call.id,
                "content": json.dumps(result)
            }
        ],
        tools=[...],  # 保留工具定义
        tool_choice="auto",
        extra_headers={
            "x-app-id": "4",
            "x-platform-id": "5",
        },
        extra_body={
            "gpt_type": 8602,
        }
    )
    
    print(response2.choices[0].message.content)
```

---

## 多轮工具调用

在某些场景下，可能需要多轮工具调用才能完成任务。每轮调用都需要：

1. 保留完整的对话历史（包括所有 assistant 和 tool 消息）
2. 保留工具定义（`tools` 字段）
3. 如果启用 reasoning，保留 `reasoning_content` 字段

**示例**：

```json
{
  "gpt_type": 8602,
  "messages": [
    {"role": "user", "content": "查询北京天气，然后告诉我是否需要带伞"},
    // 第一轮：查询天气
    {
      "role": "assistant",
      "content": "",
      "tool_calls": [{"id": "call_1", "type": "function", "function": {"name": "get_weather", "arguments": "{\"city\": \"北京\"}"}}]
    },
    {"role": "tool", "tool_call_id": "call_1", "content": "{\"temperature\": \"25℃\", \"condition\": \"Sunny\"}"},
    // 第二轮：可能需要调用其他工具
    {
      "role": "assistant",
      "content": "",
      "tool_calls": [{"id": "call_2", "type": "function", "function": {"name": "check_umbrella", "arguments": "{\"condition\": \"Sunny\"}"}}]
    },
    {"role": "tool", "tool_call_id": "call_2", "content": "{\"need_umbrella\": false}"}
  ],
  "tools": [...]
}
```

---

## 支持的模型

| gpt_type | 对应模型 | 支持工具调用 |
| -------- | -------- | ------------ |
| 8602 | MiniMax M2.1 | ✅ |

---

## 常见问题

### 1. 工具调用失败怎么办？

- 检查 `finish_reason` 是否为 `tool_calls`
- 检查 `tool_calls` 数组是否为空
- 检查工具定义是否正确（JSON Schema 格式）

### 2. 如何强制模型调用特定工具？

使用 `tool_choice` 参数指定函数对象：

```json
{
  "tool_choice": {
    "type": "function",
    "function": {
      "name": "get_weather"
    }
  }
}
```

### 3. 如何禁用工具调用？

设置 `tool_choice` 为 `"none"`：

```json
{
  "tool_choice": "none"
}
```

### 4. 多轮对话中需要保留哪些字段？

- **必须保留**：`tool_calls`（assistant 消息中）
- **建议保留**：`reasoning_content`（如果启用 reasoning）
- **必须包含**：`tool_call_id`（tool 消息中）

