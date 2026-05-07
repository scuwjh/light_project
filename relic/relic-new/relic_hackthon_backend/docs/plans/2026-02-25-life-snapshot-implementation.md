# 生活随拍图片生成功能实施计划

> **For Claude:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task.

**Goal:** 实现文物生活随拍图片生成服务，接收文物识别信息，通过LLM生成提示词后调用图片API生成图片

**Architecture:** 创建 `ImageGenerationService` 异步服务类，复用现有 `CharaboardV1LLMClient` 生成提示词，使用 httpx 异步客户端调用 NanoBanana API 生成图片，所有错误转换为结果对象返回

**Tech Stack:** Python 3.11+, httpx (异步HTTP), dataclasses, 现有 LLM 客户端

---

## Task 1: 扩展配置支持图片生成API

**Files:**
- Modify: `src/relic_backend/config.py:8-19`

**Step 1: 添加图片API配置字段**

在 `AppSettings` dataclass 中添加新字段：

```python
@dataclass(frozen=True)
class AppSettings:
    charaboard_base_url: str
    charaboard_api_key: str | None
    charaboard_app_id: int
    charaboard_platform_id: int
    charaboard_quality: str | None
    charaboard_max_time: int | None
    charaboard_timeout_seconds: float
    identify_gpt_type: int
    single_chat_gpt_type: int
    stage_manager_gpt_type: int
    # 新增：图片生成相关配置
    charaboard_image_api_key: str | None
    charaboard_image_base_url: str
    image_prompt_gpt_type: int
```

**Step 2: 更新配置加载函数**

修改 `load_settings()` 函数：

```python
def load_settings() -> AppSettings:
    return AppSettings(
        charaboard_base_url=os.getenv("CHARABOARD_BASE_URL", "https://api-chat.charaboard.com"),
        charaboard_api_key=os.getenv("CHARABOARD_API_KEY"),
        charaboard_app_id=_read_int("CHARABOARD_APP_ID", 4),
        charaboard_platform_id=_read_int("CHARABOARD_PLATFORM_ID", 5),
        charaboard_quality=os.getenv("CHARABOARD_QUALITY", "speed"),
        charaboard_max_time=_read_optional_int("CHARABOARD_MAX_TIME"),
        charaboard_timeout_seconds=_read_float("CHARABOARD_TIMEOUT_SECONDS", 120.0),
        identify_gpt_type=_read_int("LLM_IDENTIFY_GPT_TYPE", 8114),
        single_chat_gpt_type=_read_int("LLM_SINGLE_CHAT_GPT_TYPE", 8602),
        stage_manager_gpt_type=_read_int("LLM_STAGE_MANAGER_GPT_TYPE", 8602),
        charaboard_image_api_key=os.getenv("CHARABOARD_IMAGE_API_KEY"),
        charaboard_image_base_url=os.getenv(
            "CHARABOARD_IMAGE_BASE_URL", "https://api-image.charaboard.com"
        ),
        image_prompt_gpt_type=_read_int("IMAGE_PROMPT_GPT_TYPE", 8602),
    )
```

**Step 3: 运行静态检查**

```bash
cd /data/shi/repos/relic_hackthon_backend
poetry run ruff check src/relic_backend/config.py
```

Expected: 无错误

**Step 4: Commit**

```bash
git add src/relic_backend/config.py
git commit -m "feat(config): 添加图片生成API配置字段"
```

---

## Task 2: 创建图片生成服务模块骨架

**Files:**
- Create: `src/relic_backend/services/image_generation_service.py`

**Step 1: 创建服务文件并添加导入和异常类**

```python
"""图片生成服务模块

提供文物相关的图片生成功能，包括生活随拍等场景。
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Any

import httpx

from relic_backend.domain.schemas.session import IdentifySessionResponse
from relic_backend.llm.client import CharaboardV1LLMClient, LLMClientError

logger = logging.getLogger(__name__)


class ImageGenerationError(RuntimeError):
    """图片生成失败时抛出的异常"""
```

**Step 2: 添加结果数据类**

```python
@dataclass(slots=True)
class LifeSnapshotResult:
    """生活随拍生成结果"""

    success: bool
    image_url: str | None
    prompt_used: str | None
    error_message: str | None
    error_code: str | None
```

**Step 3: 创建服务类骨架**

