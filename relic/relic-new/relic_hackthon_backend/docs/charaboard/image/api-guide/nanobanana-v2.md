# /v2/nanobanana 接口文档

- **接口路径**：`POST https://api-image.charaboard.com/v2/nanobanana/txt2Image`
- **接口功能**：基于 Google Vertex Gemini 的图片生成接口，支持**文生图**和**图生图**两种模式。服务端会将返回的 base64 图片上传到 S3，响应中给出 HTTPS 图片地址。
- **支持功能**：
  - ✅ 文生图（Text-to-Image）：仅使用文本提示词生成图片
  - ✅ 图生图（Image-to-Image）：上传参考图片 + 文本提示词生成新图片

## 请求头

```HTTP
Authorization: Bearer your-api-key
Content-Type: application/json
x-app-id: 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11 // 应用ID，用于标识调用来源。可选值：`1`（FlippedApp）、`2`（HibaeApp）、`3`（AccrushApp）、`4`（CharaBoard）、`5`（Caloriq）、`6`（Recigen）、`7`（Zapit）、`8`（Remka）、`9`（Roomco）、`10`（Talkos）、`11`（Vocas）
x-platfrom-id: 1,2,5
x-trace-id: req_12345
x-max-time: 60
```

## 请求体（GoogleImageGenerateRequest）

字段说明：

| 字段             | 类型   | 必填 | 说明                                                                                              |
| ---------------- | ------ | ---- | ------------------------------------------------------------------------------------------------- |
| `model`          | string | 否   | 默认 `gemini-2.5-flash-image`。可用值示例：`gemini-2.5-flash-image`、`gemini-3-pro-image-preview` |
| `contents[]`     | array  | 是   | object (Content)                                                                                  |
| safetySettings[] | array  | 否   | object (`SafetySetting`)                                                                          |
| generationConfig | object | 否   | object (`GenerationConfig`)                                                                       |

`Content`

| 字段    | 类型   | 必填 | 说明                     |
| ------- | ------ | ---- | ------------------------ |
| role    | string | 否   | 取值 user/modal,默认user |
| parts[] | array  | 是   | object (`Part`)          |

Part

| 字段          | 类型             | 必填 | 说明                                                                                         |
| ------------- | ---------------- | ---- | -------------------------------------------------------------------------------------------- |
| text          | string           | 否   | 文本内容，用于描述要生成的图片                                                               |
| `fileData`    | object(FileData) | 否   | 图片文件数据（用于图生图）。支持通过 URL 传入图片，服务端会自动转换为 base64 格式            |
| `inlineData`  | object(InlineData)| 否   | 内联数据（base64 编码的图片）。如果使用 `fileData`，服务端会自动转换为 `inlineData`          |

FileData（图生图使用）

| 字段     | 类型   | 必填 | 说明                                                                                           |
| -------- | ------ | ---- | ---------------------------------------------------------------------------------------------- |
| mimeType | string | 是   | 图片的 MIME 类型，支持：`image/jpeg`、`image/png`、`image/gif`、`image/webp` 等               |
| fileUri  | string | 是   | 图片的 URL 地址（支持 HTTP/HTTPS）。服务端会自动下载并转换为 base64 格式                      |

InlineData（内联数据）

| 字段     | 类型   | 必填 | 说明                                    |
| -------- | ------ | ---- | --------------------------------------- |
| mimeType | string | 是   | 图片的 MIME 类型                        |
| data     | string | 是   | base64 编码的图片数据（不含 data: 前缀）|

**图片数量限制**：
- `gemini-2.5-flash-image`：最多支持 **3 张**图片
- `gemini-3-pro-image-preview`：最多支持 **14 张**图片

`SafetySetting`

