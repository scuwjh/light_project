# FLUX API 调用文档

## 基础信息

- **服务域名**: `https://api-image.charaboard.com`
- **API 版本**: v1
- **协议**: HTTPS
- **数据格式**: JSON
- **处理方式**: 异步处理（需要轮询查询任务状态）

## 鉴权说明

所有 FLUX API 接口都需要进行身份验证和 Header 验证。请在请求头中包含必要的字段。

### 鉴权方式

使用 **Bearer Token** 方式进行鉴权。

### 请求头要求

所有请求必须包含以下请求头：

| 请求头        | 类型   | 必填 | 说明                                                                                                                                                                                                                                       | 示例值                  |
| ------------- | ------ | ---- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ | ----------------------- |
| Authorization | string | 是   | Bearer Token，格式：`Bearer <your_api_key>`                                                                                                                                                                                              | `Bearer your_api_key` |
| Content-Type  | string | 是   | 必须为 `application/json`                                                                                                                                                                                                                | `application/json`    |
| x-app-id      | string | 是   | 应用ID，用于标识调用来源。可选值：`1`（FlippedApp）、`2`（HibaeApp）、`3`（AccrushApp）、`4`（CharaBoard）、`5`（Caloriq）、`6`（Recigen）、`7`（Zapit）、`8`（Remka）、`9`（Roomco）、`10`（Talkos）、`11`（Vocas） | `4`                   |
| x-platform-id | string | 是   | 平台ID，用于标识调用平台。可选值：`1`（iOS）、`2`（Android）、`5`（Web）                                                                                                                                                             | `5`                   |

### 请求头格式

```
Authorization: Bearer <your_api_key>
Content-Type: application/json
x-app-id: 4
x-platform-id: 5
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

## 通用响应格式

所有接口在成功提交任务后，都会返回以下格式的响应：

```json
{
  "id": "task_123456",
  "polling_url": "https://api.example.com/poll?task_id=task_123456"
}
```

### 轮询查询结果

使用返回的 `polling_url` 进行轮询查询，直到任务完成。

**轮询接口**: `GET /v1/flux/poll?polling_url={polling_url}`

**响应格式**:

```json
{
  "id": "task_123456",
  "status": "Ready",
  "result": {
    "sample": "https://example.com/generated-image.png"
  }
}
```

**状态值说明**:

- `Pending`: 任务处理中
- `Ready`: 任务完成
- `Error`: 任务失败

## API 接口列表

### 1. FLUX Kontext Pro

#### 1.1 文生图 (Text2Image)

**接口地址**: `POST /v1/flux/kontext_pro/text2img`

**请求参数**:

| 字段              | 类型    | 必填 | 说明                                                                       | 示例值                                  |
| ----------------- | ------- | ---- | -------------------------------------------------------------------------- | --------------------------------------- |
| prompt            | string  | 是   | 生成图像的文本提示。                                                       | `"a beautiful sunset over the ocean"` |
| seed              | number  | 否   | 随机种子，用于生成可复现的结果                                             | `12345`                               |
| aspect_ratio      | string  | 否   | 图像的宽高比在21:9和9:21之间                                               | `"16:9"`, `"1:1"`, `"9:16"`       |
| output_format     | string  | 否   | 输出图像格式                                                               | `"png"`, `"jpeg"`                   |
| webhook_url       | string  | 否   | Webhook回调地址，任务完成时通知                                            | `"https://example.com/webhook"`       |
| prompt_upsampling | boolean | 否   | 是否在提示下执行上采样。如果处于活动状态，则会自动修改提示以生成更多创意。 | `true`, `false`                     |
| safety_tolerance  | number  | 否   | 输入和输出调节的容忍度。在0到6之间，0表示最严格，6表示最不严格。           | `1`                                   |
| webhook_secret    | string  | 否   | webhook签名验证的可选密钥                                                  | xxx                                     |

**请求示例**:

```bash
curl --request POST \
  --url https://api-image.charaboard.com/v1/flux/kontext_pro/text2img \
  --header 'Content-Type: application/json' \
  --header 'x-key: <api-key>' \
  --data '{
  "prompt": "ein fantastisches bild",
  "seed": 42,
  "aspect_ratio": "<string>",
  "output_format": "jpeg",
  "webhook_url": "<string>",
  "webhook_secret": "<string>",
  "prompt_upsampling": false,
  "safety_tolerance": 2
}'
```

#### 1.2 图生图 (Image2Image)

**接口地址**: `POST /v1/flux/kontext_pro/image2img`

**请求参数**:

继承文生图的所有参数，额外包含：

| 字段          | 类型   | 必填 | 说明                         | 示例值                                                                 |
| ------------- | ------ | ---- | ---------------------------- | ---------------------------------------------------------------------- |
| input_image   | string | 是   | 输入图像的 Base64 编码或 URL | `"data:image/png;base64,..."` 或 `"https://example.com/image.png"` |
| input_image_2 | string | 否   | 第二张输入图像               | 同上                                                                   |
| input_image_3 | string | 否   | 第三张输入图像               | 同上                                                                   |
| input_image_4 | string | 否   | 第四张输入图像               | 同上                                                                   |

**请求示例**:

```bash
curl --request POST \
  --url https://api-image.charaboard.com/v1/flux/kontext_pro/text2img \
  --header 'Content-Type: application/json' \
  --header 'x-key: <api-key>' \
  --data '{
  "prompt": "ein fantastisches bild",
  "input_image": "<string>",
  "input_image_2": "<string>",
  "input_image_3": "<string>",
  "input_image_4": "<string>",
  "seed": 42,
  "aspect_ratio": "<string>",
  "output_format": "jpeg",
  "webhook_url": "<string>",
  "webhook_secret": "<string>",
  "prompt_upsampling": false,
  "safety_tolerance": 2
}'

