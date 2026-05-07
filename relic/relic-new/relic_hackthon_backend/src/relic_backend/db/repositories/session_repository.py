from __future__ import annotations

from collections.abc import Sequence
from datetime import datetime, timezone
from uuid import uuid4

from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from relic_backend.db.models import ChatMessage, ChatSession, SessionMember, SessionType


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class SessionRepository:
    def __init__(self, session_factory: sessionmaker[Session]):
        self._session_factory = session_factory

    def _new_session_id(self, prefix: str) -> str:
        return f"{prefix}_{uuid4().hex[:12]}"

    def _new_message_id(self) -> str:
        return f"msg_{uuid4().hex[:12]}"

    def create_single_session(
        self,
        device_id: str,
        relic_id: str,
        relic_name: str | None = None,
        relic_avatar: str | None = None,
        title: str | None = None,
        identify_title: str | None = None,
        identify_subtitle: str | None = None,
        identify_epoch: str | None = None,
        identify_location: str | None = None,
        identify_extended_info: str | None = None,
        identify_info: str | None = None,
        identify_raw_json: str | None = None,
    ) -> ChatSession:
        session_id = self._new_session_id("s")
        relic_display_name = relic_name or relic_id

        with self._session_factory() as db:
            chat_session = ChatSession(
                session_id=session_id,
                device_id=device_id,
                session_type=SessionType.SINGLE.value,
                title=title or f"与{relic_display_name}的对话",
                identify_title=identify_title,
                identify_subtitle=identify_subtitle,
                identify_epoch=identify_epoch,
                identify_location=identify_location,
                identify_extended_info=identify_extended_info,
                identify_info=identify_info,
                identify_raw_json=identify_raw_json,
                updated_at=_utcnow(),
            )
            db.add(chat_session)
            db.add(
                SessionMember(
                    session_id=session_id,
                    relic_id=relic_id,
                    relic_name=relic_display_name,
                    relic_avatar=relic_avatar,
                )
            )
            db.commit()
            return chat_session

    def find_single_session_by_device_and_relic(
        self,
        *,
        device_id: str,
        relic_id: str,
    ) -> ChatSession | None:
        with self._session_factory() as db:
            stmt = (
                select(ChatSession)
                .join(SessionMember, SessionMember.session_id == ChatSession.session_id)
                .where(ChatSession.device_id == device_id)
                .where(ChatSession.session_type == SessionType.SINGLE.value)
                .where(SessionMember.relic_id == relic_id)
                .order_by(ChatSession.updated_at.desc())
                .limit(1)
            )
            return db.scalar(stmt)

    def update_identify_summary(
        self,
        *,
        session_id: str,
        identify_title: str,
        identify_subtitle: str,
        identify_epoch: str | None,
        identify_location: str | None,
        identify_extended_info: str,
        identify_info: str,
        identify_raw_json: str,
    ) -> None:
        with self._session_factory() as db:
            chat_session = db.get(ChatSession, session_id)
            if chat_session is None:
                return
            chat_session.identify_title = identify_title
            chat_session.identify_subtitle = identify_subtitle
            chat_session.identify_epoch = identify_epoch
            chat_session.identify_location = identify_location
            chat_session.identify_extended_info = identify_extended_info
            chat_session.identify_info = identify_info
            chat_session.identify_raw_json = identify_raw_json
            chat_session.updated_at = _utcnow()
            db.commit()

    def create_group_session(
        self,
        device_id: str,
        relic_ids: Sequence[str],
        topic: str,
        source_session_id: str | None = None,
    ) -> ChatSession:
        session_id = self._new_session_id("g")
        with self._session_factory() as db:
            chat_session = ChatSession(
                session_id=session_id,
                device_id=device_id,
                session_type=SessionType.GROUP.value,
                title=topic,
                topic=topic,
                source_session_id=source_session_id,
                updated_at=_utcnow(),
            )
            db.add(chat_session)
            db.commit()
            return chat_session

    def get_session(self, session_id: str) -> ChatSession | None:
        with self._session_factory() as db:
            stmt = select(ChatSession).where(ChatSession.session_id == session_id)
            return db.scalar(stmt)

    def list_sessions(self, device_id: str) -> list[ChatSession]:
        with self._session_factory() as db:
            stmt = (
                select(ChatSession)
                .where(ChatSession.device_id == device_id)
                .order_by(ChatSession.updated_at.desc())
            )
            return list(db.scalars(stmt))

    def delete_session(self, session_id: str) -> bool:
        with self._session_factory() as db:
            chat_session = db.get(ChatSession, session_id)
            if chat_session is None:
                return False
            db.delete(chat_session)
            db.commit()
            return True

    def append_message(
        self,
        session_id: str,
        sender_id: str,
        sender_name: str,
        content: str,
        message_type: str = "chat",
        message_id: str | None = None,
    ) -> ChatMessage:
        with self._session_factory() as db:
            chat_session = db.get(ChatSession, session_id)
            if chat_session is None:
                raise ValueError(f"Session not found: {session_id}")

            message = ChatMessage(
                message_id=message_id or self._new_message_id(),
                session_id=session_id,
                sender_id=sender_id,
                sender_name=sender_name,
                content=content,
                message_type=message_type,
            )
            chat_session.updated_at = _utcnow()
            db.add(message)
            db.commit()
            return message

    def list_messages(self, session_id: str) -> list[ChatMessage]:
        with self._session_factory() as db:
            stmt = (
                select(ChatMessage)
                .where(ChatMessage.session_id == session_id)
                .order_by(ChatMessage.created_at.asc(), ChatMessage.id.asc())
            )
            return list(db.scalars(stmt))

    def get_last_message(self, session_id: str) -> ChatMessage | None:
        with self._session_factory() as db:
            stmt = (
                select(ChatMessage)
                .where(ChatMessage.session_id == session_id)
                .order_by(ChatMessage.created_at.desc(), ChatMessage.id.desc())
                .limit(1)
            )
            return db.scalar(stmt)

    def list_members(self, session_id: str) -> list[SessionMember]:
        with self._session_factory() as db:
            stmt = (
                select(SessionMember)
                .where(SessionMember.session_id == session_id)
                .order_by(SessionMember.id.asc())
            )
            return list(db.scalars(stmt))

    def add_member(
        self,
        session_id: str,
        relic_id: str,
        relic_name: str,
        relic_avatar: str | None = None,
    ) -> SessionMember:
        with self._session_factory() as db:
            chat_session = db.get(ChatSession, session_id)
            if chat_session is None:
                raise ValueError(f"Session not found: {session_id}")

            stmt = select(SessionMember).where(
                SessionMember.session_id == session_id,
                SessionMember.relic_id == relic_id,
            )
            existing_member = db.scalar(stmt)
            if existing_member is not None:
                return existing_member

            member = SessionMember(
                session_id=session_id,
                relic_id=relic_id,
                relic_name=relic_name,
                relic_avatar=relic_avatar,
            )
            db.add(member)
            chat_session.session_type = SessionType.GROUP.value
            chat_session.updated_at = _utcnow()
            db.commit()
            return member