```python
class ImageGenerationService:
    """图片生成服务类"""

    def __init__(
        self,
        *,
        llm_client: CharaboardV1LLMClient,
        api_key: str,
        image_base_url: str = "https://api-image.charaboard.com",
        app_id: int = 4,
        platform_id: int = 5,
        prompt_gpt_type: int = 8602,
        timeout: float = 120.0,
    ):
        self._llm_client = llm_client
        self._api_key = api_key
        self._image_base_url = image_base_url.rstrip("/")
        self._app_id = app_id
        self._platform_id = platform_id
        self._prompt_gpt_type = prompt_gpt_type
        self._timeout = timeout

    def _get_common_headers(self) -> dict[str, str]:
        """获取通用请求头"""
        return {
            "Authorization": f"Bearer {self._api_key}",
            "Content-Type": "application/json",
            "x-app-id": str(self._app_id),
            "x-platform-id": str(self._platform_id),
        }
```

**Step 4: 运行静态检查**

```bash
poetry run ruff check src/relic_backend/services/image_generation_service.py
```

Expected: 无错误

**Step 5: Commit**

```bash
git add src/relic_backend/services/image_generation_service.py
git commit -m "feat(image): 创建图片生成服务模块骨架"
```

---

## Task 3: 实现文物属性拼接逻辑

**Files:**
- Modify: `src/relic_backend/services/image_generation_service.py`

**Step 1: 添加文物描述拼接方法**

在 `ImageGenerationService` 类中添加：

```python
    def _build_relic_description(self, identify_response: IdentifySessionResponse) -> str:
        """
        将文物识别信息拼接成富文本描述

        Args:
            identify_response: 文物识别响应

        Returns:
            拼接后的文物描述文本
        """
        parts = []

        if identify_response.identify_title:
            parts.append(f"名称: {identify_response.identify_title}")

        if identify_response.identify_subtitle:
            parts.append(f"别名: {identify_response.identify_subtitle}")

        if identify_response.identify_epoch:
            parts.append(f"年代: {identify_response.identify_epoch}")

        if identify_response.identify_location:
            parts.append(f"地点: {identify_response.identify_location}")

        if identify_response.identify_info:
            parts.append(f"简介: {identify_response.identify_info}")

        if identify_response.identify_extended_info:
            parts.append(f"详情: {identify_response.identify_extended_info}")

        return ", ".join(parts)
```

**Step 2: 运行静态检查**

```bash
poetry run ruff check src/relic_backend/services/image_generation_service.py
```

Expected: 无错误

**Step 3: Commit**

```bash
git add src/relic_backend/services/image_generation_service.py
git commit -m "feat(image): 实现文物属性拼接逻辑"
```

---

## Task 4: 实现LLM提示词生成

**Files:**
- Modify: `src/relic_backend/services/image_generation_service.py`

**Step 1: 添加提示词生成方法**

在 `ImageGenerationService` 类中添加：

```python
    def _generate_life_snapshot_prompt(self, relic_description: str) -> str:
        """
        使用LLM生成生活随拍的文生图提示词

        Args:
            relic_description: 拼接好的文物属性描述

        Returns:
            生成的文生图提示词

        Raises:
            LLMClientError: LLM调用失败
            ImageGenerationError: 生成的提示词为空
        """
        system_prompt = (
            "结合{文物属性}的生活化场景，仅生成一段"生活随拍"提示词，多余内容不用。"
            "模拟自然散光下的斜侧平视视角，背景为虚化的现代展柜或古代案头，"
            "强调真实的光影折射与空气呼吸感，画面需呈现出"它就在这里"的真实生活记录感，8k分辨率。"
        )

        user_content = f"文物属性: {relic_description}"

        logger.info("开始生成生活随拍提示词: description_len=%d", len(relic_description))

        result = self._llm_client.complete(
            gpt_type=self._prompt_gpt_type,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_content},
            ],
            temperature=1.0,
            max_tokens=8000,
        )

        prompt = result.content.strip()

        if not prompt:
            logger.error("生成的提示词为空")
            raise ImageGenerationError("生成的提示词为空")

        logger.info("提示词生成成功: prompt_len=%d", len(prompt))
        return prompt
```

**Step 2: 运行静态检查**

```bash
poetry run ruff check src/relic_backend/services/image_generation_service.py
```

Expected: 无错误

**Step 3: Commit**

```bash
git add src/relic_backend/services/image_generation_service.py
git commit -m "feat(image): 实现LLM提示词生成逻辑"
```

---

## Task 5: 实现NanoBanana图片生成API调用

**Files:**
- Modify: `src/relic_backend/services/image_generation_service.py`

**Step 1: 添加图片生成方法**