```

### 2. FLUX Kontext Max

#### 2.1 文生图 (Text2Image)

**接口地址**: `POST /v1/flux/kontext_max/text2img`

**请求参数**: 与 FLUX Kontext Pro 文生图相同

**请求示例**:

```bash
curl -X POST https://api-image.charaboard.com/v1/flux/kontext_max/text2img \
  -H "Authorization: Bearer your_api_key" \
  -H "Content-Type: application/json" \
  -H "x-app-id: 4" \
  -H "x-platform-id: 5" \
  -d '{
    "prompt": "a futuristic cityscape at night",
    "aspect_ratio": "16:9",
    "prompt_upsampling": true
  }'
```

#### 2.2 图生图 (Image2Image)

**接口地址**: `POST /v1/flux/kontext_max/image2img`

**请求参数**: 与 FLUX Kontext Pro 图生图相同

### 3. FLUX Dev

#### 3.1 文生图 (Text2Image)

**接口地址**: `POST /v1/flux/dev/text2img`

**请求参数**:

| 字段              | 类型    | 必填 | 说明                                                      | 示例值                            |
| ----------------- | ------- | ---- | --------------------------------------------------------- | --------------------------------- |
| prompt            | string  | 是   | 图像生成提示词                                            | `"a beautiful landscape"`       |
| width             | number  | 否   | 图像宽度（像素），范围 256 <= x <= 1440，且必须为32的倍数 | `1024`                          |
| height            | number  | 否   | 图像高度（像素），范围 256 <= x <= 1440，且必须为32的倍数 | `1024`                          |
| steps             | number  | 否   | 生成步数，范围 1 <= x <= 50                              | `28`                            |
| prompt_upsampling | boolean | 否   | 是否启用提示词增强                                        | `true`                          |
| seed              | number  | 否   | 随机种子                                                  | `12345`                         |
| guidance          | number  | 否   | 引导强度，范围 1.5 <= x <= 5                              | `3.5`                           |
| safety_tolerance  | number  | 是   | 安全容忍度，范围 0 <= x <= 6                              | `1`                            |
| output_format     | string  | 否   | 输出图像格式                                              | `"png"`, `"jpeg"`             |
| webhook_url       | string  | 否   | Webhook回调地址                                           | `"https://example.com/webhook"` |
| webhook_secret    | string  | 否   | Webhook密钥                                               | `"your_secret"`                 |

**请求示例**:

```bash
curl -X POST https://api-image.charaboard.com/v1/flux/dev/text2img \
  -H "Authorization: Bearer your_api_key" \
  -H "Content-Type: application/json" \
  -H "x-app-id: 4" \
  -H "x-platform-id: 5" \
  -d '{
    "prompt": "a beautiful landscape",
    "width": 1024,
    "height": 1024,
    "steps": 28,
    "guidance": 3.5,
    "safety_tolerance": 3,
    "seed": 12345
  }'
