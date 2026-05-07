# 生活随拍图片生成功能设计文档

**日期**: 2026-02-25
**功能**: 为文物Agent添加生活随拍图片生成能力

## 概述

为文物Agent系统添加图片生成功能，首个场景是"生活随拍"。该功能接收文物的识别信息，通过LLM生成文生图提示词，再调用图片生成API生成符合"生活化场景"风格的文物图片。

## 需求背景

- 文物Agent需要附加文创图片生成功能
- 生活随拍是第一个实现的场景，后续可扩展其他场景
- 需要封装为独立函数，便于接入其他业务逻辑

## 整体架构

### 模块位置
```
src/relic_backend/services/
├── image_generation_service.py  # 新增：图片生成服务
└── ...
```

### 核心类设计
```python
class ImageGenerationService:
    """图片生成服务，提供文物相关的各种图片生成功能"""

    def __init__(
        self,
        llm_client: CharaboardV1LLMClient,  # 复用现有LLM客户端
        api_key: str,                        # 图片API的key
        image_base_url: str,                 # 图片API地址
        app_id: int,
        platform_id: int,
        prompt_gpt_type: int,                # 生成提示词使用的模型类型
        timeout: float = 120.0
    )

    async def generate_life_snapshot(
        self,
        identify_response: IdentifySessionResponse
    ) -> LifeSnapshotResult
```

### 数据流
1. **输入**: `IdentifySessionResponse`（包含文物的完整识别信息）
2. **步骤1**: 从识别信息中提取属性，拼接成富文本描述
3. **步骤2**: 调用LLM（复用 `CharaboardV1LLMClient`）生成"生活随拍"提示词
4. **步骤3**: 调用NanoBanana API生成图片
5. **输出**: `LifeSnapshotResult`（包含成功/失败状态、图片URL、使用的提示词）

## 数据结构设计

### 结果对象
```python
@dataclass(slots=True)
class LifeSnapshotResult:
    """生活随拍生成结果"""
    success: bool                      # 是否成功
    image_url: str | None              # 生成的图片URL（成功时）
    prompt_used: str | None            # 使用的文生图提示词
    error_message: str | None          # 错误信息（失败时）
    error_code: str | None             # 错误码（失败时）
```

### 文物属性拼接
从 `IdentifySessionResponse` 提取以下字段拼接成富文本：
- `identify_title`: 标题/名称
- `identify_subtitle`: 副标题/别名
- `identify_epoch`: 朝代/年代
- `identify_location`: 地点
- `identify_info`: 基本信息
- `identify_extended_info`: 扩展信息

拼接格式：`"名称: xxx, 年代: xxx, 地点: xxx, 简介: xxx, 详情: xxx"`

## LLM提示词生成

### 配置
- **模型**: 使用配置中的 `prompt_gpt_type`（对应 gemini-3.0-pro）
- **Temperature**: 1.0
- **Max Tokens**: 8000

### System Prompt
```
结合{文物属性}的生活化场景，仅生成一段"生活随拍"提示词，多余内容不用。
模拟自然散光下的斜侧平视视角，背景为虚化的现代展柜或古代案头，
强调真实的光影折射与空气呼吸感，画面需呈现出"它就在这里"的真实生活记录感，8k分辨率。
```

### User Prompt
```
文物属性: {拼接好的文物描述}
```

### 错误处理
- 捕获 `LLMClientError`，转换为失败结果
- 如果生成的提示词为空，返回失败结果（错误码: `EMPTY_PROMPT`）

## 图片生成API调用

### NanoBanana API配置
- **接口**: `POST /v2/nanobanana/txt2Image`
- **模型**: `gemini-3-pro-image-preview`
- **比例**: 1:1
- **Temperature**: 1.0
- **生成数量**: 1张

### 请求格式
```json
{
  "model": "gemini-3-pro-image-preview",
  "contents": [
    {
      "role": "user",
      "parts": [{"text": "生成的提示词"}]
    }
  ],
  "generationConfig": {
    "responseModalities": ["TEXT", "IMAGE"],
    "imageConfig": {"aspectRatio": "1:1"},
    "temperature": 1.0,
    "n": 1
  }
}
```

### 请求头
- `Authorization`: Bearer {api_key}
- `Content-Type`: application/json
- `x-app-id`: {app_id}
- `x-platform-id`: {platform_id}

