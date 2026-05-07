from __future__ import annotations

import asyncio
import json
import logging
from dataclasses import dataclass

from fastapi import BackgroundTasks, HTTPException, status

from relic_backend.db.models import SessionType
from relic_backend.db.repositories.catalog_repository import CatalogRepository
from relic_backend.db.repositories.session_repository import SessionRepository
from relic_backend.domain.relic_catalog import RelicProfile
from relic_backend.domain.schemas.session import (
    AddMemberResponse,
    CreateGroupSessionResponse,
    IdentifySessionResponse,
    InvitationRespondSuccess,
    MentionOptionsResponse,
    MentionRelicOption,
    MentionToolOption,
    MessageResponse,
    RelicDetailResponse,
    RelicInfo,
    RelicListResponse,
    SessionSummary,
)
from relic_backend.llm.client import CharaboardV1LLMClient, LLMClientError
from relic_backend.prompts.identify import build_identify_messages, identify_response_format
from relic_backend.prompts.single_chat import build_first_greeting_messages
from relic_backend.services.image_generation_service import ImageGenerationService

IDENTIFY_MAX_TOKENS = 102400
IDENTIFY_CONTINUATION_LIMIT = 1

logger = logging.getLogger(__name__)


@dataclass(slots=True, frozen=True)
class IdentifyResult:
    title: str
    subtitle: str
    epoch: str | None
    location: str | None
    extended_info: str
    info: str
    raw_json: str