```

#### 3.2 图生图 (Image2Image)

**接口地址**: `POST /v1/flux/dev/image2img`

**请求参数**:

继承文生图的所有参数，额外包含：

| 字段         | 类型   | 必填 | 说明                         | 示例值        |
| ------------ | ------ | ---- | ---------------------------- | ------------- |
| image_prompt | string | 是   | 输入图像的 Base64 编码或 URL | https://xxxxx |

**请求示例**:

```bash
curl -X POST https://api-image.charaboard.com/v1/flux/dev/image2img \
  -H "Authorization: Bearer your_api_key" \
  -H "Content-Type: application/json" \
  -H "x-app-id: 4" \
  -H "x-platform-id: 5" \
  -d '{
    "prompt": "enhance this image",
    "image_prompt": "https://xxxx",
    "width": 1024,
    "height": 1024,
    "safety_tolerance": 3
  }'
```

### 4. FLUX Pro 1.1

#### 4.1 文生图 (Text2Image)

**接口地址**: `POST /v1/flux/pro_1_1/text2img`

**请求参数**:

| 字段              | 类型    | 必填 | 说明                                                      | 示例值                            |
| ----------------- | ------- | ---- | --------------------------------------------------------- | --------------------------------- |
| prompt            | string  | 是   | 图像生成提示词                                            | `"a beautiful sunset"`          |
| width             | number  | 否   | 图像宽度（像素），范围 256 <= x <= 1440，且必须为32的倍数 | `1024`                          |
| height            | number  | 否   | 图像高度（像素），范围 256 <= x <= 1440，且必须为32的倍数 | `1024`                          |
| prompt_upsampling | boolean | 否   | 是否启用提示词增强                                        | `true`                          |
| seed              | number  | 否   | 随机种子                                                  | `12345`                         |
| safety_tolerance  | number  | 否   | 安全容忍度，范围 0 <= x <= 6                              | `1`                             |
| output_format     | string  | 否   | 输出图像格式                                              | `"png"`, `"jpeg"`             |
| webhook_url       | string  | 否   | Webhook回调地址                                           | `"https://example.com/webhook"` |
| webhook_secret    | string  | 否   | Webhook密钥                                               | `"your_secret"`                 |

**请求示例**:

```bash
curl -X POST https://api-image.charaboard.com/v1/flux/pro_1_1/text2img \
  -H "Authorization: Bearer your_api_key" \
  -H "Content-Type: application/json" \
  -H "x-app-id: 4" \
  -H "x-platform-id: 5" \
  -d '{
    "prompt": "a beautiful sunset",
    "width": 1024,
    "height": 1024,
    "prompt_upsampling": true,
    "safety_tolerance": 3
  }'