### 响应解析
从 `candidates[0].content.parts` 中查找包含 `inlineData` 的部分，提取 `data` 字段（服务端已将base64替换为S3的HTTPS URL）

### 错误处理
- 捕获 `httpx.HTTPError`，转换为失败结果（错误码: `IMAGE_API_ERROR`）
- 响应解析失败，返回失败结果（错误码: `PARSE_ERROR`）

## 主函数流程

```python
async def generate_life_snapshot(
    self,
    identify_response: IdentifySessionResponse
) -> LifeSnapshotResult:
    """
    生成文物的生活随拍图片

    流程:
    1. 从 IdentifySessionResponse 提取并拼接文物属性
    2. 调用 LLM 生成文生图提示词
    3. 调用 NanoBanana API 生成图片
    4. 返回结果（成功或失败）
    """
```

### 异常处理策略
所有异常都被捕获并转换为 `LifeSnapshotResult(success=False)`，包含：
- `LLMClientError`: LLM调用失败（错误码: `LLM_ERROR`）
- `httpx.HTTPError`: 图片API调用失败（错误码: `IMAGE_API_ERROR`）
- `Exception`: 其他未知错误（错误码: `UNKNOWN_ERROR`）

### 日志记录
- 每个关键步骤记录INFO日志（开始生成、提示词生成成功、图片生成成功）
- 错误情况记录ERROR日志，包含文物名称、错误类型等上下文信息

## 配置管理

### 依赖注入
- **LLM客户端**: 复用现有的 `CharaboardV1LLMClient`
- **图片API配置**: 从环境变量或配置文件读取
  - `CHARABOARD_IMAGE_API_KEY`
  - `CHARABOARD_IMAGE_BASE_URL` (默认: `https://api-image.charaboard.com`)

### 建议的配置扩展
在 `config.py` 中添加：
```python
@dataclass(frozen=True)
class AppSettings:
    # ... 现有字段 ...
    charaboard_image_api_key: str | None
    charaboard_image_base_url: str
    image_prompt_gpt_type: int  # 生成图片提示词的模型类型
```

## 使用示例

```python
# 初始化服务
image_service = ImageGenerationService(
    llm_client=llm_client,
    api_key=settings.charaboard_image_api_key,
    image_base_url=settings.charaboard_image_base_url,
    app_id=settings.charaboard_app_id,
    platform_id=settings.charaboard_platform_id,
    prompt_gpt_type=settings.image_prompt_gpt_type,
    timeout=120.0
)

# 异步调用
result = await image_service.generate_life_snapshot(identify_response)

if result.success:
    print(f"图片生成成功: {result.image_url}")
    print(f"使用的提示词: {result.prompt_used}")
else:
    print(f"生成失败: {result.error_message} (错误码: {result.error_code})")

# 同步调用（如果需要）
import asyncio
result = asyncio.run(image_service.generate_life_snapshot(identify_response))
```

## 扩展性考虑

### 未来功能扩展
该服务设计为可扩展架构，后续可添加：
- `generate_creative_product()`: 生成文创产品图片
- `generate_restoration()`: 生成文物复原图
- `generate_scene()`: 生成历史场景图

### 模型切换
通过构造函数参数可灵活切换：
- LLM模型（通过 `prompt_gpt_type`）
- 图片生成模型（通过修改 `model` 参数）
- 图片比例（通过修改 `aspectRatio`）

## 测试建议

### 单元测试
- Mock LLM客户端，测试提示词生成逻辑
- Mock HTTP客户端，测试图片API调用逻辑
- 测试各种错误场景的处理

### 集成测试
- 使用真实的识别数据测试完整流程
- 验证生成的图片URL可访问
- 测试超时场景

## 性能考虑

### 预期耗时
- LLM生成提示词: 2-5秒
- 图片生成: 30-90秒
- 总计: 约35-95秒

### 优化建议
- 设置合理的超时时间（默认120秒）
- 考虑在WebSocket场景中发送进度更新
- 后续可考虑使用NanoBanana的异步接口进一步优化用户体验

## 安全性考虑

- API Key通过环境变量管理，不硬编码
- 所有HTTP请求使用HTTPS
- 输入验证：确保 `IdentifySessionResponse` 字段不为恶意内容
- 错误信息不暴露敏感的内部实现细节
