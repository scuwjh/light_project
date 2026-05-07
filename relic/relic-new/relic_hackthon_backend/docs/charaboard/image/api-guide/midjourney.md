# Midjourney API 调用文档

## 基础信息

- **服务域名**: `https://api-image.charaboard.com`
- **API 版本**: v1
- **协议**: HTTPS
- **数据格式**: JSON

## 鉴权说明

所有 Midjourney API 接口都需要进行身份验证和 Header 验证。请在请求头中包含必要的字段。

### 鉴权方式

使用 **Bearer Token** 方式进行鉴权。

### 请求头要求

所有请求必须包含以下请求头：

| 请求头 | 类型 | 必填 | 说明 | 示例值 |
|--------|------|------|------|--------|
| Authorization | string | 是 | Bearer Token，格式：`Bearer <your_api_key>` | `Bearer your_api_key` |
| Content-Type | string | 是 | 必须为 `application/json` | `application/json` |
| x-app-id | string | 是 | 应用ID，用于标识调用来源。可选值：`1`（FlippedApp）、`2`（HibaeApp）、`3`（AccrushApp）、`4`（CharaBoard）、`5`（Caloriq）、`6`（Recigen）、`7`（Zapit）、`8`（Remka）、`9`（Roomco）、`10`（Talkos）、`11`（Vocas） | `4` |
| x-platform-id | string | 是 | 平台ID，用于标识调用平台。可选值：`1`（iOS）、`2`（Android）、`5`（Web） | `5` |

### 请求头格式

```
Authorization: Bearer <your_api_key>
Content-Type: application/json
x-app-id: 4
x-platform-id: 5
```

### 鉴权示例

```bash
curl -X POST https://api-image.charaboard.com/v1/midjourney/txt2img \
  -H "Authorization: Bearer your_api_key" \
  -H "Content-Type: application/json" \
  -H "x-app-id: 4" \
  -H "x-platform-id: 5" \
  -d '{"prompt": "a beautiful sunset"}'
```

### Header 验证失败响应

**缺少 Authorization 头** (状态码: `401 Unauthorized`)

```json
{
  "error": "Unauthorized"
}
```

**Content-Type 不正确** (状态码: `415 Unsupported Media Type`)

```json
{
  "error": "Unsupported Media Type"
}
```

**x-app-id 无效** (状态码: `400 Bad Request`)

```json
{
  "error": "Invalid x-app-id"
}
```

**x-platform-id 无效** (状态码: `400 Bad Request`)

```json
{
  "error": "Invalid x-platform-id"
}
```

### API Key 验证失败响应

当 API Key 无效、过期或格式错误时，将返回以下响应：

**状态码**: `401 Unauthorized`

```json
{
  "error": "Invalid or expired API key"
}
```

或

```json
{
  "error": "Invalid API key format"
}
```

或

```json
{
  "error": "Missing authorization header"
}
```

---

## 接口列表

### 1. 文生图接口

根据文本提示词生成图片。

**接口地址**: `POST /v1/midjourney/txt2img`

#### 请求头

| 参数名 | 类型 | 必填 | 说明 |
|--------|------|------|------|
| Authorization | string | 是 | Bearer Token，格式：`Bearer <your_api_key>` |
| Content-Type | string | 是 | 必须为 `application/json` |
| x-app-id | string | 是 | 应用ID，可选值：`1`、`2`、`3`、`4`、`5`、`6`、`7`、`8`、`9`、`10`、`11` |
| x-platform-id | string | 是 | 平台ID，可选值：`1`（iOS）、`2`（Android）、`5`（Web） |
| X-Max-Time | string | 否 | 请求超时时间（秒），例如：`60` |

#### 请求参数

| 参数名 | 类型 | 必填 | 说明                                                   |
|--------|------|------|------------------------------------------------------|
| prompt | string | 是 | 文本提示词，描述要生成的图片内容                                     |
| aspect_ratio | string | 否 | 图片宽高比，默认 `1:1`。可选值：`1:1`、`16:9`、`9:16`、`4:3`、`3:4` 等 |
| webhook_url | string | 否 | Webhook 回调地址，任务完成时通知。如果需要启用该特性，请先联系研发                |
| webhook_secret | string | 否 | Webhook 密钥，用于验证回调请求                                  |