```

#### 4.2 图生图 (Image2Image)

**接口地址**: `POST /v1/flux/pro_1_1/image2img`

**请求参数**:

继承文生图的所有参数，额外包含：

| 字段         | 类型   | 必填 | 说明                         | 示例值   |
| ------------ | ------ | ---- | ---------------------------- | -------- |
| image_prompt | string | 是   | 输入图像的 Base64 编码或 URL | https:// |

### 5. FLUX Pro 1.1 Ultra

#### 5.1 文生图 (Text2Image)

**接口地址**: `POST /v1/flux/pro_1_1_ultra/text2img`

**请求参数**:

| 字段              | 类型    | 必填 | 说明                             | 示例值                            |
| ----------------- | ------- | ---- | -------------------------------- | --------------------------------- |
| prompt            | string  | 是   | 图像生成提示词                   | `"a beautiful sunset"`          |
| prompt_upsampling | boolean | 否   | 是否启用提示词增强               | `true`                          |
| seed              | number  | 否   | 随机种子                         | `12345`                         |
| aspect_ratio      | string  | 否   | 图像的宽高比在21:9和9:21之间     | `"16:9"`, `"1:1"`, `"9:16"` |
| safety_tolerance  | number  | 否   | 安全容忍度，范围 0 <= x <= 6     | `1`                             |
| output_format     | string  | 否   | 输出图像格式                     | `"png"`, `"jpeg"`             |
| raw               | boolean | 否   | 生成处理更少、看起来更自然的图像 | `true`                          |
| webhook_url       | string  | 否   | Webhook回调地址                  | `"https://example.com/webhook"` |
| webhook_secret    | string  | 否   | Webhook密钥                      | `"your_secret"`                 |

**请求示例**:

```bash
curl -X POST https://api-image.charaboard.com/v1/flux/pro_1_1_ultra/text2img \
  -H "Authorization: Bearer your_api_key" \
  -H "Content-Type: application/json" \
  -H "x-app-id: 4" \
  -H "x-platform-id: 5" \
  -d '{
    "prompt": "a beautiful sunset",
    "aspect_ratio": "16:9",
    "safety_tolerance": 3,
    "prompt_upsampling": true
  }'
