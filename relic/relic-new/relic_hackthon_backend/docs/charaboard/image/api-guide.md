# 图像生成API接口文档

## 接口概述

本文档描述了Image API平台的API调用接口规范。所有接口都需要通过API Key进行身份验证。

### 平台域名：

https://api-image.charaboard.com

## 基本信息

- **请求方法**: POST
- **接口地址**: `/v1/byteplus/images/generations`
- **认证方式**: Bearer Token (在Header中传递)
- **Content-Type**: `application/json`

## 请求参数

### 请求参数说明

Header字段

| Header            | 类型    | 必需 | 描述                       | 枚举值                                                                                                                                                                                                                                     |
| ----------------- | ------- | ---- | -------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| `Authorization` | string  | 是   | Bearer token认证           | `Bearer your-api-key`                                                                                                                                                                                                                    |
| `Content-Type`  | string  | 是   | 请求内容类型               | `application/json`                                                                                                                                                                                                                       |
| `x-app-id`      | integer | 是   | 应用标识                   | 应用ID，用于标识调用来源。可选值：`1`（FlippedApp）、`2`（HibaeApp）、`3`（AccrushApp）、`4`（CharaBoard）、`5`（Caloriq）、`6`（Recigen）、`7`（Zapit）、`8`（Remka）、`9`（Roomco）、`10`（Talkos）、`11`（Vocas） |
| `x-platform-id` | integer | 是   | 平台标识                   | `1:IOS, 2:Android, 5:web`                                                                                                                                                                                                                |
| `x-trace-id`    | string  | 否   | 链路追踪ID，方便问题追踪   | `req_12345`..                                                                                                                                                                                                                            |
| `x-max-time`    | integer | 否   | 模型回复最大超时时间（秒） | `15`,`30`,`60`..                                                                                                                                                                                                                     |

## 请求结构体字段说明

| 字段                                           | 类型         | 必需 | 描述                                                                     |
| ---------------------------------------------- | ------------ | ---- | ------------------------------------------------------------------------ |
| model                                          | string       | 是   | 模型 ID 或推理终端点（Endpoint ID）                                      |
| prompt                                         | string       | 是   | 图像生成提示词（建议不超过600个英文词）                                  |
| content_filter                                 | bool         | 否   | 为false时，关闭内容审核进行生成                                          |
| image                                          | string/array | 否   | 输入图像的 Base64 编码或 URL，仅支持JPEG/PNG                             |
| size                                           | string       | 否   | 输出图像规格：1）分辨率类别（1K, 2K, 4K），2）像素尺寸（默认2048x2048） |
| seed                                           | integer      | 否   | 随机种子 [-1,2147483647]                                                 |
| sequential_image_generation                    | string       | 否   | 是否启用批量图像生成：`auto` 或 `disabled`                           |
| sequential_image_generation_options            | object       | 否   | 批量图像生成配置                                                         |
| sequential_image_generation_options.max_images | integer      | 否   | 最大生成图像数，默认 `15`                                              |
| stream                                         | boolean      | 否   | 是否启用流式输出，流式以SSE形式输出                                      |
| guidance_scale                                 | float        | 否   | 控制生成结果与prompt一致性 (1,10]                                        |
| response_format                                | string       | 否   | 输出格式：`url`或 `b64_json` ，默认 `url`                          |
| watermark                                      | boolean      | 否   | 是否添加水印，默认 `true`                                              |
| optimize_prompt_options                        | object       | 否   | 提示词优化配置                                                           |
| optimize_prompt_options.mode                   | string       | 否   | 提示词优化模式：`standard`或 `fast`,默认 `standard`                |

---

## 请求示例

### seedream-4.0: Text-to-Image

```JSON
{
    "model": "seedream-4-0-250828",
    "prompt": "Interstellar travel, a black hole, from which a nearly shattered vintage train bursts ",
    "sequential_image_generation": "disabled",
    "response_format": "url",
    "size": "2K",
    "stream": false,
    "watermark": true
}
```