#### 请求示例

```bash
curl -X POST https://api-image.charaboard.com/v1/midjourney/txt2img \
  -H "Authorization: Bearer your_api_key" \
  -H "Content-Type: application/json" \
  -H "x-app-id: 4" \
  -H "x-platform-id: 5" \
  -H "X-Max-Time: 60" \
  -d '{
    "prompt": "a beautiful sunset over the ocean, vibrant colors, cinematic lighting",
    "aspect_ratio": "16:9",
    "webhook_url": "https://your-domain.com/webhook",
    "webhook_secret": "your_secret_key"
  }'
```

#### 响应示例

**成功响应** (状态码: `200`)

```json
{
  "task_id": "task_1234567890abcdef"
}
```

**错误响应** (状态码: `400`)

```json
{
  "error": "Key: 'MidjourneyTxt2ImgRequest.Prompt' Error:Field validation for 'Prompt' failed on the 'required' tag",
  "code": 400
}
```

**错误响应** (状态码: `500`)

```json
{
  "error": "Internal server error",
  "code": 500
}
```

---

### 2. 任务进度查询接口

查询 Midjourney 任务的执行进度和结果。

**接口地址**: `POST /v1/midjourney/progress`

#### 请求头

| 参数名 | 类型 | 必填 | 说明 |
|--------|------|------|------|
| Authorization | string | 是 | Bearer Token，格式：`Bearer <your_api_key>` |
| Content-Type | string | 是 | 必须为 `application/json` |
| x-app-id | string | 是 | 应用ID，可选值：`1`、`2`、`3`、`4`、`5`、`6`、`7`、`8`、`9`、`10`、`11` |
| x-platform-id | string | 是 | 平台ID，可选值：`1`（iOS）、`2`（Android）、`5`（Web） |
| X-Max-Time | string | 否 | 请求超时时间（秒），例如：`60` |

#### 请求参数

| 参数名 | 类型 | 必填 | 说明 |
|--------|------|------|------|
| task_id | string | 是 | 任务ID，由文生图接口返回 |

#### 请求示例

```bash
curl -X POST https://api-image.charaboard.com/v1/midjourney/progress \
  -H "Authorization: Bearer your_api_key" \
  -H "Content-Type: application/json" \
  -H "x-app-id: 4" \
  -H "x-platform-id: 5" \
  -H "X-Max-Time: 30" \
  -d '{
    "task_id": "task_1234567890abcdef"
  }'
```

#### 响应示例

**成功响应** (状态码: `200`)

```json
{
  "task_id": "task_1234567890abcdef",
  "seed": 1234567890,
  "percentage": "100%",
  "width": 1024,
  "height": 1024,
  "status": "completed",
  "task_type": "txt2img",
  "components": ["component1", "component2"],
  "image_urls": [
    "https://example.com/image1.png",
    "https://example.com/image2.png"
  ],
  "original_image_url": "https://example.com/original.png"
}
```

**响应字段说明**

| 字段名 | 类型 | 说明 |
|--------|------|------|
| task_id | string | 任务ID |
| seed | int64 | 随机种子值（可选） |
| percentage | string | 任务完成百分比（可选） |
| width | int | 图片宽度（可选） |
| height | int | 图片高度（可选） |
| status | string | 任务状态，如：`pending`、`processing`、`completed`、`failed` |
| task_type | string | 任务类型，如：`txt2img` |
| components | array | 组件列表（可选） |
| image_urls | array | 生成的图片URL列表（可选） |
| original_image_url | string | 原始图片URL（可选） |

**错误响应** (状态码: `400`)

```json
{
  "error": "Key: 'MidjourneyFetchRequest.TaskId' Error:Field validation for 'TaskId' failed on the 'required' tag",
  "code": 400
}
```

