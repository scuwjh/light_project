# 多模态文本生成 (V2接口)

## 概述

本文档描述了基于 **V2 接口** 的多模态生成能力。V2 接口在 V1 的基础上进行了扩展，支持**图片 (Image)** 和 **视频 (Video)** 作为输入，适用于视觉问答、视频分析等场景。

**平台域名**：`https://api-chat.charaboard.com`

---

## 接口定义

**接口地址**：`POST /v2/chat/completions`  
**认证方式**：Bearer Token  
**Content-Type**：`application/json`

**注意**：V2 接口完全兼容 V1 的参数（如 `temperature`, `stream`, `max_tokens` 等），主要区别在于 `messages` 的结构。

### 请求头 (Headers)

与 V1 接口相同，参考 [文本生成与工具调用文档](./api-guide.md#请求头-headers)。

### 请求体 (Body)

V2 接口的请求体结构与 V1 基本相同，主要区别在于 `messages[].content` 字段：

- **V1**：`content` 为字符串
- **V2**：`content` 为内容对象数组（支持文本、图片、视频）

---

## 多模态消息结构 (MessageV2)

在 V2 接口中，`content` 不再仅仅是字符串，而是一个**内容对象数组**。

### Content Item 结构

数组中的每个元素包含 `type` 和对应的字段：

| 字段 | 类型 | 描述 |
| --- | --- | --- |
| `type` | string | 内容类型：`text`, `image_url`, `video_url` |
| `text` | string | 文本内容（当 `type=text` 时必填） |
| `image_url` | object | 图片对象（当 `type=image_url` 时必填） |
| `video_url` | object | 视频对象（当 `type=video_url` 时必填） |

### URL 对象结构

`image_url` 和 `video_url` 内部包含：

| 字段 | 描述 |
| --- | --- |
| `url` | 资源地址。支持 HTTP(s) URL 或 Base64 Data URI |

---

## 调用示例

### 文本 + 图片 (Image Understanding)

让模型识别或描述图片内容。

```bash
curl -X POST "https://api-chat.charaboard.com/v2/chat/completions" \
  -H "Authorization: Bearer your-api-key" \
  -H "Content-Type: application/json" \
  -H "x-app-id: 4" \
  -H "x-platform-id: 5" \
  -d '{
    "gpt_type": 8102,
    "messages": [
      {
        "role": "user",
        "content": [
          {
            "type": "text",
            "text": "这张图片里有什么？"
          },
          {
            "type": "image_url",
            "image_url": {
              "url": "https://cdn-selfie.iher.ai/user/200669482277780332/88787698-3d35-44d3-96dc-17c469fd0fa6-self.jpeg"
            }
          }
        ]
      }
    ],
    "max_tokens": 1000
  }'
```

**响应示例**：

```json
{
  "id": "chatcmpl-123",
  "object": "chat.completion",
  "created": 1703123456,
  "model": "LLM-8102",
  "gpt_type": 8102,
  "choices": [
    {
      "index": 0,
      "message": {
        "role": "assistant",
        "content": "这张图片中显示了一个人物..."
      },
      "finish_reason": "stop"
    }
  ],
  "usage": {
    "prompt_tokens": 150,
    "completion_tokens": 50,
    "total_tokens": 200
  }
}
```

### 文本 + 视频 (Video Understanding)

让模型分析视频片段。

```json
{
  "gpt_type": 8102,
  "messages": [
    {
      "role": "user",
      "content": [
        {
          "type": "text",
          "text": "总结一下这个视频发生的事情"
        },
        {
          "type": "video_url",
          "video_url": {
            "url": "https://example.com/video.mp4"
          }
        }
      ]
    }
  ],
  "max_tokens": 2000
}
```

### Base64 格式上传

如果图片/视频在本地，可转换为 Data URI 格式上传：

```json
{
  "gpt_type": 8102,
  "messages": [
    {
      "role": "user",
      "content": [
        {
          "type": "text",
          "text": "分析这张图片"
        },
        {
          "type": "image_url",
          "image_url": {
            "url": "data:image/jpeg;base64,/9j/4AAQSkZJRg..."
          }
        }
      ]
    }
  ]
}
```

### 多图片输入

支持在同一消息中包含多张图片：

```json
{
  "gpt_type": 8102,
  "messages": [
    {
      "role": "user",
      "content": [
        {
          "type": "text",
          "text": "比较这两张图片的差异"
        },
        {
          "type": "image_url",
          "image_url": {
            "url": "https://example.com/image1.jpg"
          }
        },
        {
          "type": "image_url",
          "image_url": {
            "url": "https://example.com/image2.jpg"
          }
        }
      ]
    }
  ]
}
```

---

## 消息字段扩展说明

| 字段 | 类型 | 描述 |
| --- | --- | --- |
| `messages[].role` | string | 角色不变，支持 `system`/`user`/`assistant` |
| `messages[].content` | array | 多模态内容数组，每个元素代表一段文本或一张图片/视频 |
| `messages[].content[].type` | string | 内容类型，当前支持 `text`、`image_url`、`video_url` |
| `messages[].content[].text` | string | 当 `type=text` 时的文本内容 |
| `messages[].content[].image_url` | object | 当 `type=image_url` 时的图片对象 |
| `messages[].content[].image_url.url` | string | 图片资源地址，需提供可访问的 `url` |
| `messages[].content[].video_url` | object | 当 `type=video_url` 时的视频对象 |
| `messages[].content[].video_url.url` | string | 视频资源地址，需提供可访问的 `url` |

---

## 常见问题

### 1. V2 接口可以只发纯文本吗？

可以。V2 接口向下兼容，你可以只发送 `[{"type": "text", "text": "hello"}]`，或者直接发送 V1 格式的字符串 `"content": "hello"`（系统会自动兼容），但建议纯文本任务使用 V1 接口以获得更低延迟。

### 2. 支持哪些文件格式？

- **图片**：通常支持 JPG, PNG, WEBP, GIF
- **视频**：通常支持 MP4, MOV, WEBM

具体支持格式取决于后端的实际模型服务商（如 Novita, Google Vertex 等）。

### 3. 多模态支持流式输出吗？

支持。设置 `"stream": true` 即可，响应格式与 V1 流式接口一致。

### 4. 图片/视频大小限制是多少？

- **图片**：建议单张图片不超过 20MB
- **视频**：建议单个视频不超过 100MB

具体限制取决于后端服务商的配置。

### 5. Base64 编码会影响性能吗？

Base64 编码会增加约 33% 的数据大小，对于大文件可能影响传输速度。建议优先使用 HTTP(s) URL，仅在必要时使用 Base64。

---

## 支持的模型

| gpt_type | 对应模型 | 支持模态 | 说明 |
| -------- | -------- | -------- | ---- |
| 8102 | Gemini 2.5-pro | 文本、图片、视频 | 支持多模态输入 |
| 8201 | Grok-3 | 文本、图片 | 支持图片理解 |

---

## OpenAI SDK 使用示例

```python
from openai import OpenAI

client = OpenAI(
    api_key="our_api_key",
    base_url="https://api-chat.charaboard.com/v2"  # 注意使用 v2 路径
)

response = client.chat.completions.create(
    model="xxx",  # model字段任意，可为空
    messages=[
        {
            "role": "user",
            "content": [
                {
                    "type": "text",
                    "text": "这张图片里有什么？"
                },
                {
                    "type": "image_url",
                    "image_url": {
                        "url": "https://example.com/photo.jpg"
                    }
                }
            ]
        }
    ],
    max_tokens=1000,
    temperature=0.7,
    extra_headers={
        "x-app-id": "4",
        "x-platform-id": "5",
    },
    extra_body={
        "gpt_type": 8102,
    }
)

print(response.choices[0].message.content)
```

