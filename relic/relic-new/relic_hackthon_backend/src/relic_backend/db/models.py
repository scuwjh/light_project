from __future__ import annotations

from datetime import datetime, timezone
from enum import StrEnum

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from relic_backend.db.base import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class SessionType(StrEnum):
    SINGLE = "single"
    GROUP = "group"


class ChatSession(Base):
    __tablename__ = "chat_sessions"

    session_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    device_id: Mapped[str] = mapped_column(String(128), index=True)
    session_type: Mapped[str] = mapped_column(String(16), default=SessionType.SINGLE.value)
    title: Mapped[str | None] = mapped_column(String(255), nullable=True)
    topic: Mapped[str | None] = mapped_column(String(255), nullable=True)
    source_session_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    # 文物识别结果字段
    identify_title: Mapped[str | None] = mapped_column(String(255), nullable=True)
    identify_subtitle: Mapped[str | None] = mapped_column(String(255), nullable=True)
    identify_epoch: Mapped[str | None] = mapped_column(String(255), nullable=True)
    identify_location: Mapped[str | None] = mapped_column(String(255), nullable=True)
    identify_extended_info: Mapped[str | None] = mapped_column(Text, nullable=True)
    identify_info: Mapped[str | None] = mapped_column(Text, nullable=True)
    identify_raw_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)

    members: Mapped[list[SessionMember]] = relationship(
        "SessionMember",
        back_populates="session",
        cascade="all, delete-orphan",
    )
    messages: Mapped[list[ChatMessage]] = relationship(
        "ChatMessage",
        back_populates="session",
        cascade="all, delete-orphan",
    )


class SessionMember(Base):
    __tablename__ = "session_members"
    __table_args__ = (UniqueConstraint("session_id", "relic_id", name="uq_session_member"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    session_id: Mapped[str] = mapped_column(
        String(64),
        ForeignKey("chat_sessions.session_id", ondelete="CASCADE"),
        index=True,
    )
    relic_id: Mapped[str] = mapped_column(String(64), index=True)
    relic_name: Mapped[str] = mapped_column(String(255))
    relic_avatar: Mapped[str | None] = mapped_column(String(512), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    session: Mapped[ChatSession] = relationship("ChatSession", back_populates="members")


class ChatMessage(Base):
    __tablename__ = "chat_messages"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    message_id: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    session_id: Mapped[str] = mapped_column(
        String(64),
        ForeignKey("chat_sessions.session_id", ondelete="CASCADE"),
        index=True,
    )
    sender_id: Mapped[str] = mapped_column(String(64), index=True)
    sender_name: Mapped[str] = mapped_column(String(255))
    content: Mapped[str] = mapped_column(Text)
    message_type: Mapped[str] = mapped_column(String(32), default="chat")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)

    session: Mapped[ChatSession] = relationship("ChatSession", back_populates="messages")


class RelicProfileRecord(Base):
    __tablename__ = "relic_profiles"

    relic_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    name: Mapped[str] = mapped_column(String(255))
    avatar: Mapped[str | None] = mapped_column(String(512), nullable=True)
    first_message: Mapped[str] = mapped_column(Text)
    personality: Mapped[str] = mapped_column(Text)
    topics_json: Mapped[str] = mapped_column(Text, default="[]")
    keywords_json: Mapped[str] = mapped_column(Text, default="[]")
    is_unknown: Mapped[bool] = mapped_column(Boolean, default=False, index=True)
    life_snapshot_url: Mapped[str | None] = mapped_column(String(512), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)


class ToolDefinitionRecord(Base):
    __tablename__ = "tool_definitions"

    tool_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    name: Mapped[str] = mapped_column(String(255))
    command: Mapped[str] = mapped_column(String(64))
    description: Mapped[str] = mapped_column(Text)
    example: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)