class SessionService:
    def __init__(
        self,
        session_repo: SessionRepository,
        catalog_repo: CatalogRepository,
        llm_client: CharaboardV1LLMClient | None = None,
        identify_gpt_type: int | None = None,
        single_chat_gpt_type: int | None = None,
        image_service: ImageGenerationService | None = None,
        chat_service=None,  # ChatService instance for invitation handling
    ):
        self._session_repo = session_repo
        self._catalog_repo = catalog_repo
        self._llm_client = llm_client
        self._identify_gpt_type = identify_gpt_type
        self._single_chat_gpt_type = single_chat_gpt_type
        self._image_service = image_service
        self._chat_service = chat_service

    async def _generate_life_snapshot_background(
        self,
        relic_id: str,
        relic_name: str,
        identify_result: IdentifyResult,
    ) -> None:
        """后台任务：生成生活随拍图片

        Args:
            relic_id: 文物ID
            relic_name: 文物名称
            identify_result: 识别结果
        """
        if self._image_service is None:
            logger.warning("ImageGenerationService not configured, skip snapshot generation")
            return

        logger.info("开始后台生成生活随拍: relic_id=%s name=%s", relic_id, relic_name)

        # 构造 IdentifySessionResponse
        identify_response = IdentifySessionResponse(
            session_id="background_task",
            relic_info=RelicInfo(id=relic_id, name=relic_name, avatar=None),
            first_message="",
            identify_title=identify_result.title,
            identify_subtitle=identify_result.subtitle,
            identify_epoch=identify_result.epoch,
            identify_location=identify_result.location,
            identify_extended_info=identify_result.extended_info,
            identify_info=identify_result.info,
        )

        # 重试逻辑
        max_retries = 2
        for attempt in range(max_retries + 1):
            try:
                result = await self._image_service.generate_life_snapshot(identify_response)

                if result.success:
                    # 更新数据库
                    self._catalog_repo.update_life_snapshot_url(relic_id, result.image_url)
                    logger.info(
                        "生活随拍生成成功: relic_id=%s url=%s",
                        relic_id,
                        result.image_url,
                    )
                    return
                else:
                    # 检查是否应该重试
                    should_retry = result.error_code in ("LLM_ERROR", "IMAGE_API_ERROR")
                    if should_retry and attempt < max_retries:
                        logger.warning(
                            "生活随拍生成失败，重试中: relic_id=%s attempt=%d error=%s",
                            relic_id,
                            attempt + 1,
                            result.error_message,
                        )
                        await asyncio.sleep(5)
                        continue
                    else:
                        logger.error(
                            "生活随拍生成最终失败: relic_id=%s error=%s",
                            relic_id,
                            result.error_message,
                        )
                        return

            except Exception:
                logger.exception("生活随拍生成异常: relic_id=%s", relic_id)
                if attempt < max_retries:
                    await asyncio.sleep(5)
                    continue
                return

    def identify_and_create_session(
        self,
        *,
        device_id: str,
        image_base64: str,
        image_url: str | None = None,
        enable_search: bool = True,
        background_tasks: BackgroundTasks | None = None,
    ) -> IdentifySessionResponse:
        logger.info(
            "identify start: device_id=%s image_base64_len=%s has_image_url=%s",
            device_id,
            len(image_base64),
            bool(image_url),
        )
        identify_result = self._run_identify_node(
            image_base64=image_base64,
            image_url=image_url,
            enable_search=enable_search,
        )
        logger.info(
            "identify parsed: title=%s subtitle=%s epoch=%s location=%s extended_len=%s info_len=%s",
            identify_result.title,
            identify_result.subtitle,
            identify_result.epoch,
            identify_result.location,
            len(identify_result.extended_info),
            len(identify_result.info),
        )
        try:
            relic = self._catalog_repo.ensure_identify_relic_profile(
                title=identify_result.title,
            )
        except LookupError as exc:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail=f"Catalog is not configured: {exc}",
            ) from exc
        except ValueError as exc:
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail=f"Identify result is invalid: {exc}",
            ) from exc

        # 如果文物没有 life_snapshot_url，先设置占位符
        default_snapshot_url = "https://cdn.iher.ai/charaboard/012b4b95-b85d-4bee-90c7-37c752705f28.png"
        if not relic.life_snapshot_url:
            self._catalog_repo.update_life_snapshot_url(relic.relic_id, default_snapshot_url)
            # 重新获取 relic 以获得更新后的数据
            relic = self._catalog_repo.get_relic_profile(relic.relic_id)
            if relic is None:
                raise HTTPException(
                    status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                    detail="Failed to reload relic profile after setting placeholder",
                )
            logger.info("已设置占位符头像: relic_id=%s", relic.relic_id)

        existing_session = self._session_repo.find_single_session_by_device_and_relic(
            device_id=device_id,
            relic_id=relic.relic_id,
        )
        if existing_session is not None:
            logger.info(
                "identify reuse session: session_id=%s relic_id=%s device_id=%s",
                existing_session.session_id,
                relic.relic_id,
                device_id,
            )
            self._session_repo.update_identify_summary(
                session_id=existing_session.session_id,
                identify_title=identify_result.title,
                identify_subtitle=identify_result.subtitle,
                identify_epoch=identify_result.epoch,
                identify_location=identify_result.location,
                identify_extended_info=identify_result.extended_info,
                identify_info=identify_result.info,
                identify_raw_json=identify_result.raw_json,
            )
            first_message = self._find_first_relic_message(
                session_id=existing_session.session_id,
                relic_id=relic.relic_id,
                fallback=relic.first_message,
            )

            # 检查是否需要生成生活随拍（如果是默认头像或没有头像，都需要生成）
            default_snapshot_url = "https://cdn.iher.ai/charaboard/012b4b95-b85d-4bee-90c7-37c752705f28.png"
            needs_generation = (
                relic.life_snapshot_url is None
                or relic.life_snapshot_url == ""
                or relic.life_snapshot_url == default_snapshot_url
            )
            if background_tasks is not None and needs_generation:
                background_tasks.add_task(
                    self._generate_life_snapshot_background,
                    relic.relic_id,
                    relic.name,
                    identify_result,
                )
                logger.info("已提交生活随拍生成任务: relic_id=%s", relic.relic_id)

            return IdentifySessionResponse(
                session_id=existing_session.session_id,
                relic_info=RelicInfo(id=relic.relic_id, name=relic.name, avatar=self._get_avatar(relic)),
                first_message=first_message,
                identify_title=identify_result.title,
                identify_subtitle=identify_result.subtitle,
                identify_epoch=identify_result.epoch,
                identify_location=identify_result.location,
                identify_extended_info=identify_result.extended_info,
                identify_info=identify_result.info,
                life_snapshot_url=relic.life_snapshot_url,
            )

        chat_session = self._session_repo.create_single_session(
            device_id=device_id,
            relic_id=relic.relic_id,
            relic_name=relic.name,
            relic_avatar=self._get_avatar(relic),
            identify_title=identify_result.title,
            identify_subtitle=identify_result.subtitle,
            identify_epoch=identify_result.epoch,
            identify_location=identify_result.location,
            identify_extended_info=identify_result.extended_info,
            identify_info=identify_result.info,
            identify_raw_json=identify_result.raw_json,
        )
        logger.info(
            "identify created new session: session_id=%s relic_id=%s device_id=%s",
            chat_session.session_id,
            relic.relic_id,
            device_id,
        )

        self._session_repo.append_message(
            session_id=chat_session.session_id,
            sender_id="identify_model",
            sender_name="识别模型",
            content=identify_result.raw_json,
            message_type="identify_raw",
        )

        first_message = self._run_first_greeting_node(detect_result=identify_result.info, relic_id=relic.relic_id)
        logger.info(
            "identify first greeting generated: session_id=%s relic_id=%s content_len=%s",
            chat_session.session_id,
            relic.relic_id,
            len(first_message),
        )
        self._session_repo.append_message(
            session_id=chat_session.session_id,
            sender_id=relic.relic_id,
            sender_name=relic.name,
            content=first_message,
        )

        # 检查是否需要生成生活随拍（新创建的文物总是需要生成）
        if background_tasks is not None:
            background_tasks.add_task(
                self._generate_life_snapshot_background,
                relic.relic_id,
                relic.name,
                identify_result,
            )
            logger.info("已提交生活随拍生成任务: relic_id=%s", relic.relic_id)

        return IdentifySessionResponse(
            session_id=chat_session.session_id,
            relic_info=RelicInfo(id=relic.relic_id, name=relic.name, avatar=self._get_avatar(relic)),
            first_message=first_message,
            identify_title=identify_result.title,
            identify_subtitle=identify_result.subtitle,
            identify_epoch=identify_result.epoch,
            identify_location=identify_result.location,
            identify_extended_info=identify_result.extended_info,
            identify_info=identify_result.info,
            life_snapshot_url=relic.life_snapshot_url,
        )

    def create_group_session(
        self,
        device_id: str,
        relic_ids: list[str],
        topic: str,
        source_session_id: str | None = None,
    ) -> CreateGroupSessionResponse:
        normalized_relic_ids = self._normalize_relic_ids(relic_ids)
        normalized_topic = topic.strip()
        if not normalized_relic_ids:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="At least one relic_id is required",
            )
        if not normalized_topic:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Topic cannot be empty",
            )

        chat_session = self._session_repo.create_group_session(
            device_id=device_id,
            relic_ids=normalized_relic_ids,
            topic=normalized_topic,
            source_session_id=source_session_id,
        )
        members = []
        for relic_id in normalized_relic_ids:
            relic = self._get_relic_profile_or_404(relic_id)
            self._session_repo.add_member(
                session_id=chat_session.session_id,
                relic_id=relic.relic_id,
                relic_name=relic.name,
                relic_avatar=self._get_avatar(relic),
            )
            members.append(RelicInfo(id=relic.relic_id, name=relic.name, avatar=self._get_avatar(relic)))

        # 群聊创建后，触发调度器让文物主动说话
        if self._chat_service is not None and len(normalized_relic_ids) > 1:
            try:
                async def _consume_events():
                    events = []
                    async for event in self._chat_service.handle_group_created(
                        session_id=chat_session.session_id,
                        topic=normalized_topic,
                    ):
                        events.append(event)
                    return events

                events = asyncio.run(_consume_events())
                logger.info(
                    "create_group_session: triggered group_created events: session_id=%s event_count=%s",
                    chat_session.session_id,
                    len(events),
                )
            except Exception:
                logger.exception("handle_group_created failed: session_id=%s", chat_session.session_id)

        return CreateGroupSessionResponse(
            session_id=chat_session.session_id,
            topic=normalized_topic,
            members=members,
        )

    def create_manual_group_session(
        self,
        *,
        device_id: str,
        relic_ids: list[str],
        topic: str | None = None,
        source_session_id: str | None = None,
    ) -> CreateGroupSessionResponse:
        normalized_relic_ids = self._normalize_relic_ids(relic_ids)
        if len(normalized_relic_ids) < 1:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Manual group requires at least one relic_id",
            )

        resolved_topic = topic.strip() if isinstance(topic, str) else ""
        if not resolved_topic:
            resolved_topic = self._build_default_group_topic(normalized_relic_ids)

        return self.create_group_session(
            device_id=device_id,
            relic_ids=normalized_relic_ids,
            topic=resolved_topic,
            source_session_id=source_session_id,
        )

    def _get_avatar(self, relic: RelicProfile) -> str | None:
        """获取文物头像，优先使用 life_snapshot_url

        占位符 URL 视为有效头像（用于识别后异步生成前的占位）
        """
        if relic.life_snapshot_url:
            return relic.life_snapshot_url
        return relic.avatar if relic.avatar else None

    def list_relics(self, device_id: str) -> RelicListResponse:
        all_relics = [
            RelicInfo(id=relic.relic_id, name=relic.name, avatar=self._get_avatar(relic))
            for relic in self._catalog_repo.list_relic_profiles()
        ]

        sessions = self._session_repo.list_sessions(device_id=device_id)
        identified_ids: list[str] = []
        seen: set[str] = set()
        for chat_session in sessions:
            identify_title = (chat_session.identify_title or "").strip()
            if not identify_title or identify_title in seen:
                continue
            identified_ids.append(identify_title)
            seen.add(identify_title)

        identified_relics: list[RelicInfo] = []
        for relic_id in identified_ids:
            relic = self._catalog_repo.get_relic_profile(relic_id)
            if relic is None:
                continue
            identified_relics.append(RelicInfo(id=relic.relic_id, name=relic.name, avatar=self._get_avatar(relic)))

        return RelicListResponse(
            all_relics=all_relics,
            identified_relics=identified_relics,
        )

    def list_sessions(self, device_id: str) -> list[SessionSummary]:
        sessions = self._session_repo.list_sessions(device_id=device_id)
        payload: list[SessionSummary] = []
        for chat_session in sessions:
            members = self._session_repo.list_members(chat_session.session_id)
            relics = [
                RelicInfo(id=item.relic_id, name=item.relic_name, avatar=item.relic_avatar)
                for item in members
            ]
            last_message = self._session_repo.get_last_message(chat_session.session_id)
            payload.append(
                SessionSummary(
                    session_id=chat_session.session_id,
                    type=chat_session.session_type,
                    title=chat_session.title or "未命名会话",
                    last_message=last_message.content if last_message else None,
                    updated_at=chat_session.updated_at.isoformat(),
                    relics=relics,
                )
            )
        return payload

    def list_messages(self, session_id: str) -> list[MessageResponse]:
        chat_session = self._session_repo.get_session(session_id)
        if chat_session is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Session not found")

        messages = self._session_repo.list_messages(session_id)
        return [
            MessageResponse(
                message_id=message.message_id,
                sender_id=message.sender_id,
                sender_name=message.sender_name,
                content=message.content,
                message_type=message.message_type,
                created_at=message.created_at.isoformat(),
            )
            for message in messages
        ]

    def delete_session(self, session_id: str) -> None:
        deleted = self._session_repo.delete_session(session_id)
        if not deleted:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Session not found")

    def add_member(self, session_id: str, relic_id: str) -> AddMemberResponse:
        chat_session = self._session_repo.get_session(session_id)
        if chat_session is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Session not found")

        relic = self._get_relic_profile_or_404(relic_id)
        self._session_repo.add_member(
            session_id=session_id,
            relic_id=relic.relic_id,
            relic_name=relic.name,
            relic_avatar=self._get_avatar(relic),
        )
        self._session_repo.append_message(
            session_id=session_id,
            sender_id=relic.relic_id,
            sender_name=relic.name,
            content=f"{relic.name}加入群聊，向各位问好。",
            message_type="status",
        )
        members = self._session_repo.list_members(session_id)
        return AddMemberResponse(
            session_id=session_id,
            type=SessionType.GROUP.value,
            members=[RelicInfo(id=m.relic_id, name=m.relic_name, avatar=m.relic_avatar) for m in members],
        )

    def mention_options(self, session_id: str) -> MentionOptionsResponse:
        chat_session = self._session_repo.get_session(session_id)
        if chat_session is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Session not found")

        members = self._session_repo.list_members(session_id)
        relic_options = [
            MentionRelicOption(
                relic_id=member.relic_id,
                name=member.relic_name,
                avatar=member.relic_avatar,
                description="点击与之定向对话",
            )
            for member in members
        ]
        tool_options = [
            MentionToolOption(
                tool_id=tool.tool_id,
                name=tool.name,
                command=tool.command,
                description=tool.description,
                example=tool.example,
            )
            for tool in self._catalog_repo.list_tool_definitions()
        ]
        return MentionOptionsResponse(relics=relic_options, tools=tool_options)

    def get_relic_detail(self, relic_id: str, device_id: str) -> RelicDetailResponse:
        """获取文物详情

        Args:
            relic_id: 文物ID
            device_id: 设备ID

        Returns:
            文物详情响应
        """
        # 获取文物基本信息
        relic = self._get_relic_profile_or_404(relic_id)

        # 查找该设备与该文物的会话，获取识别信息
        session = self._session_repo.find_single_session_by_device_and_relic(
            device_id=device_id,
            relic_id=relic_id,
        )

        # 构建响应
        return RelicDetailResponse(
            relic_id=relic.relic_id,
            name=relic.name,
            avatar=self._get_avatar(relic),
            personality=relic.personality,
            topics=list(relic.topics),
            keywords=list(relic.keywords),
            life_snapshot_url=relic.life_snapshot_url,
            identify_title=session.identify_title if session else None,
            identify_subtitle=session.identify_subtitle if session else None,
            identify_epoch=session.identify_epoch if session else None,
            identify_location=session.identify_location if session else None,
            identify_extended_info=session.identify_extended_info if session else None,
            identify_info=session.identify_info if session else None,
        )

    def _parse_identify_json(self, content: str) -> IdentifyResult:
        json_str = content.strip()
        if json_str.startswith("```"):
            json_str = json_str.strip("`")
            if json_str.lower().startswith("json"):
                json_str = json_str[4:].strip()

        try:
            data = json.loads(json_str)
        except json.JSONDecodeError as exc:
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail=f"Identify model returned invalid JSON: {exc}",
            ) from exc

        if not isinstance(data, dict):
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail="Identify model JSON must be an object",
            )

        title = data.get("title")
        subtitle = data.get("subtitle")
        epoch = self._normalize_optional_text(data.get("epoch"))
        location = self._normalize_optional_text(data.get("location"))
        extended_info_raw = data.get("extended_info")
        legacy_info_raw = data.get("info")
        if not isinstance(title, str) or not title.strip():
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail="Identify model JSON missing valid title",
            )
        if not isinstance(subtitle, str) or not subtitle.strip():
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail="Identify model JSON missing valid subtitle",
            )

        if extended_info_raw is None and isinstance(legacy_info_raw, str):
            extended_info_raw = legacy_info_raw
        if not isinstance(extended_info_raw, str) or not extended_info_raw.strip():
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail="Identify model JSON missing valid extended_info",
            )

        extended_info = extended_info_raw.strip()
        info = self._build_identify_info_markdown(
            epoch=epoch,
            location=location,
            extended_info=extended_info,
        )

        normalized = {
            "title": title.strip(),
            "subtitle": subtitle.strip(),
            "epoch": epoch,
            "location": location,
            "extended_info": extended_info,
            "info": info,
        }
        logger.info(
            "identify json normalized: title=%s subtitle=%s epoch=%s location=%s extended_len=%s info_len=%s",
            normalized["title"],
            normalized["subtitle"],
            normalized["epoch"],
            normalized["location"],
            len(normalized["extended_info"]),
            len(normalized["info"]),
        )
        return IdentifyResult(
            title=normalized["title"],
            subtitle=normalized["subtitle"],
            epoch=normalized["epoch"],
            location=normalized["location"],
            extended_info=normalized["extended_info"],
            info=normalized["info"],
            raw_json=json.dumps(normalized, ensure_ascii=False),
        )

    def _run_identify_node(
        self,
        *,
        image_base64: str,
        image_url: str | None,
        enable_search: bool = True,
    ) -> IdentifyResult:
        if self._llm_client is None or self._identify_gpt_type is None:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Identify model is not configured",
            )
        messages = build_identify_messages(image_base64=image_base64, image_url=image_url)
        parts: list[str] = []
        continuation_count = 0
        try:
            while True:
                round_index = continuation_count + 1
                logger.info(
                    "identify llm request: round=%s gpt_type=%s max_tokens=%s",
                    round_index,
                    self._identify_gpt_type,
                    IDENTIFY_MAX_TOKENS,
                )
                result = self._llm_client.complete(
                    gpt_type=self._identify_gpt_type,
                    messages=messages,
                    temperature=1,
                    max_tokens=IDENTIFY_MAX_TOKENS,
                    response_format=identify_response_format(),
                    api_version="v2",
                    enable_search=enable_search,
                )
                content = result.content.strip()
                if not content:
                    raise HTTPException(
                        status_code=status.HTTP_502_BAD_GATEWAY,
                        detail="Identify model returned empty content",
                    )
                parts.append(content)

                finish_reason = self._extract_finish_reason(result.raw)
                logger.info(
                    "identify llm response: round=%s finish_reason=%s content_len=%s",
                    round_index,
                    finish_reason,
                    len(content),
                )
                if finish_reason != "length":
                    break
                if continuation_count >= IDENTIFY_CONTINUATION_LIMIT:
                    logger.warning(
                        "identify continuation limit reached: limit=%s",
                        IDENTIFY_CONTINUATION_LIMIT,
                    )
                    break

                continuation_count += 1
                messages = [
                    *messages,
                    {"role": "assistant", "content": content},
                    {
                        "role": "user",
                        "content": "你上次输出因长度被截断。请继续输出剩余 JSON 内容，不要重复已输出部分。",
                    },
                ]
        except LLMClientError as exc:
            logger.exception("identify llm request failed: %s", exc)
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail=f"Identify model request failed: {exc}",
            ) from exc

        raw_content = "\n".join(parts).strip()
        logger.info("identify raw content collected: parts=%s total_len=%s", len(parts), len(raw_content))
        return self._parse_identify_json(raw_content)

    def _run_first_greeting_node(self, *, detect_result: str, relic_id: str) -> str:
        relic = self._get_relic_profile_or_404(relic_id)
        if self._llm_client is None or self._single_chat_gpt_type is None:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Greeting model is not configured",
            )
        try:
            logger.info("greeting llm request: relic_id=%s gpt_type=%s", relic_id, self._single_chat_gpt_type)
            result = self._llm_client.complete(
                gpt_type=self._single_chat_gpt_type,
                messages=build_first_greeting_messages(detect_result=detect_result, profile=relic),
                temperature=0.7,
                max_tokens=10240,
            )
        except LLMClientError as exc:
            logger.exception("greeting llm request failed: relic_id=%s error=%s", relic_id, exc)
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail=f"Greeting model request failed: {exc}",
            ) from exc

        if not result.content.strip():
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail="Greeting model returned empty content",
            )
        logger.info("greeting llm response: relic_id=%s content_len=%s", relic_id, len(result.content.strip()))
        return result.content.strip()

    def _get_relic_profile_or_404(self, relic_id: str):
        relic = self._catalog_repo.get_relic_profile(relic_id)
        if relic is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Relic not found")
        return relic

    def _get_executor_relic_id(self, session_id: str, initiator_id: str | None) -> str:
        """获取执行结果归属的文物ID

        Args:
            session_id: 会话ID
            initiator_id: 发起者文物ID（如果有）

        Returns:
            执行者文物ID

        Raises:
            ValueError: session中没有成员
        """
        if initiator_id:
            return initiator_id

        # 默认返回session中的第一个文物
        members = self._session_repo.list_members(session_id)
        if not members:
            raise ValueError(f"Session {session_id} has no members")

        return members[0].relic_id

    def _find_first_relic_message(self, *, session_id: str, relic_id: str, fallback: str) -> str:
        messages = self._session_repo.list_messages(session_id)
        for message in messages:
            if message.sender_id == relic_id and message.message_type == "chat":
                return message.content
        return fallback

    @staticmethod
    def _normalize_relic_ids(relic_ids: list[str]) -> list[str]:
        normalized: list[str] = []
        seen: set[str] = set()
        for relic_id in relic_ids:
            candidate = relic_id.strip()
            if not candidate or candidate in seen:
                continue
            seen.add(candidate)
            normalized.append(candidate)
        return normalized

    def _build_default_group_topic(self, relic_ids: list[str]) -> str:
        names = [self._get_relic_profile_or_404(relic_id).name for relic_id in relic_ids]
        if len(names) == 2:
            return f"{names[0]}与{names[1]}对谈"
        if len(names) <= 3:
            return f"{'、'.join(names)}群聊"
        return f"{'、'.join(names[:3])}等{len(names)}件文物群聊"

    @staticmethod
    def _extract_finish_reason(raw: dict[str, object]) -> str | None:
        choices = raw.get("choices")
        if not isinstance(choices, list) or not choices:
            return None

        first = choices[0]
        if not isinstance(first, dict):
            return None

        finish_reason = first.get("finish_reason")
        if finish_reason is None:
            return None
        return str(finish_reason)

    @staticmethod
    def _normalize_optional_text(value: object) -> str | None:
        if value is None:
            return None
        normalized = str(value).strip()
        return normalized or None

    @staticmethod
    def _build_identify_info_markdown(
        *,
        epoch: str | None,
        location: str | None,
        extended_info: str,
    ) -> str:
        base_lines: list[str] = []
        if epoch:
            base_lines.append(f"- 所属时代: {epoch}")
        if location:
            base_lines.append(f"- 现藏地: {location}")

        if not base_lines:
            return extended_info.strip()

        return (
            "## 基础信息\n"
            + "\n".join(base_lines)
            + "\n\n## 扩展信息\n"
            + extended_info.strip()
        )

    def respond_to_invitation(
        self,
        session_id: str,
        invitation_id: str,
        action: str,
    ) -> InvitationRespondSuccess:
        """响应邀请

        Args:
            session_id: 会话ID
            invitation_id: 邀请ID
            action: 响应动作，accept 或 reject

        Returns:
            邀请响应结果
        """
        # 从 ChatService 获取邀请信息
        if self._chat_service is None:
            logger.error("respond_to_invitation: chat_service not configured")
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="邀请功能未配置",
            )

        pending = self._chat_service._pending_invitations.get(session_id)
        if pending is None or pending.get("invitation_id") != invitation_id:
            logger.warning(
                "respond_to_invitation: invitation not found: session_id=%s invitation_id=%s",
                session_id,
                invitation_id,
            )
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="邀请不存在或已过期",
            )

        invitation = pending.get("invitation")
        if invitation is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="邀请信息不存在",
            )

        inviter_name = invitation.inviter_name
        target_relic_name = invitation.target_relic_name

        # 清除待处理邀请
        self._chat_service._pending_invitations.pop(session_id, None)

        if action == "accept":
            # 接受邀请：查找或创建文物
            relic = self._catalog_repo.get_relic_profile(target_relic_name)
            if relic is None:
                # 文物不存在，需要生成
                logger.info("respond_to_invitation: relic not found, generating: %s", target_relic_name)
                relic = self._generate_relic_profile(target_relic_name)

            # 检查是否已在会话中
            members = self._session_repo.list_members(session_id)
            member_ids = [m.relic_id for m in members]
            if relic.relic_id not in member_ids:
                self._session_repo.add_member(
                    session_id=session_id,
                    relic_id=relic.relic_id,
                    relic_name=relic.name,
                    relic_avatar=self._get_avatar(relic),
                )
                self._session_repo.append_message(
                    session_id=session_id,
                    sender_id=relic.relic_id,
                    sender_name=relic.name,
                    content=f"{relic.name}加入群聊，向各位问好。",
                    message_type="status",
                )
                logger.info(
                    "respond_to_invitation: added member: session_id=%s relic_id=%s",
                    session_id,
                    relic.relic_id,
                )

            return InvitationRespondSuccess(
                success=True,
                action="accept",
                new_member={
                    "id": relic.relic_id,
                    "name": relic.name,
                    "avatar": self._get_avatar(relic),
                },
            )
        elif action == "reject":
            # 拒绝邀请：记录系统消息
            self._session_repo.append_message(
                session_id=session_id,
                sender_id="system",
                sender_name="系统",
                content=f"{inviter_name}邀请{target_relic_name}（已拒绝）",
                message_type="system",
            )
            logger.info(
                "respond_to_invitation: rejected: session_id=%s inviter=%s target=%s",
                session_id,
                inviter_name,
                target_relic_name,
            )
            return InvitationRespondSuccess(success=True, action="reject", new_member=None)
        else:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Invalid action: {action}",
            )

    def _generate_relic_profile(self, relic_name: str):
        """根据文物名称生成文物信息"""
        if self._llm_client is None or self._single_chat_gpt_type is None:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="LLM client not configured",
            )

        from relic_backend.prompts.identify import build_relic_profile_messages, identify_response_format

        messages = build_relic_profile_messages(relic_name)
        try:
            result = self._llm_client.complete(
                gpt_type=self._identify_gpt_type,
                messages=messages,
                temperature=1,
                max_tokens=10240,
                response_format=identify_response_format(),
            )
            # 去除可能的 markdown 代码块标记
            content = result.content.strip()
            if content.startswith("```json"):
                content = content[7:]
            if content.startswith("```"):
                content = content[3:]
            if content.endswith("```"):
                content = content[:-3]
            content = content.strip()
            data = json.loads(content)
        except Exception as exc:
            logger.error("respond_to_invitation: generate relic failed: %s", exc)
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail=f"生成文物信息失败: {exc}",
            ) from exc

        title = data.get("title", relic_name)

        # 保存到 catalog
        relic = self._catalog_repo.ensure_identify_relic_profile(title=title)

        logger.info("respond_to_invitation: generated relic: %s", relic.relic_id)
        return self._catalog_repo.get_relic_profile(relic.relic_id)