**错误响应** (状态码: `500`)

```json
{
  "error": "Internal server error",
  "code": 500
}
```

---

## 使用流程

### 典型使用流程

1. **调用文生图接口**
   - 发送 POST 请求到 `/v1/midjourney/txt2img`
   - 提供文本提示词（prompt）
   - 获取返回的 `task_id`

2. **轮询查询任务进度**
   - 使用获取到的 `task_id` 调用 `/v1/midjourney/progress` 接口
   - 根据返回的 `status` 字段判断任务状态
   - 当 `status` 为 `completed` 时，从 `image_urls` 获取生成的图片URL

### 示例代码（伪代码）

```python
import requests
import time

# 1. 文生图
headers = {
    "Authorization": "Bearer your_api_key",
    "Content-Type": "application/json",
    "x-app-id": "4",
    "x-platform-id": "5"
}

txt2img_data = {
    "prompt": "a beautiful sunset over the ocean",
    "aspect_ratio": "16:9"
}

response = requests.post(
    "https://api-image.charaboard.com/v1/midjourney/txt2img",
    headers=headers,
    json=txt2img_data
)

task_id = response.json()["task_id"]

# 2. 轮询查询进度
while True:
    progress_data = {"task_id": task_id}
    progress_response = requests.post(
        "https://api-image.charaboard.com/v1/midjourney/progress",
        headers=headers,
        json=progress_data
    )
    
    result = progress_response.json()
    status = result.get("status")
    
    if status == "completed":
        image_urls = result.get("image_urls", [])
        print(f"任务完成！图片URL: {image_urls}")
        break
    elif status == "failed":
        print("任务失败")
        break
    else:
        print(f"任务进行中: {result.get('percentage', 'N/A')}")
        time.sleep(5)  # 等待5秒后再次查询
```

---

## 错误码说明

| 状态码 | 说明 |
|--------|------|
| 200 | 请求成功 |
| 400 | 请求参数错误（包括无效的 x-app-id 或 x-platform-id） |
| 401 | 鉴权失败（缺少 Authorization 头或 API Key 无效、过期或格式错误） |
| 415 | 不支持的媒体类型（Content-Type 不是 application/json） |
| 500 | 服务器内部错误 |

---

## 注意事项

1. **Header 验证要求**
   - 所有请求必须包含 `Authorization`、`Content-Type`、`x-app-id` 和 `x-platform-id` 请求头
   - `Content-Type` 必须严格为 `application/json`，否则会返回 415 错误
   - `x-app-id` 必须是以下值之一：`1`（FlippedApp）、`2`（HibaeApp）、`3`（AccrushApp）、`4`（CharaBoard）、`5`（Caloriq）、`6`（Recigen）、`7`（Zapit）、`8`（Remka）、`9`（Roomco）、`10`（Talkos）、`11`（Vocas）
   - `x-platform-id` 必须是以下值之一：`1`（iOS）、`2`（Android）、`5`（Web）
   - 缺少或无效的请求头会导致请求被拒绝

2. **API Key 安全**
   - 请妥善保管您的 API Key，不要泄露给他人
   - 不要在客户端代码中硬编码 API Key
   - 建议使用环境变量或安全的配置管理方式

3. **请求频率限制**
   - 请遵守 API 调用频率限制，避免频繁请求
   - 建议在查询任务进度时使用合理的轮询间隔（如 5-10 秒）

4. **超时设置**
   - 可以通过 `X-Max-Time` 请求头设置请求超时时间（秒）
   - 文生图任务可能需要较长时间，建议设置合适的超时时间

5. **Webhook 回调**
> 该特性如果需要启用，请先联系相关研发，目前尚未标准实现
   - 如果提供了 `webhook_url`，任务完成时会自动回调
   - 建议同时设置 `webhook_secret` 以验证回调请求的安全性

6. **图片URL有效期**
   - 生成的图片URL可能有有效期限制，请及时下载保存

---

## 技术支持

如有问题或需要帮助，请联系技术支持团队。