在 `ImageGenerationService` 类中添加：

```python
    async def _generate_image_with_nanobanana(self, prompt: str) -> str:
        """
        使用 NanoBanana API 生成图片

        Args:
            prompt: 文生图提示词

        Returns:
            生成的图片URL

        Raises:
            httpx.HTTPError: HTTP请求失败
            ImageGenerationError: 响应解析失败
        """
        payload = {
            "model": "gemini-3-pro-image-preview",
            "contents": [{"role": "user", "parts": [{"text": prompt}]}],
            "generationConfig": {
                "responseModalities": ["TEXT", "IMAGE"],
                "imageConfig": {"aspectRatio": "1:1"},
                "temperature": 1.0,
                "n": 1,
            },
        }

        url = f"{self._image_base_url}/v2/nanobanana/txt2Image"
        logger.info("开始生成图片: prompt_len=%d url=%s", len(prompt), url)

        async with httpx.AsyncClient(timeout=self._timeout) as client:
            response = await client.post(url, json=payload, headers=self._get_common_headers())
            response.raise_for_status()
            body = response.json()

        # 解析响应获取图片URL
        try:
            candidates = body.get("candidates", [])
            if not candidates:
                raise ImageGenerationError("图片生成响应缺少candidates字段")

            content = candidates[0].get("content", {})
            parts = content.get("parts", [])

            # 查找包含图片的part
            image_url = None
            for part in parts:
                inline_data = part.get("inlineData")
                if inline_data and isinstance(inline_data, dict):
                    # 服务端会将base64替换为S3的HTTPS URL
                    data = inline_data.get("data")
                    if data and isinstance(data, str) and data.startswith("https://"):
                        image_url = data
                        break

            if not image_url:
                raise ImageGenerationError("响应中未找到有效的图片URL")

            logger.info("图片生成成功: url=%s", image_url)
            return image_url

        except (KeyError, IndexError, AttributeError) as exc:
            logger.exception("解析图片生成响应失败")
            raise ImageGenerationError(f"解析图片生成响应失败: {exc}") from exc
```

**Step 2: 运行静态检查**

```bash
poetry run ruff check src/relic_backend/services/image_generation_service.py
```

Expected: 无错误

**Step 3: Commit**

```bash
git add src/relic_backend/services/image_generation_service.py
git commit -m "feat(image): 实现NanoBanana图片生成API调用"
```

---

## Task 6: 实现主函数generate_life_snapshot

**Files:**
- Modify: `src/relic_backend/services/image_generation_service.py`

**Step 1: 添加主函数**

在 `ImageGenerationService` 类中添加：

```python
    async def generate_life_snapshot(
        self, identify_response: IdentifySessionResponse
    ) -> LifeSnapshotResult:
        """
        生成文物的生活随拍图片

        工作流程:
        1. 从 IdentifySessionResponse 提取并拼接文物属性
        2. 调用 LLM 生成文生图提示词
        3. 调用 NanoBanana API 生成图片
        4. 返回结果（成功或失败）

        Args:
            identify_response: 文物识别响应

        Returns:
            LifeSnapshotResult: 包含成功/失败状态、图片URL和提示词
        """
        relic_name = identify_response.relic_info.name
        logger.info("开始生成生活随拍: relic=%s", relic_name)

        try:
            # 步骤1: 拼接文物描述
            relic_description = self._build_relic_description(identify_response)

            # 步骤2: 生成提示词
            prompt = self._generate_life_snapshot_prompt(relic_description)

            # 步骤3: 生成图片
            image_url = await self._generate_image_with_nanobanana(prompt)

            logger.info("生活随拍生成完成: relic=%s url=%s", relic_name, image_url)
            return LifeSnapshotResult(
                success=True,
                image_url=image_url,
                prompt_used=prompt,
                error_message=None,
                error_code=None,
            )

        except LLMClientError as exc:
            logger.exception("LLM调用失败: relic=%s", relic_name)
            return LifeSnapshotResult(
                success=False,
                image_url=None,
                prompt_used=None,
                error_message=f"LLM调用失败: {exc}",
                error_code="LLM_ERROR",
            )

        except httpx.HTTPError as exc:
            logger.exception("图片生成API调用失败: relic=%s", relic_name)
            return LifeSnapshotResult(
                success=False,
                image_url=None,
                prompt_used=None,
                error_message=f"图片生成API调用失败: {exc}",
                error_code="IMAGE_API_ERROR",
            )

        except ImageGenerationError as exc:
            logger.exception("图片生成过程错误: relic=%s", relic_name)
            return LifeSnapshotResult(
                success=False,
                image_url=None,
                prompt_used=None,
                error_message=str(exc),
                error_code="GENERATION_ERROR",
            )

        except Exception as exc:
            logger.exception("未知错误: relic=%s", relic_name)
            return LifeSnapshotResult(
                success=False,
                image_url=None,
                prompt_used=None,
                error_message=f"未知错误: {exc}",
                error_code="UNKNOWN_ERROR",
            )
```

