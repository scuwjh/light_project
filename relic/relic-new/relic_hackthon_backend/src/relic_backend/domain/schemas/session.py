from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


class RelicInfo(BaseModel):
    id: str
    name: str
    avatar: str | None = None


class IdentifySessionRequest(BaseModel):
    image_base64: str
    image_url: str | None = None
    enable_search: bool = True


class IdentifySessionResponse(BaseModel):
    session_id: str
    relic_info: RelicInfo
    first_message: str
    identify_title: str | None = None
    identify_subtitle: str | None = None
    identify_epoch: str | None = None
    identify_location: str | None = None
    identify_extended_info: str | None = None
    identify_info: str | None = None
    life_snapshot_url: str | None = None


class CreateGroupSessionRequest(BaseModel):
    relic_ids: list[str] = Field(min_length=1)
    topic: str
    source_session_id: str | None = None
    init_context: str | None = None


class CreateGroupSessionResponse(BaseModel):
    session_id: str
    topic: str
    members: list[RelicInfo]


class CreateManualGroupSessionRequest(BaseModel):
    relic_ids: list[str] = Field(min_length=1)
    topic: str | None = None
    source_session_id: str | None = None


class RelicListResponse(BaseModel):
    all_relics: list[RelicInfo]
    identified_relics: list[RelicInfo]


class SessionSummary(BaseModel):
    session_id: str
    type: str
    title: str
    last_message: str | None = None
    updated_at: str
    relics: list[RelicInfo]


class MessageResponse(BaseModel):
    message_id: str
    sender_id: str
    sender_name: str
    content: str
    message_type: str
    created_at: str


class AddMemberRequest(BaseModel):
    relic_id: str


class AddMemberResponse(BaseModel):
    session_id: str
    type: str
    members: list[RelicInfo]


class MentionRelicOption(BaseModel):
    relic_id: str
    name: str
    avatar: str | None = None
    description: str


class MentionToolOption(BaseModel):
    tool_id: str
    name: str
    command: str
    description: str
    example: str


class MentionOptionsResponse(BaseModel):
    relics: list[MentionRelicOption]
    tools: list[MentionToolOption]


class RelicDetailResponse(BaseModel):
    """文物详情响应"""
    relic_id: str
    name: str
    avatar: str | None = None
    personality: str
    topics: list[str]
    keywords: list[str]
    life_snapshot_url: str | None = None
    identify_title: str | None = None
    identify_subtitle: str | None = None
    identify_epoch: str | None = None
    identify_location: str | None = None
    identify_extended_info: str | None = None
    identify_info: str | None = None


class InvitationRespondRequest(BaseModel):
    """邀请响应请求"""
    action: Literal["accept", "reject"]


class InvitationRespondSuccess(BaseModel):
    """邀请响应成功"""
    success: bool
    action: str
    new_member: dict | None = None  # 仅 accept 时有值