```

#### 5.2 图生图 (Image2Image)

**接口地址**: `POST /v1/flux/pro_1_1_ultra/image2img`

**请求参数**:

继承文生图的所有参数，额外包含：

| 字段                  | 类型   | 必填 | 说明                         | 示例值            |
| --------------------- | ------ | ---- | ---------------------------- | ----------------- |
| image_prompt          | string | 是   | 输入图像的 Base64 编码或 URL | https://          |
| image_prompt_strength | number | 否   | 提示和图像提示之间的混合     | `0.0` - `1.0` |

### 6. FLUX Pro 1.0 Fill（图像填充）

**接口地址**: `POST /v1/flux/pro_1_0_fill/image2img`

**请求参数**:

| 字段              | 类型    | 必填 | 说明                                                                                                                                                                                                                                              | 示例值                            |
| ----------------- | ------- | ---- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | --------------------------------- |
| image             | string  | 是   | 输入图像的 Base64 编码或 URL，如果需要，可以包含阿尔法掩码。                                                                                                                                                                                      | `"data:image/png;base64,..."`   |
| mask              | string  | 否   | 遮罩图像的 Base64 编码或 URL，指定需要填充的区域；<br />表示要在图像中修改的区域的掩码。遮罩的尺寸应与图像相同，并且为黑白；<br />黑色区域（0%）表示没有修改，而白色区域（100%）表示需要修复的区域；<br />如果在原始图像中提供alpha遮罩，则为可选 | `"data:image/png;base64,..."`   |
| prompt            | string  | 是   | 您要进行的更改的描述。本文指导修复过程，允许您为蒙版区域指定特征、样式或修改。                                                                                                                                                                    | `"a beautiful flower"`          |
| steps             | number  | 否   | 图像生成过程的步骤数，范围 15 <= x <= 50                                                                                                                                                                                                          | `28`                            |
| prompt_upsampling | boolean | 否   | 是否在提示下执行上采样。如果处于活动状态，则自动修改提示以生成更多创意                                                                                                                                                                            | `true`                          |
| seed              | number  | 否   | 随机种子                                                                                                                                                                                                                                          | `12345`                         |
| guidance          | number  | 否   | 图像生成过程的指导强度，范围 1.5 <= x <= 100                                                                                                                                                                                                      | `3.5`                           |
| output_format     | string  | 否   | 输出图像格式                                                                                                                                                                                                                                      | `"png"`, `"jpeg"`             |
| safety_tolerance  | number  | 否   | 输入和输出调节的容忍度。在0到6之间，0表示最严格，6表示最不严格                                                                                                                                                                                    | `1`                            |
| webhook_url       | string  | 否   | Webhook回调地址                                                                                                                                                                                                                                   | `"https://example.com/webhook"` |
| webhook_secret    | string  | 否   | Webhook密钥                                                                                                                                                                                                                                       | `"your_secret"`                 |

**请求示例**:

```bash
curl --request POST \
  --url https://api-image.charaboard.com/v1/flux/pro_1_0_fill/image2img \
  --header 'Content-Type: application/json' \
  --header 'x-key: <api-key>' \
  --data '{
  "image": "<string>",
  "mask": "<string>",
  "prompt": "ein fantastisches bild",
  "steps": 50,
  "prompt_upsampling": true,
  "seed": 123,
  "guidance": 50.75,
  "output_format": "jpeg",
  "safety_tolerance": 2,
  "webhook_url": "<string>",
  "webhook_secret": "<string>"
}'
```

### 7. FLUX Pro 1.0 Expand（图像扩展）

**接口地址**: `POST /v1/flux/pro_1_0_expand/image2img`

**请求参数**:

| 字段              | 类型    | 必填 | 说明                                                                           | 示例值                            |
| ----------------- | ------- | ---- | ------------------------------------------------------------------------------ | --------------------------------- |
| image             | string  | 是   | 输入图像的 Base64 编码或 URL，表示要展开的图像。                               | `"data:image/png;base64,..."`   |
| top               | number  | 否   | 向上扩展的像素数，范围 0 <= x <= 2048                                          | `100`                           |
| bottom            | number  | 否   | 向下扩展的像素数，范围 0 <= x <= 2048                                          | `100`                           |
| left              | number  | 否   | 向左扩展的像素数，范围 0 <= x <= 2048                                          | `100`                           |
| right             | number  | 否   | 向右扩展的像素数，范围 0 <= x <= 2048                                          | `100`                           |
| prompt            | string  | 是   | 您要进行的更改的描述。本文指导展开过程，允许您为展开区域指定特征、样式或修改。 | `"extend the landscape"`        |
| steps             | number  | 否   | 图像生成过程的步骤数，范围 15 <= x <= 50                                       | `28`                            |
| prompt_upsampling | boolean | 否   | 是否在提示下执行上采样。如果处于活动状态，则自动修改提示以生成更多创意         | `true`                          |
| seed              | number  | 否   | 随机种子                                                                       | `12345`                         |
| guidance          | number  | 否   | 图像生成过程的指导强度，1.5 <= x <= 100                                        | `3.5`                           |
| output_format     | string  | 否   | 输出图像格式                                                                   | `"png"`, `"jpeg"`             |
| safety_tolerance  | number  | 否   | 输入和输出调节的容忍度。在0到6之间，0表示最严格，6表示最不严格。               | `1`                            |
| webhook_url       | string  | 否   | Webhook回调地址                                                                | `"https://example.com/webhook"` |
| webhook_secret    | string  | 否   | Webhook密钥                                                                    | `"your_secret"`                 |

**请求示例**:

```bash
curl --request POST \
  --url https://api-image.charaboard.com/v1/flux/pro_1_0_expand/image2img \
  --header 'Content-Type: application/json' \
  --header 'x-key: <api-key>' \
  --data '{
  "image": "<string>",
  "top": 1024,
  "bottom": 1024,
  "left": 1024,
  "right": 1024,
  "prompt": "ein fantastisches bild",
  "steps": 50,
  "prompt_upsampling": true,
  "seed": 123,
  "guidance": 50.75,
  "output_format": "jpeg",
  "safety_tolerance": 2,
  "webhook_url": "<string>",
  "webhook_secret": "<string>"
}'
```

### 8. FLUX.2 Klein 9B

FLUX.2 Klein 9B 是一个高性能的图像生成模型，支持文生图和图生图。

#### 8.1 文生图 (Text2Image)

**接口地址**: `POST /v1/flux/flux_2_klein_9b/text2img`

**请求参数**:

| 字段             | 类型   | 必填 | 说明                                                     | 示例值                            |
| ---------------- | ------ | ---- | -------------------------------------------------------- | --------------------------------- |
| prompt           | string | 是   | 图像生成提示词                                           | `"a beautiful landscape"`       |
| seed             | number | 否   | 随机种子，用于生成可复现的结果                           | `12345`                         |
| width            | number | 否   | 图像宽度（像素），最小 64                                | `1024`                          |
| height           | number | 否   | 图像高度（像素），最小 64                                | `1024`                          |
| safety_tolerance | number | 否   | 安全容忍度，范围 0-5，0表示最严格，5表示最不严格         | `2`                             |
| output_format    | string | 否   | 输出图像格式，支持 jpeg、png                             | `"jpeg"`, `"png"`             |
| webhook_url      | string | 否   | Webhook回调地址，任务完成时通知                          | `"https://example.com/webhook"` |
| webhook_secret   | string | 否   | Webhook密钥                                              | `"your_secret"`                 |

**请求示例**:

```bash
curl -X POST https://api-image.charaboard.com/v1/flux/flux_2_klein_9b/text2img \
  -H "Authorization: Bearer your_api_key" \
  -H "Content-Type: application/json" \
  -H "x-app-id: 4" \
  -H "x-platform-id: 5" \
  -d '{
    "prompt": "a beautiful landscape with mountains and lake",
    "width": 1024,
    "height": 1024,
    "safety_tolerance": 2,
    "output_format": "jpeg"
  }'