### seedream-4.0: Image-to-Image

```JSON
{
    "model": "seedream-4-0-250828",
    "prompt": "Generate a close-up image of a dog lying on lush grass.",
    "image": "https://ark-doc.tos-ap-southeast-1.bytepluses.com/doc_image/seedream4_imageToimage.png",
    "sequential_image_generation": "disabled",
    "response_format": "url",
    "size": "2K",
    "stream": false,
    "watermark": true
}
```

### seedream-4.0: Multi-Image Blending

```JSON
{
    "model": "seedream-4-0-250828",
    "prompt": "Replace the clothing in image 1 with the outfit from image 2.",
    "image": ["https://ark-doc.tos-ap-southeast-1.bytepluses.com/doc_image/seedream4_imagesToimage_1.png", "https://ark-doc.tos-ap-southeast-1.bytepluses.com/doc_image/seedream4_imagesToimage_2.png"],
    "sequential_image_generation": "disabled",
    "size": "2K"
}
```

### seedream-4.0: Multi-Image-to-Batch-Image

```JSON
{
    "model": "seedream-4-0-250828",
    "prompt": "Generate 3 images of a girl and a cow plushie happily riding a roller coaster in an amusement park, depicting morning, noon, and night.",
    "image": ["https://ark-doc.tos-ap-southeast-1.bytepluses.com/doc_image/seedream4_imagesToimages_1.png", "https://ark-doc.tos-ap-southeast-1.bytepluses.com/doc_image/seedream4_imagesToimages_2.png"],
    "sequential_image_generation": "auto",
    "sequential_image_generation_options": {
        "max_images": 3
    },
    "size": "2K"
}
```

### seedream-4.0: Streaming Output

```JSON
{
    "model": "seedream-4-0-250828",
    "prompt": "Using this LOGO as a reference, create a visual design system for an outdoor sports brand named GREEN, including packaging bags, hats, paper boxes, wristbands, lanyards, etc. Main visual tone is green, with a fun, simple, and modern style.",
    "image": "https://ark-doc.tos-ap-southeast-1.bytepluses.com/doc_image/seedream4_imageToimage.png",
    "sequential_image_generation": "auto",
    "sequential_image_generation_options": {
        "max_images": 3
    },
    "size": "2K",
    "stream": true
}
```

### seedream-3.0-t2i

```JSON
{
    "model": "seedream-3-0-t2i-250415",
    "prompt": "Fisheye lens, the head of a cat, the image shows the effect that the facial features of the cat are distorted due to the shooting method."
}
```

### seededit-3.0-i2i

```JSON
{
    "model": "seededit-3-0-i2i-250628",
    "prompt": "Make the bubbles heart-shaped",
    "image": "https://ark-doc.tos-ap-southeast-1.bytepluses.com/doc_image/seedream4_imageToimage.png",
    "response_format": "url",
    "size": "adaptive",
    "seed": 21,
    "guidance_scale": 5.5,
    "watermark": true
}
```

## 响应格式

## 非流式响应结构体字段说明

| 字段                   | 类型    | 描述                                                     |
| ---------------------- | ------- | -------------------------------------------------------- |
| model                  | string  | 请求使用的模型ID                                         |
| created                | integer | 请求创建时间Unix时间戳                                   |
| data                   | array   | 输出图像信息列表或错误列表                               |
| data[].url             | string  | 生成图像下载链接（当 response_format=url 时返回）        |
| data[].b64_json        | string  | 图像内容Base64编码（当 response_format=b64_json 时返回） |
| data[].error           | object  | 单张图像错误信息                                         |
| data[].error.code      | string  | 错误码                                                   |
| data[].error.message   | string  | 错误描述                                                 |
| usage                  | object  | 请求资源使用信息                                         |
| usage.generated_images | integer | 成功生成图片数量                                         |
| usage.output_tokens    | integer | 模型输出token数                                          |
| usage.total_tokens     | integer | 本次请求总token数                                        |
| error                  | object  | 请求级别错误信息                                         |
| error.code             | string  | 错误码                                                   |
| error.message          | string  | 错误描述                                                 |