**Step 2: 运行静态检查**

```bash
poetry run ruff check src/relic_backend/services/image_generation_service.py
```

Expected: 无错误

**Step 3: Commit**

```bash
git add src/relic_backend/services/image_generation_service.py
git commit -m "feat(image): 实现生活随拍主函数及完整错误处理"
```

---

## Task 7: 更新服务模块导出

**Files:**
- Modify: `src/relic_backend/services/__init__.py`

**Step 1: 添加导出**

在文件中添加：

```python
from relic_backend.services.image_generation_service import (
    ImageGenerationService,
    LifeSnapshotResult,
)

__all__ = [
    "ImageGenerationService",
    "LifeSnapshotResult",
]
```

**Step 2: 运行静态检查**

```bash
poetry run ruff check src/relic_backend/services/__init__.py
```

Expected: 无错误

**Step 3: Commit**

```bash
git add src/relic_backend/services/__init__.py
git commit -m "feat(image): 导出图片生成服务类"
```

---

## Task 8: 最终验证和文档

**Step 1: 运行完整静态检查**

```bash
poetry run ruff check src/relic_backend/
```

Expected: 无错误或仅有可忽略的警告

**Step 2: 验证导入**

创建临时测试脚本验证导入：

```bash
python3 -c "from relic_backend.services import ImageGenerationService, LifeSnapshotResult; print('Import successful')"
```

Expected: "Import successful"

**Step 3: 更新.env.example（如果存在）**

如果项目根目录有 `.env.example` 文件，添加新的环境变量示例：

```bash
# 图片生成API配置
CHARABOARD_IMAGE_API_KEY=your_image_api_key_here
CHARABOARD_IMAGE_BASE_URL=https://api-image.charaboard.com
IMAGE_PROMPT_GPT_TYPE=8602
```

**Step 4: 最终提交**

```bash
git add .
git commit -m "docs: 更新环境变量示例文档"
```

---

## 使用示例

完成后，可以这样使用该服务：

```python
from relic_backend.config import load_settings
from relic_backend.llm.client import CharaboardV1LLMClient
from relic_backend.services import ImageGenerationService
from relic_backend.domain.schemas.session import IdentifySessionResponse

# 加载配置
settings = load_settings()

# 创建LLM客户端
llm_client = CharaboardV1LLMClient(
    api_key=settings.charaboard_api_key,
    base_url=settings.charaboard_base_url,
    app_id=settings.charaboard_app_id,
    platform_id=settings.charaboard_platform_id,
    quality=settings.charaboard_quality,
    max_time=settings.charaboard_max_time,
    timeout=settings.charaboard_timeout_seconds,
)

# 创建图片生成服务
image_service = ImageGenerationService(
    llm_client=llm_client,
    api_key=settings.charaboard_image_api_key,
    image_base_url=settings.charaboard_image_base_url,
    app_id=settings.charaboard_app_id,
    platform_id=settings.charaboard_platform_id,
    prompt_gpt_type=settings.image_prompt_gpt_type,
    timeout=120.0,
)

# 异步调用
result = await image_service.generate_life_snapshot(identify_response)

if result.success:
    print(f"图片URL: {result.image_url}")
else:
    print(f"失败: {result.error_message}")
```

---

## 注意事项

1. **环境变量**: 确保在 `.env` 文件中配置 `CHARABOARD_IMAGE_API_KEY`
2. **超时设置**: 图片生成可能需要30-90秒，确保超时时间足够
3. **异步上下文**: `generate_life_snapshot` 是异步函数，必须在异步上下文中调用
4. **错误处理**: 所有错误都转换为结果对象，不会抛出异常
5. **日志**: 关键步骤都有日志记录，便于调试

---

## 后续扩展

完成基础功能后，可以考虑：

1. 添加单元测试（Mock LLM和HTTP客户端）
2. 添加集成测试（使用真实API）
3. 实现其他图片生成场景（文创产品、文物复原等）
4. 添加图片生成进度回调机制
5. 支持批量生成