| 字段      | 类型                                                                                                                                | 必填 | 说明                                                                                                            |
| --------- | ----------------------------------------------------------------------------------------------------------------------------------- | ---- | --------------------------------------------------------------------------------------------------------------- |
| category  | enum[（HarmCategory）](https://docs.cloud.google.com/vertex-ai/generative-ai/docs/reference/rest/v1/HarmCategory)                   | 是   | The harm category to be blocked                                                                                 |
| threshold | enum[(HarmBlockThreshold)](https://docs.cloud.google.com/vertex-ai/generative-ai/docs/reference/rest/v1/HarmBlockThreshold)         | 是   | The threshold for blocking content. If the harm probability exceeds this threshold, the content will be blocked |
| `method`  | enum[(HarmBlockMethod)](https://docs.cloud.google.com/vertex-ai/generative-ai/docs/reference/rest/v1/SafetySetting#HarmBlockMethod) | 否   | The method for blocking content. If not specified, the default behavior is to use the probability score         |

generationConfig

| 字段               | 类型    | 必填 | 说明                                                                                                                                                                                                                                                                                      |
| ------------------ | ------- | ---- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| responseModalities | array   | 否   | - 字符串数组，传递枚举值，MODALITY_UNSPECIFIED、TEXT、IMAGE、AUDIO<br />- The modalities of the response. The model will generate a response that includes all the specified modalities. For example, if this is set to `[TEXT, IMAGE]`, the response will include both text and an image |
| imageConfig        | object  | 否   | Config for image generation features.                                                                                                                                                                                                                                                     |
| temperature        | float   | 否   | 温度参数，控制生成内容的随机性和创造性，范围 0.0-2.0。较低的值（如 0.2）使输出更确定和一致，较高的值（如 1.0）使输出更随机和富有创造性。默认值由模型决定。                                                                                                                                    |
| n                  | integer | 否   | 生成图片数量，最多 6 张，默认 `1`。当 `n > 1` 时，后端会并行生成多张图片。                                                                                                                                                                                                                  |

ImageConfig

| 字段        | 类型   | 必填 | 说明                                                                                                                                                                 |
| ----------- | ------ | ---- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| aspectRatio | string | 否   | The desired aspect ratio for the generated images,The following aspect ratios are supported:<br />"1:1" "2:3", "3:2" "3:4", "4:3" "4:5", "5:4" "9:16", "16:9" "21:9" |

其他额外参数请参考[详情](https://docs.cloud.google.com/vertex-ai/generative-ai/docs/reference/rest/v1/projects.locations.endpoints/generateContent)

## 使用场景

### 1. 文生图（Text-to-Image）

仅使用文本提示词生成图片，不包含任何图片输入。

**示例请求**：

```json
{
  "model": "gemini-2.5-flash-image",
  "contents": [
    {
      "role": "user",
      "parts": [
        { "text": "A watercolor cat with a blue scarf, studio light" }
      ]
    }
  ],
  "generationConfig": {
    "responseModalities": ["TEXT", "IMAGE"],
    "imageConfig": { "aspectRatio": "1:1" },
    "temperature": 1.0,
    "n": 1
  }
}
```

### 2. 图生图（Image-to-Image）

上传参考图片 + 文本提示词，基于参考图片生成新图片。

**重要说明**：
- **方式一：使用 `fileData`**（推荐用于图片 URL）
  - 使用 `fileData` 字段传入图片 URL，服务端会自动下载并转换为 base64 格式
  - 图片 URL 必须可公开访问（支持 HTTP/HTTPS）
  - **不支持 base64 URL（data URI）**，如 `data:image/jpeg;base64,...`
  - 建议先上传图片到 S3 或其他云存储，获取公开访问 URL
  
- **方式二：使用 `inlineData`**（推荐用于已有 base64 数据）
  - 如果已有 base64 编码的图片数据，直接使用 `inlineData` 字段
  - `data` 字段应为纯 base64 字符串（不含 `data:image/...;base64,` 前缀）
  - 需要同时提供 `mimeType` 字段（如 `image/jpeg`、`image/png` 等）

**示例请求（单张图片）**：

```json
{
  "model": "gemini-2.5-flash-image",
  "contents": [
    {
      "role": "user",
      "parts": [
        { "text": "Make this image more vibrant and colorful" },
        {
          "fileData": {
            "mimeType": "image/jpeg",
            "fileUri": "https://example.com/reference-image.jpg"
          }
        }
      ]
    }
  ],
  "generationConfig": {
    "responseModalities": ["TEXT", "IMAGE"],
    "imageConfig": { "aspectRatio": "1:1" },
    "temperature": 0.8,
    "n": 1
  }
}
```

**示例请求（多张图片）**：

```json
{
  "model": "gemini-3-pro-image-preview",
  "contents": [
    {
      "role": "user",
      "parts": [
        { "text": "Combine these images into a single cohesive scene" },
        {
          "fileData": {
            "mimeType": "image/jpeg",
            "fileUri": "https://example.com/image1.jpg"
          }
        },
        {
          "fileData": {
            "mimeType": "image/png",
            "fileUri": "https://example.com/image2.png"
          }
        },
        {
          "fileData": {
            "mimeType": "image/jpeg",
            "fileUri": "https://example.com/image3.jpg"
          }
        }
      ]
    }
  ],
  "generationConfig": {
    "responseModalities": ["TEXT", "IMAGE"],
    "imageConfig": { "aspectRatio": "16:9" },
    "temperature": 1.0,
    "n": 1
  }
}
```

**示例请求（使用 inlineData，直接传入 base64）**：

```json
{
  "model": "gemini-2.5-flash-image",
  "contents": [
    {
      "role": "user",
      "parts": [
        { "text": "Enhance this image with more details" },
        {
          "inlineData": {
            "mimeType": "image/jpeg",
            "data": "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg=="
          }
        }
      ]
    }
  ],
  "generationConfig": {
    "responseModalities": ["TEXT", "IMAGE"],
    "imageConfig": { "aspectRatio": "1:1" },
    "temperature": 0.8
  }
}
```

**注意事项**：
- 图片顺序很重要，建议先放文本提示词，再放图片
- **`fileData.fileUri` 不支持 base64 URL**（如 `data:image/jpeg;base64,...`），只支持 HTTP/HTTPS URL
- 如果已有 base64 数据，请直接使用 `inlineData` 字段，`data` 字段应为纯 base64 字符串（不含 `data:image/...;base64,` 前缀）
- 使用 `fileData` 时，所有图片的 URL 必须可公开访问
- 服务端会自动将 `fileData` 转换为 `inlineData`（base64），无需手动转换

## 成功响应（200 OK，GoogleImageGenerateResponse）

- 服务端会把返回的 `inlineData.data`（原始 base64）上传到 S3，并将字段替换为 HTTPS URL，方便直接使用。

示例：

```json
{
  "candidates": [
    {
      "content": {
        "role": "model",
        "parts": [
          { "text": "Here is your image." },
          {
            "inlineData": {
              "mimeType": "image/png",
              "data": "https://your-s3-bucket.s3.amazonaws.com/xxx.png"
            }
          }
        ]
      },
      "finishReason": "STOP"
    }
  ],
  "usageMetadata": {
    "promptTokenCount": 123,
    "candidatesTokenCount": 456,
    "totalTokenCount": 579
  }
}
```

---

## 异步接口

NanoBanana 提供异步图片生成接口，适用于需要较长处理时间的场景。异步接口采用任务提交-轮询查询的模式。

### 1. 提交异步任务

**接口地址**: `POST /v1/nanobanana/async/txt2Image`

**请求参数**: 与同步接口完全相同，参考上文"请求体（GoogleImageGenerateRequest）"

**请求示例（文生图）**:

```json
{
  "model": "gemini-3-pro-image-preview",
  "contents": [
    {
      "role": "user",
      "parts": [
        {
          "text": "Generate an image of a serene Japanese garden with cherry blossoms"
        }
      ]
    }
  ],
  "generationConfig": {
    "responseModalities": ["TEXT", "IMAGE"],
    "n": 1
  }
}
```

**请求示例（图生图）**:

```json
{
  "model": "gemini-2.5-flash-image",
  "contents": [
    {
      "role": "user",
      "parts": [
        { "text": "Make this image more vibrant and colorful" },
        {
          "fileData": {
            "mimeType": "image/jpeg",
            "fileUri": "https://example.com/reference-image.jpg"
          }
        }
      ]
    }
  ],
  "generationConfig": {
    "responseModalities": ["TEXT", "IMAGE"],
    "imageConfig": { "aspectRatio": "1:1" },
    "temperature": 0.8,
    "n": 1
  }
}
```

**响应格式**:

```json
{
  "code": 0,
  "msg": "success",
  "data": {
    "task_id": "b11744a8-a950-4a21-89e4-cd184160557e"
  }
}
```

**响应字段说明**:

| 字段         | 类型   | 描述                                    |
| ------------ | ------ | --------------------------------------- |
| code         | int    | 状态码，0 表示成功                      |
| msg          | string | 状态消息                                |
| data.task_id | string | 任务ID，用于后续查询任务进度和结果      |

### 2. 查询任务进度

**接口地址**: `GET /v1/nanobanana/async/progress`

**请求参数**:

| 参数    | 类型   | 必需 | 描述   |
| ------- | ------ | ---- | ------ |
| task_id | string | 是   | 任务ID |

**请求示例**:

```
GET /v1/nanobanana/async/progress?task_id=b11744a8-a950-4a21-89e4-cd184160557e
```

**响应格式**:

```json
{
  "code": 0,
  "msg": "success",
  "data": {
    "task_id": "b11744a8-a950-4a21-89e4-cd184160557e",
    "status": "completed",
    "progress": 1.0,
    "imgs": [
      "https://your-s3-bucket.s3.amazonaws.com/generated-image.png"
    ],
    "eta": 0
  }
}
```

**响应字段说明**:

| 字段          | 类型     | 描述                                                                 |
| ------------- | -------- | -------------------------------------------------------------------- |
| code          | int      | 状态码，0 表示成功                                                   |
| msg           | string   | 状态消息                                                             |
| data.task_id  | string   | 任务ID                                                               |
| data.status   | string   | 任务状态：`pending`（等待中）、`processing`（处理中）、`completed`（已完成）、`failed`（失败） |
| data.progress | float    | 任务进度，范围 0.0-1.0                                               |
| data.imgs     | string[] | 生成的图片URL列表（仅在 status=completed 时返回）                    |
| data.eta      | int      | 预计剩余时间（秒）                                                   |

**任务状态说明**:

- **pending**: 任务已提交，等待处理
- **processing**: 任务正在处理中
- **completed**: 任务已完成，可以获取生成的图片
- **failed**: 任务失败，`msg` 字段包含错误信息

**图片URL格式说明**:

- 服务端会自动将生成的图片上传到 S3
- 返回的 `imgs` 数组包含 HTTPS URL，可直接访问
- 图片URL格式：`https://your-s3-bucket.s3.amazonaws.com/xxx.png`

**使用建议**:

1. 提交任务后，建议每 2-3 秒轮询一次任务状态
2. 任务通常在 30-90 秒内完成（取决于模型和图片数量）
3. 任务结果保留 24 小时，请及时获取
4. 如果任务失败，`msg` 字段会包含详细的错误信息

**完整使用示例**:

```python
import requests
import time

# 1. 提交任务
response = requests.post(
    "https://api-image.charaboard.com/v1/nanobanana/async/txt2Image",
    headers={
        "Authorization": "Bearer your-api-key",
        "Content-Type": "application/json",
        "x-app-id": "1"
    },
    json={
        "model": "gemini-3-pro-image-preview",
        "contents": [
            {
                "role": "user",
                "parts": [
                    {
                        "text": "Generate an image of a serene Japanese garden with cherry blossoms"
                    }
                ]
            }
        ]
    }
)

task_id = response.json()["data"]["task_id"]
print(f"任务已提交，任务ID: {task_id}")

# 2. 轮询任务状态
while True:
    response = requests.get(
        f"https://api-image.charaboard.com/v1/nanobanana/async/progress?task_id={task_id}",
        headers={
            "Authorization": "Bearer your-api-key",
            "x-app-id": "1"
        }
    )

    result = response.json()
    status = result["data"]["status"]
    progress = result["data"]["progress"]

    print(f"状态: {status}, 进度: {progress*100:.0f}%")

    if status == "completed":
        images = result["data"]["imgs"]
        print(f"任务完成！生成了 {len(images)} 张图片")
        for i, img_url in enumerate(images):
            print(f"图片 {i+1}: {img_url}")
        break
    elif status == "failed":
        print(f"任务失败: {result['msg']}")
        break

    time.sleep(3)  # 等待3秒后再次查询
```