---

### 响应示例

```JSON
{
    "model": "seedream-4-0-250828",
    "created": 1757323224,
    "data": [
        {
            "url": "https://...",
            "size": "1760x2368"
        }
    ],
    "usage": {
        "generated_images": 1,
        "output_tokens": 16280,
        "total_tokens": 16280
    }
}
```

## 流式响应 (stream: true)

流式响应使用Server-Sent Events (SSE)格式

### SSE 事件类型总览

在 `stream = true` 时，服务器通过 **Server-Sent Events (SSE)** 实时推送三类事件：

| 事件类型                           | 描述                   |
| ---------------------------------- | ---------------------- |
| image_generation.partial_succeeded | 单张图像生成成功时触发 |
| image_generation.partial_failed    | 单张图像生成失败时触发 |
| image_generation.completed         | 所有图像生成完成时触发 |

### event: image_generation.partial_succeeded

| 字段名      | 类型    | 说明                                                                   |
| ----------- | ------- | ---------------------------------------------------------------------- |
| type        | string  | 固定值 `image_generation.partial_succeeded`                          |
| model       | string  | 模型 ID（格式：`<model_name>-<version>`）                            |
| created     | integer | 请求创建时间的 Unix 时间戳（秒）                                       |
| image_index | integer | 当前图像在本次请求中的索引号，从 0 开始自增（成功或失败事件均递增）    |
| url         | string  | 当前事件对应图像的下载链接（当 `response_format = url` 时返回）      |
| b64_json    | string  | 当前事件图像的 Base64 编码（当 `response_format = b64_json` 时返回） |
| size        | string  | 图像的宽高像素尺寸，格式如 `2048×2048`                              |

```JSON
{
  "type": "image_generation.partial_succeeded",
  "model": "seedream-4-0-250828",
  "created": 1589478378,
  "image_index": 0,
  "url": "https://...",
  "size": "2048×2048"
}
```

### event: image_generation.partial_failed

| 字段          | 类型    | 描述                                       |
| ------------- | ------- | ------------------------------------------ |
| type          | string  | 固定值 `image_generation.partial_failed` |
| model         | string  | 模型ID                                     |
| created       | integer | 创建时间                                   |
| image_index   | integer | 图像索引                                   |
| error         | object  | 错误信息对象                               |
| error.code    | string  | 错误码                                     |
| error.message | string  | 错误描述                                   |

```JSON
{
  "type": "image_generation.partial_failed",
  "model": "seedream-4-0-250828",
  "created": 1589478378,
  "image_index": 2,
  "error": {
      "code":"OutputImageSensitiveContentDetected"，
      "message":"The request failed because the output image may contain sensitive information."
  }
}
```

### event: image_generation.completed

| 字段                   | 类型    | 描述                                  |
| ---------------------- | ------- | ------------------------------------- |
| type                   | string  | 固定值 `image_generation.completed` |
| model                  | string  | 模型ID                                |
| created                | integer | 创建时间                              |
| usage                  | object  | 资源使用信息                          |
| usage.generated_images | integer | 成功生成的图像数                      |
| usage.output_tokens    | integer | 输出token数                           |
| usage.total_tokens     | integer | 总token数                             |

```JSON
{
  "type": "image_generation.completed",
  "model": "seedream-4-0-250828",
  "created": 1589478378,
  "usage": {
      "generated_images": 2,
      "output_tokens": xx,
      "total_tokens": xx,
  }
}
```

### error

| 字段          | 类型   | 描述         |
| ------------- | ------ | ------------ |
| error         | object | 错误信息对象 |
| error.code    | string | 错误码       |
| error.message | string | 错误描述     |

```JSON
"error": {
  "code":"BadRequest"，
  "message":"The request failed because it is missing one or multiple required parameters. Request ID: {id}"
}
```
