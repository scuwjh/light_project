"""图片生成服务模块

提供文物相关的图片生成功能，包括生活随拍等场景。
"""

from __future__ import annotations

import logging
from dataclasses import dataclass

import httpx

from relic_backend.domain.schemas.session import IdentifySessionResponse
from relic_backend.llm.client import CharaboardV1LLMClient, LLMClientError  # noqa: F401

logger = logging.getLogger(__name__)


class ImageGenerationError(RuntimeError):
    """图片生成失败时抛出的异常"""


@dataclass(slots=True, frozen=True)
class LifeSnapshotResult:
    """生活随拍生成结果"""

    success: bool
    image_url: str | None
    prompt_used: str | None
    error_message: str | None
    error_code: str | None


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
        self._http_client = httpx.AsyncClient(timeout=self._timeout)

    def _get_common_headers(self) -> dict[str, str]:
        """获取通用请求头"""
        return {
            "Authorization": f"Bearer {self._api_key}",
            "Content-Type": "application/json",
            "x-app-id": str(self._app_id),
            "x-platform-id": str(self._platform_id),
        }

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
            "结合{文物属性}的生活化场景，仅生成一段'生活随拍'提示词，多余内容不用。"
            "模拟自然散光下的斜侧平视视角，背景为虚化的现代展柜或古代案头，"
            "强调真实的光影折射与空气呼吸感，画面需呈现出'它就在这里'的真实生活记录感，8k分辨率。"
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

        try:
            response = await self._http_client.post(url, json=payload, headers=self._get_common_headers())
            response.raise_for_status()
            body = response.json()
        except httpx.HTTPStatusError as exc:
            logger.error("HTTP错误: status=%d, response=%s", exc.response.status_code, exc.response.text)
            raise ImageGenerationError(f"图片生成HTTP错误: {exc.response.status_code}") from exc
        except httpx.RequestError as exc:
            logger.error("请求错误: %s", exc)
            raise ImageGenerationError(f"图片生成请求错误: {exc}") from exc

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

    async def close(self) -> None:
        """关闭HTTP客户端"""
        await self._http_client.aclose()