```

#### 8.2 图生图 (Image2Image)

**接口地址**: `POST /v1/flux/flux_2_klein_9b/image2img`

**请求参数**:

继承文生图的所有参数，额外包含：

| 字段          | 类型   | 必填 | 说明                         | 示例值                                                                 |
| ------------- | ------ | ---- | ---------------------------- | ---------------------------------------------------------------------- |
| input_image   | string | 是   | 输入图像的 Base64 编码或 URL | `"data:image/png;base64,..."` 或 `"https://example.com/image.png"` |
| input_image_2 | string | 否   | 第二张输入图像               | 同上                                                                   |
| input_image_3 | string | 否   | 第三张输入图像               | 同上                                                                   |
| input_image_4 | string | 否   | 第四张输入图像               | 同上                                                                   |

**请求示例**:

```bash
curl -X POST https://api-image.charaboard.com/v1/flux/flux_2_klein_9b/image2img \
  -H "Authorization: Bearer your_api_key" \
  -H "Content-Type: application/json" \
  -H "x-app-id: 4" \
  -H "x-platform-id: 5" \
  -d '{
    "prompt": "enhance this landscape",
    "input_image": "https://example.com/image.png",
    "safety_tolerance": 2
  }'
```

### 9. FLUX.2 Klein 4B

FLUX.2 Klein 4B 是一个更轻量级的图像生成模型，提供快速的生成速度。

#### 9.1 文生图 (Text2Image)

**接口地址**: `POST /v1/flux/flux_2_klein_4b/text2img`

**请求参数**: 与 FLUX.2 Klein 9B 文生图相同

**请求示例**:

```bash
curl -X POST https://api-image.charaboard.com/v1/flux/flux_2_klein_4b/text2img \
  -H "Authorization: Bearer your_api_key" \
  -H "Content-Type: application/json" \
  -H "x-app-id: 4" \
  -H "x-platform-id: 5" \
  -d '{
    "prompt": "a futuristic cityscape",
    "width": 1024,
    "height": 1024,
    "safety_tolerance": 2
  }'
```

#### 9.2 图生图 (Image2Image)

**接口地址**: `POST /v1/flux/flux_2_klein_4b/image2img`

**请求参数**: 与 FLUX.2 Klein 9B 图生图相同

### 10. FLUX.2 PRO

FLUX.2 PRO 是专业级的图像生成模型，提供高质量的图像输出。

#### 10.1 文生图 (Text2Image)

**接口地址**: `POST /v1/flux/flux_2_pro/text2img`

**请求参数**: 与 FLUX.2 Klein 9B 文生图相同

**请求示例**:

```bash
curl -X POST https://api-image.charaboard.com/v1/flux/flux_2_pro/text2img \
  -H "Authorization: Bearer your_api_key" \
  -H "Content-Type: application/json" \
  -H "x-app-id: 4" \
  -H "x-platform-id: 5" \
  -d '{
    "prompt": "professional portrait photography",
    "width": 1024,
    "height": 1024,
    "safety_tolerance": 2,
    "output_format": "png"
  }'
