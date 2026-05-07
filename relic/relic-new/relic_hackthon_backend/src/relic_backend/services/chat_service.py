from __future__ import annotations

import logging
from collections.abc import AsyncGenerator, Generator, Sequence
from datetime import datetime, timezone
from uuid import uuid4

from relic_backend.agents.relic_agent import RelicAgent
from relic_backend.agents.relic_registry import RelicRegistry
from relic_backend.db.models import ChatMessage
from relic_backend.db.repositories.session_repository import SessionRepository
from relic_backend.llm.client import CharaboardV1LLMClient
from relic_backend.orchestrator.dispatcher import Dispatcher
from relic_backend.tools.tool_executor import ToolExecutionError, ToolExecutor

logger = logging.getLogger(__name__)


class ChatService:
    def __init__(
        self,
        session_repo: SessionRepository,
        dispatcher: Dispatcher,
        relic_registry: RelicRegistry,
        tool_executor: ToolExecutor,
        llm_client: CharaboardV1LLMClient | None = None,
        single_chat_gpt_type: int | None = None,
    ):
        self._session_repo = session_repo
        self._dispatcher = dispatcher
        self._relic_registry = relic_registry
        self._tool_executor = tool_executor
        self._llm_client = llm_client
        self._single_chat_gpt_type = single_chat_gpt_type
        self._continuous_turns: dict[str, int] = {}
        self._forced_speakers: dict[str, str] = {}
        self._pending_invitations: dict[str, dict] = {}

    async def handle_ws_event(
        self,
        session_id: str,
        event: dict[str, object],
    ) -> AsyncGenerator[dict[str, object], None]:
        event_type = event.get("type")
        data = event.get("data", {})
        logger.info(
            "ws event received: session_id=%s type=%s data_type=%s",
            session_id,
            event_type,
            type(data).__name__,
        )
        if not isinstance(data, dict):
            logger.warning("ws event invalid payload: session_id=%s type=%s", session_id, event_type)
            yield self._error_event("invalid_payload", "data 必须为对象")
            return

        if event_type == "chat":
            content = data.get("content")
            if not isinstance(content, str):
                logger.warning("ws chat invalid content: session_id=%s content_type=%s", session_id, type(content).__name__)
                yield self._error_event("invalid_content", "content 必须为字符串")
                return
            mentions = data.get("mentions")
            logger.info(
                "ws chat accepted: session_id=%s content_len=%s has_mentions=%s",
                session_id,
                len(content),
                isinstance(mentions, dict),
            )
            async for event in self.handle_chat(session_id=session_id, content=content, mentions=mentions):
                yield event
            return

        if event_type == "tool_call":
            tool_id = data.get("tool_id")
            params = data.get("params", {})
            if not isinstance(tool_id, str):
                logger.warning("ws tool_call invalid tool_id: session_id=%s", session_id)
                yield self._error_event("invalid_tool", "tool_id 缺失")
                return
            if not isinstance(params, dict):
                logger.warning("ws tool_call invalid params: session_id=%s params_type=%s", session_id, type(params).__name__)
                yield self._error_event("invalid_params", "params 必须为对象")
                return
            logger.info("ws tool_call accepted: session_id=%s tool_id=%s", session_id, tool_id)
            for event in self.handle_tool_call(session_id=session_id, tool_id=tool_id, params=params):
                yield event
            return

        logger.warning("ws unsupported event type: session_id=%s type=%s", session_id, event_type)
        yield self._error_event("unsupported_type", f"不支持的事件类型: {event_type}")

    async def handle_chat(
        self,
        session_id: str,
        content: str,
        mentions: dict[str, object] | None = None,
        is_user_message: bool = True,
    ) -> AsyncGenerator[dict[str, object], None]:
        """处理聊天消息

        Args:
            session_id: 会话ID
            content: 消息内容
            mentions: @ 提及信息
            is_user_message: 是否为用户消息（False表示自动继续对话）
        """
        chat_session = self._session_repo.get_session(session_id)
        if chat_session is None:
            logger.warning("handle_chat session not found: session_id=%s", session_id)
            yield self._error_event("session_not_found", "会话不存在")
            return

        logger.info(
            "handle_chat start: session_id=%s content_len=%s has_mentions=%s is_user=%s",
            session_id,
            len(content),
            isinstance(mentions, dict),
            is_user_message,
        )

        # 只有用户消息才保存到数据库
        if is_user_message:
            self._session_repo.append_message(
                session_id=session_id,
                sender_id="user",
                sender_name="user",
                content=content,
            )
            # 用户发送新消息，重置连续发言计数器和强制发言者
            self._continuous_turns[session_id] = 0
            self._forced_speakers.pop(session_id, None)
            logger.info("handle_chat reset continuous turns and forced speaker: session_id=%s", session_id)

        session_messages = self._session_repo.list_messages(session_id)
        members = self._session_repo.list_members(session_id)
        candidate_agents = [member.relic_id for member in members]
        profiles = [self._relic_registry.get_profile(relic_id) for relic_id in candidate_agents]

        forced_speaker_id = self._forced_speakers.get(session_id)
        decision = self._dispatcher.decide(
            event={"type": "chat", "data": {"content": content, "mentions": mentions}},
            context={
                "last_user_content": content,
                "candidate_agents": candidate_agents,
                "candidate_agents_metadata": self._build_candidate_metadata(candidate_agents),
                "recent_messages": self._build_recent_messages(session_messages),
                "continuous_agent_turns": self._continuous_turns.get(session_id, 0),
                "forced_speaker_id": forced_speaker_id,
            },
        )
        # 发送调度决策事件
        yield {
            "type": "dispatch_decision",
            "data": {
                "mode": decision.mode,
                "target_id": decision.target_id,
                "confidence": decision.confidence,
                "reason": decision.reason,
                "continuous_turns": self._continuous_turns.get(session_id, 0),
                "trigger": "user_message",
            },
        }
        logger.info(
            "handle_chat decision: session_id=%s mode=%s target_id=%s reason=%s",
            session_id,
            decision.mode,
            decision.target_id,
            decision.reason,
        )

        # 检查是否有邀请意图
        if decision.invitation:
            invitation_id = f"inv_{uuid4().hex[:12]}"
            self._pending_invitations[session_id] = {
                "invitation_id": invitation_id,
                "invitation": decision.invitation,
            }
            yield {
                "type": "invitation",
                "data": {
                    "invitation_id": invitation_id,
                    "inviter_id": decision.invitation.inviter_id,
                    "inviter_name": decision.invitation.inviter_name,
                    "target_relic_name": decision.invitation.target_relic_name,
                    "reason": decision.invitation.reason,
                },
            }
            logger.info(
                "handle_chat invitation detected: session_id=%s inviter=%s target=%s",
                session_id,
                decision.invitation.inviter_name,
                decision.invitation.target_relic_name,
            )
            # 邀请后停止对话，等待用户响应
            return

        if forced_speaker_id and decision.target_id == forced_speaker_id:
            self._forced_speakers.pop(session_id, None)

        if decision.mode == "tool":
            prompt = content.split(maxsplit=1)[1] if " " in content else content
            for event in self.handle_tool_call(
                session_id=session_id,
                tool_id=decision.target_id or "t_image_gen",
                params={"prompt": prompt},
            ):
                yield event
            return

        if decision.mode == "none":
            self._continuous_turns[session_id] = 0
            logger.info("handle_chat no reply: session_id=%s reset_continuous_turns=true", session_id)
            return

        target_id = decision.target_id or (candidate_agents[0] if candidate_agents else None)
        if target_id is None:
            logger.warning("handle_chat missing candidate: session_id=%s", session_id)
            yield self._error_event("candidate_missing", "当前会话没有可发言文物")
            return
        profile = self._relic_registry.get_profile(target_id)
        directed = bool(
            isinstance(mentions, dict)
            and mentions.get("type") == "relic"
            and mentions.get("target_id") == target_id
        )

        detect_result = self._extract_detect_result(session_messages)
        agent = RelicAgent(
            profile=profile,
            llm_client=self._llm_client,
            gpt_type=self._single_chat_gpt_type,
        )
        message_id = f"msg_{uuid4().hex[:12]}"
        created_at = datetime.now(timezone.utc).isoformat()

        yield {
            "type": "status_event",
            "data": {"event": "typing", "relic_id": target_id},
        }

        # 流式收集响应内容
        accumulated_content = ""
        async for chunk, is_final in agent.stream_respond(
            user_content=content,
            session_messages=session_messages,
            detect_result=detect_result,
            all_profiles=profiles,
            target_relic_id=target_id,
            directed=directed,
        ):
            accumulated_content += chunk
            yield {
                "type": "chat_stream",
                "data": {
                    "message_id": message_id,
                    "relic_id": target_id,
                    "content_delta": chunk,
                    "is_final": is_final,
                    "created_at": created_at,
                },
            }

        # 流结束后保存消息到数据库
        self._session_repo.append_message(
            session_id=session_id,
            sender_id=target_id,
            sender_name=agent.name,
            content=accumulated_content,
            message_id=message_id,
        )
        logger.info(
            "handle_chat reply appended: session_id=%s target_id=%s message_id=%s content_len=%s",
            session_id,
            target_id,
            message_id,
            len(accumulated_content),
        )

        forced_next = self._extract_forced_next_speaker(response=accumulated_content, members=members)
        if forced_next is not None:
            self._forced_speakers[session_id] = forced_next
            logger.info("handle_chat forced next speaker set: session_id=%s target_id=%s", session_id, forced_next)

        suggestion = self._build_suggestion_event(session_id=session_id, user_content=content)
        if suggestion is not None:
            logger.info("handle_chat suggestion emitted: session_id=%s", session_id)
            yield suggestion

        # 文物回复后，自动判断是否需要继续对话
        async for event in self._auto_continue_conversation(session_id=session_id, last_user_content=content):
            yield event

    def handle_tool_call(
        self,
        session_id: str,
        tool_id: str,
        params: dict[str, object],
    ) -> Generator[dict[str, object], None, None]:
        logger.info("tool_call start: session_id=%s tool_id=%s", session_id, tool_id)
        yield {
            "type": "tool_response",
            "data": {
                "tool_id": tool_id,
                "status": "processing",
                "message": "正在调色，请稍候...",
                "result": None,
            },
        }

        try:
            result = self._tool_executor.execute(tool_id=tool_id, params=params)
            prompt = str(params.get("prompt", ""))
            self._session_repo.append_message(
                session_id=session_id,
                sender_id=tool_id,
                sender_name="tool",
                content=prompt,
                message_type="tool_call",
            )
            yield {
                "type": "tool_response",
                "data": {
                    "tool_id": tool_id,
                    "status": "success",
                    "message": "工具调用成功",
                    "result": result,
                },
            }
            logger.info("tool_call success: session_id=%s tool_id=%s", session_id, tool_id)
        except ToolExecutionError as exc:
            logger.warning("tool_call failed: session_id=%s tool_id=%s error=%s", session_id, tool_id, exc)
            yield {
                "type": "tool_response",
                "data": {
                    "tool_id": tool_id,
                    "status": "error",
                    "message": str(exc),
                    "result": None,
                },
            }

    async def handle_group_created(
        self,
        session_id: str,
        topic: str,
    ) -> AsyncGenerator[dict[str, object], None]:
        """群聊创建后，触发文物主动说话

        Args:
            session_id: 会话ID
            topic: 群聊主题
        """
        members = self._session_repo.list_members(session_id)
        candidate_agents = [member.relic_id for member in members]

        if not candidate_agents:
            logger.warning("handle_group_created: no members in session %s", session_id)
            return

        profiles = [self._relic_registry.get_profile(relic_id) for relic_id in candidate_agents]

        # 调用 dispatcher 决定谁说话
        decision = self._dispatcher.decide(
            event={"type": "group_created", "data": {"topic": topic}},
            context={
                "candidate_agents": candidate_agents,
                "candidate_agents_metadata": self._build_candidate_metadata(candidate_agents),
                "recent_messages": [],
                "continuous_agent_turns": 0,
                "forced_speaker_id": None,
            },
        )

        if decision.mode != "agent" or not decision.target_id:
            logger.warning("handle_group_created: no agent selected")
            return

        target_id = decision.target_id
        profile = self._relic_registry.get_profile(target_id)

        agent = RelicAgent(
            profile=profile,
            llm_client=self._llm_client,
            gpt_type=self._single_chat_gpt_type,
        )

        message_id = f"msg_{uuid4().hex[:12]}"
        created_at = datetime.now(timezone.utc).isoformat()

        yield {
            "type": "status_event",
            "data": {"event": "typing", "relic_id": target_id},
        }

        # 流式收集响应内容
        accumulated_content = ""
        async for chunk, is_final in agent.stream_respond(
            user_content=f"大家好，我们刚建了一个关于「{topic}」的群聊",
            session_messages=[],
            detect_result="",
            all_profiles=profiles,
            target_relic_id=target_id,
            directed=False,
        ):
            accumulated_content += chunk
            yield {
                "type": "chat_stream",
                "data": {
                    "message_id": message_id,
                    "relic_id": target_id,
                    "content_delta": chunk,
                    "is_final": is_final,
                    "created_at": created_at,
                },
            }

        self._session_repo.append_message(
            session_id=session_id,
            sender_id=target_id,
            sender_name=agent.name,
            content=accumulated_content,
            message_id=message_id,
        )

        logger.info(
            "handle_group_created reply appended: session_id=%s target_id=%s",
            session_id,
            target_id,
        )

    async def handle_member_added(
        self,
        session_id: str,
        new_member_id: str,
    ) -> AsyncGenerator[dict[str, object], None]:
        """新成员加入群聊后，触发新成员主动发言

        Args:
            session_id: 会话ID
            new_member_id: 新加入成员的文物ID
        """
        session_messages = self._session_repo.list_messages(session_id)
        members = self._session_repo.list_members(session_id)
        candidate_agents = [member.relic_id for member in members]
        profiles = [self._relic_registry.get_profile(relic_id) for relic_id in candidate_agents]

        if new_member_id not in candidate_agents:
            logger.warning(
                "handle_member_added: new_member not in session: session_id=%s member_id=%s",
                session_id,
                new_member_id,
            )
            return

        profile = self._relic_registry.get_profile(new_member_id)
        agent = RelicAgent(
            profile=profile,
            llm_client=self._llm_client,
            gpt_type=self._single_chat_gpt_type,
        )

        message_id = f"msg_{uuid4().hex[:12]}"
        created_at = datetime.now(timezone.utc).isoformat()

        yield {
            "type": "status_event",
            "data": {"event": "typing", "relic_id": new_member_id},
        }

        # 流式收集响应内容
        detect_result = self._extract_detect_result(session_messages)
        accumulated_content = ""
        async for chunk, is_final in agent.stream_respond(
            user_content="刚才有人邀请我加入群聊",
            session_messages=session_messages,
            detect_result=detect_result,
            all_profiles=profiles,
            target_relic_id=new_member_id,
            directed=False,
        ):
            accumulated_content += chunk
            yield {
                "type": "chat_stream",
                "data": {
                    "message_id": message_id,
                    "relic_id": new_member_id,
                    "content_delta": chunk,
                    "is_final": is_final,
                    "created_at": created_at,
                },
            }

        self._session_repo.append_message(
            session_id=session_id,
            sender_id=new_member_id,
            sender_name=agent.name,
            content=accumulated_content,
            message_id=message_id,
        )

        logger.info(
            "handle_member_added reply appended: session_id=%s member_id=%s message_id=%s",
            session_id,
            new_member_id,
            message_id,
        )

        # 检查是否有新的强制发言者
        forced_next = self._extract_forced_next_speaker(response=accumulated_content, members=members)
        if forced_next is not None:
            self._forced_speakers[session_id] = forced_next
            logger.info(
                "handle_member_added forced next speaker set: session_id=%s target_id=%s",
                session_id,
                forced_next,
            )

        # 重置连续发言计数器，因为这是一个新的对话起点
        self._continuous_turns[session_id] = 0

        # 新成员发言后，自动判断是否需要继续对话
        async for event in self._auto_continue_conversation(
            session_id=session_id,
            last_user_content="刚才有人邀请我加入群聊",
        ):
            yield event

    async def _auto_continue_conversation(
        self,
        session_id: str,
        last_user_content: str,
    ) -> AsyncGenerator[dict[str, object], None]:
        """文物回复后自动判断是否需要继续对话

        Args:
            session_id: 会话ID
            last_user_content: 最后一条用户消息内容
        """
        session_messages = self._session_repo.list_messages(session_id)
        members = self._session_repo.list_members(session_id)
        candidate_agents = [member.relic_id for member in members]
        profiles = [self._relic_registry.get_profile(relic_id) for relic_id in candidate_agents]

        # 检查是否达到连续发言上限
        continuous_turns = self._continuous_turns.get(session_id, 0)
        if continuous_turns >= 3:  # 使用硬编码的上限，避免循环依赖
            logger.info(
                "auto_continue stop: session_id=%s continuous_turns=%s reached_limit=true",
                session_id,
                continuous_turns,
            )
            # 发送限制通知事件
            yield {
                "type": "dispatch_decision",
                "data": {
                    "mode": "none",
                    "target_id": None,
                    "confidence": 1.0,
                    "reason": f"达到连续发言上限({continuous_turns}次)",
                    "continuous_turns": continuous_turns,
                    "trigger": "auto_continue_limit",
                },
            }
            return

        # 获取强制发言者
        forced_speaker_id = self._forced_speakers.get(session_id)

        # 调用 dispatcher 判断是否需要继续
        decision = self._dispatcher.decide(
            event={"type": "auto_continue", "data": {}},
            context={
                "last_user_content": last_user_content,
                "candidate_agents": candidate_agents,
                "candidate_agents_metadata": self._build_candidate_metadata(candidate_agents),
                "recent_messages": self._build_recent_messages(session_messages),
                "continuous_agent_turns": continuous_turns,
                "forced_speaker_id": forced_speaker_id,
            },
        )

        # 发送调度决策事件
        yield {
            "type": "dispatch_decision",
            "data": {
                "mode": decision.mode,
                "target_id": decision.target_id,
                "confidence": decision.confidence,
                "reason": decision.reason,
                "continuous_turns": continuous_turns,
                "trigger": "auto_continue",
            },
        }

        logger.info(
            "auto_continue decision: session_id=%s mode=%s target_id=%s reason=%s",
            session_id,
            decision.mode,
            decision.target_id,
            decision.reason,
        )

        # 检查是否有邀请意图
        if decision.invitation:
            invitation_id = f"inv_{uuid4().hex[:12]}"
            self._pending_invitations[session_id] = {
                "invitation_id": invitation_id,
                "invitation": decision.invitation,
            }
            yield {
                "type": "invitation",
                "data": {
                    "invitation_id": invitation_id,
                    "inviter_id": decision.invitation.inviter_id,
                    "inviter_name": decision.invitation.inviter_name,
                    "target_relic_name": decision.invitation.target_relic_name,
                    "reason": decision.invitation.reason,
                },
            }
            logger.info(
                "auto_continue invitation detected: session_id=%s inviter=%s target=%s",
                session_id,
                decision.invitation.inviter_name,
                decision.invitation.target_relic_name,
            )
            # 邀请后停止对话，等待用户响应
            return

        # 如果判断不需要继续，重置计数器
        if decision.mode == "none":
            self._continuous_turns[session_id] = 0
            logger.info("auto_continue stop: session_id=%s reset_continuous_turns=true", session_id)
            return

        # 如果判断需要继续，让对应文物回复
        if decision.mode == "agent":
            target_id = decision.target_id or (candidate_agents[0] if candidate_agents else None)
            if target_id is None:
                logger.warning("auto_continue missing target: session_id=%s", session_id)
                return

            # 清除强制发言者标记（如果匹配）
            if forced_speaker_id and decision.target_id == forced_speaker_id:
                self._forced_speakers.pop(session_id, None)

            profile = self._relic_registry.get_profile(target_id)
            detect_result = self._extract_detect_result(session_messages)
            agent = RelicAgent(
                profile=profile,
                llm_client=self._llm_client,
                gpt_type=self._single_chat_gpt_type,
            )

            # 文物自动回复（不是针对用户消息，而是继续对话）
            message_id = f"msg_{uuid4().hex[:12]}"
            created_at = datetime.now(timezone.utc).isoformat()

            yield {
                "type": "status_event",
                "data": {"event": "typing", "relic_id": target_id},
            }

            # 流式收集响应内容
            accumulated_content = ""
            async for chunk, is_final in agent.stream_respond(
                user_content=last_user_content,
                session_messages=session_messages,
                detect_result=detect_result,
                all_profiles=profiles,
                target_relic_id=target_id,
                directed=False,
            ):
                accumulated_content += chunk
                yield {
                    "type": "chat_stream",
                    "data": {
                        "message_id": message_id,
                        "relic_id": target_id,
                        "content_delta": chunk,
                        "is_final": is_final,
                        "created_at": created_at,
                    },
                }

            self._session_repo.append_message(
                session_id=session_id,
                sender_id=target_id,
                sender_name=agent.name,
                content=accumulated_content,
                message_id=message_id,
            )
            logger.info(
                "auto_continue reply appended: session_id=%s target_id=%s message_id=%s content_len=%s",
                session_id,
                target_id,
                message_id,
                len(accumulated_content),
            )

            # 检查是否有新的强制发言者
            forced_next = self._extract_forced_next_speaker(response=accumulated_content, members=members)
            if forced_next is not None:
                self._forced_speakers[session_id] = forced_next
                logger.info("auto_continue forced next speaker set: session_id=%s target_id=%s", session_id, forced_next)

            # 更新连续发言计数
            self._continuous_turns[session_id] = self._continuous_turns.get(session_id, 0) + 1
            logger.info(
                "auto_continue continuous turns updated: session_id=%s turns=%s",
                session_id,
                self._continuous_turns[session_id],
            )

            # 递归调用，继续判断是否需要下一轮对话
            async for event in self._auto_continue_conversation(session_id=session_id, last_user_content=last_user_content):
                yield event

    @staticmethod
    def _stream_chunks(text: str, size: int = 6) -> list[str]:
        if not text:
            return [""]
        return [text[index : index + size] for index in range(0, len(text), size)]

    @staticmethod
    def _error_event(code: str, message: str) -> dict[str, object]:
        return {
            "type": "error",
            "data": {
                "code": code,
                "message": message,
            },
        }

    def _build_suggestion_event(self, session_id: str, user_content: str) -> dict[str, object] | None:
        if "工艺" not in user_content and "淬火" not in user_content:
            return None

        members = self._session_repo.list_members(session_id)
        member_ids = {member.relic_id for member in members}
        all_profiles = self._relic_registry.list_profiles()
        candidate = next(
            (
                profile
                for profile in all_profiles
                if profile.relic_id not in member_ids and any("工艺" in topic for topic in profile.topics)
            ),
            None,
        )
        if candidate is None:
            return None

        base_relic_id = members[0].relic_id if members else candidate.relic_id
        base_relic_name = members[0].relic_name if members else candidate.name
        return {
            "type": "suggestion",
            "data": {
                "suggest_type": "new_group",
                "topic": f"{base_relic_name}与{candidate.name}的工艺讨论",
                "relic_ids": [base_relic_id, candidate.relic_id],
                "reason": f"刚才提到了工艺，要不要让{candidate.name}也加入讨论？",
            },
        }

    def _build_candidate_metadata(self, candidate_agents: Sequence[str]) -> list[dict[str, object]]:
        payload: list[dict[str, object]] = []
        for relic_id in candidate_agents:
            profile = self._relic_registry.get_profile(relic_id)
            payload.append(
                {
                    "relic_id": profile.relic_id,
                    "name": profile.name,
                    "personality": profile.personality,
                    "topics": list(profile.topics),
                }
            )
        return payload

    @staticmethod
    def _build_recent_messages(session_messages: Sequence[ChatMessage], limit: int = 8) -> list[dict[str, str]]:
        payload: list[dict[str, str]] = []
        for item in list(session_messages)[-limit:]:
            if item.message_type not in {"chat", "status"}:
                continue
            sender = "User" if item.sender_id == "user" else item.sender_name
            payload.append({"sender": sender, "content": item.content})
        return payload

    @staticmethod
    def _extract_detect_result(session_messages: Sequence[ChatMessage]) -> str:
        for item in reversed(session_messages):
            if item.message_type == "identify_raw":
                return item.content
        return "未提供识别原文。"

    @staticmethod
    def _extract_forced_next_speaker(response: str, members: Sequence[object]) -> str | None:
        for member in members:
            name = getattr(member, "relic_name", "")
            relic_id = getattr(member, "relic_id", "")
            if name and f"@{name}" in response:
                return str(relic_id)
        return None
