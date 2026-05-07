from __future__ import annotations

import logging
from collections.abc import AsyncGenerator, Sequence

from relic_backend.db.models import ChatMessage
from relic_backend.domain.relic_catalog import RelicProfile
from relic_backend.llm.client import CharaboardV1LLMClient, LLMClientError
from relic_backend.prompts.single_chat import build_single_chat_messages

logger = logging.getLogger(__name__)


class RelicAgent:
    def __init__(
        self,
        profile: RelicProfile,
        llm_client: CharaboardV1LLMClient | None = None,
        gpt_type: int | None = None,
    ):
        self._profile = profile
        self._llm_client = llm_client
        self._gpt_type = gpt_type

    @property
    def relic_id(self) -> str:
        return self._profile.relic_id

    @property
    def name(self) -> str:
        return self._profile.name

    def respond(
        self,
        *,
        user_content: str,
        session_messages: Sequence[ChatMessage],
        detect_result: str,
        all_profiles: Sequence[RelicProfile],
        target_relic_id: str,
        directed: bool,
    ) -> str:
        if self._llm_client is not None and self._gpt_type is not None:
            messages = build_single_chat_messages(
                profile=self._profile,
                detect_result=detect_result,
                session_messages=session_messages,
                all_profiles=all_profiles,
                target_relic_id=target_relic_id,
                directed=directed,
            )
            try:
                result = self._llm_client.complete(
                    gpt_type=self._gpt_type,
                    messages=messages,
                    temperature=0.7,
                    max_tokens=10240,
                )
                if result.content.strip():
                    return result.content.strip()
            except LLMClientError:
                # Keep local fallback for offline or temporary gateway failures.
                pass

        if "你好" in user_content or "您好" in user_content:
            return f"我是{self._profile.name}，很高兴与你对话。"
        if "工艺" in user_content or "淬火" in user_content:
            return f"谈到工艺，我最擅长的是{self._profile.topics[0]}相关的见闻。"
        if "你是谁" in user_content or "介绍" in user_content:
            return f"我乃{self._profile.name}，性格{self._profile.personality}。"
        if "邀请" in user_content or "拉进群" in user_content or "加入" in user_content:
            return "好主意！让我们邀请更多文物朋友一起聊聊，这样话题会更有趣。"
        if "可以" in user_content and ("吗" in user_content or "么" in user_content):
            return f"当然可以！{self._profile.name}很乐意继续这个话题。"
        if any(word in user_content for word in ["谢谢", "感谢", "多谢"]):
            return f"不客气！{self._profile.name}很高兴能与你分享这些。"
        if any(word in user_content for word in ["继续", "接着", "然后呢"]):
            return f"好的，让我继续讲述{self._profile.name}的故事..."
        return f"{self._profile.name}在此，关于「{user_content}」我愿继续讲述。"

    async def stream_respond(
        self,
        *,
        user_content: str,
        session_messages: Sequence[ChatMessage],
        detect_result: str,
        all_profiles: Sequence[RelicProfile],
        target_relic_id: str,
        directed: bool,
    ) -> AsyncGenerator[tuple[str, bool], None]:
        """流式生成回复

        Yields:
            (content_chunk, is_final): 内容片段和是否为最后一个片段
        """
        if self._llm_client is not None and self._gpt_type is not None:
            messages = build_single_chat_messages(
                profile=self._profile,
                detect_result=detect_result,
                session_messages=session_messages,
                all_profiles=all_profiles,
                target_relic_id=target_relic_id,
                directed=directed,
            )
            try:
                async for chunk, is_final in self._llm_client.stream_complete(
                    gpt_type=self._gpt_type,
                    messages=messages,
                    temperature=0.7,
                    max_tokens=10240,
                ):
                    if chunk:
                        yield chunk, is_final
                    if is_final:
                        return
            except LLMClientError:
                # Keep local fallback for offline or temporary gateway failures.
                logger.info("LLM stream failed, using fallback response")

        # Fallback: 直接返回完整响应（分段 yield）
        if "你好" in user_content or "您好" in user_content:
            content = f"我是{self._profile.name}，很高兴与你对话。"
        elif "工艺" in user_content or "淬火" in user_content:
            content = f"谈到工艺，我最擅长的是{self._profile.topics[0]}相关的见闻。"
        elif "你是谁" in user_content or "介绍" in user_content:
            content = f"我乃{self._profile.name}，性格{self._profile.personality}。"
        elif "邀请" in user_content or "拉进群" in user_content or "加入" in user_content:
            content = "好主意！让我们邀请更多文物朋友一起聊聊，这样话题会更有趣。"
        elif "可以" in user_content and ("吗" in user_content or "么" in user_content):
            content = f"当然可以！{self._profile.name}很乐意继续这个话题。"
        elif any(word in user_content for word in ["谢谢", "感谢", "多谢"]):
            content = f"不客气！{self._profile.name}很高兴能与你分享这些。"
        elif any(word in user_content for word in ["继续", "接着", "然后呢"]):
            content = f"好的，让我继续讲述{self._profile.name}的故事..."
        else:
            content = f"{self._profile.name}在此，API调用有点问题，关于「{user_content}」我愿继续讲述。"

        # 分段 yield 模拟流式
        for i in range(0, len(content), 6):
            yield content[i : i + 6], i + 6 >= len(content)