```

#### 10.2 图生图 (Image2Image)

**接口地址**: `POST /v1/flux/flux_2_pro/image2img`

**请求参数**: 与 FLUX.2 Klein 9B 图生图相同

### 11. FLUX.2 FLEX

FLUX.2 FLEX 是灵活的图像生成模型，平衡了质量和速度。

#### 11.1 文生图 (Text2Image)

**接口地址**: `POST /v1/flux/flux_2_flex/text2img`

**请求参数**: 与 FLUX.2 Klein 9B 文生图相同

**请求示例**:

```bash
curl -X POST https://api-image.charaboard.com/v1/flux/flux_2_flex/text2img \
  -H "Authorization: Bearer your_api_key" \
  -H "Content-Type: application/json" \
  -H "x-app-id: 4" \
  -H "x-platform-id: 5" \
  -d '{
    "prompt": "abstract art with vibrant colors",
    "width": 1024,
    "height": 768,
    "safety_tolerance": 2
  }'
```

#### 11.2 图生图 (Image2Image)

**接口地址**: `POST /v1/flux/flux_2_flex/image2img`

**请求参数**: 与 FLUX.2 Klein 9B 图生图相同

### 12. FLUX.2 MAX

FLUX.2 MAX 是最高质量的图像生成模型，适合需要极致细节的场景。

#### 12.1 文生图 (Text2Image)

**接口地址**: `POST /v1/flux/flux_2_max/text2img`

**请求参数**: 与 FLUX.2 Klein 9B 文生图相同

**请求示例**:

```bash
curl -X POST https://api-image.charaboard.com/v1/flux/flux_2_max/text2img \
  -H "Authorization: Bearer your_api_key" \
  -H "Content-Type: application/json" \
  -H "x-app-id: 4" \
  -H "x-platform-id: 5" \
  -d '{
    "prompt": "ultra detailed architectural rendering",
    "width": 1024,
    "height": 1024,
    "safety_tolerance": 2,
    "output_format": "png"
  }'
```

#### 12.2 图生图 (Image2Image)

**接口地址**: `POST /v1/flux/flux_2_max/image2img`

**请求参数**: 与 FLUX.2 Klein 9B 图生图相同

## 错误处理

### 常见错误码

| 状态码 | 说明             | 解决方案                                  |
| ------ | ---------------- | ----------------------------------------- |
| 400    | 请求参数错误     | 检查请求参数是否符合要求                  |
| 401    | 未授权           | 检查 Authorization 头是否正确             |
| 415    | 不支持的媒体类型 | 确保 Content-Type 为 `application/json` |
| 500    | 服务器内部错误   | 稍后重试或联系技术支持                    |

### 错误响应格式

```json
{
  "error": "错误描述信息",
  "code": "ERROR_CODE"
}
```

## 注意事项

1. **异步处理**: 所有接口都是异步的，提交任务后会立即返回 `polling_url`，需要通过轮询接口查询任务状态。
2. **图像格式**: 支持的输入图像格式包括 JPEG 和 PNG，可以通过 Base64 编码或 URL 方式提供。
3. **安全容忍度**: `safety_tolerance` 参数范围通常为 1-5，数值越高，内容审核越宽松。
4. **宽高比**: 对于支持 `aspect_ratio` 的接口，常用值包括 `"16:9"`、`"1:1"`、`"9:16"`、`"4:3"`、`"3:4"` 等。
5. **Webhook**: 如果提供了 `webhook_url`，任务完成时会自动回调该地址，无需手动轮询。
6. **轮询频率**: 建议轮询间隔为 10 秒，避免过于频繁的请求。
