from __future__ import annotations

from typing import Literal

from pydantic import BaseModel


class MentionPayload(BaseModel):
    type: Literal["relic", "tool"]
    target_id: str


class ChatPayload(BaseModel):
    content: str
    mentions: MentionPayload | None = None
    reply_to: str | None = None


class ToolCallPayload(BaseModel):
    tool_id: str
    params: dict[str, str | int | float | bool | None]


class C2SChatEvent(BaseModel):
    type: Literal["chat"]
    data: ChatPayload


class C2SToolCallEvent(BaseModel):
    type: Literal["tool_call"]
    data: ToolCallPayload


class ChatStreamData(BaseModel):
    message_id: str
    relic_id: str
    content_delta: str
    is_final: bool


class StatusEventData(BaseModel):
    event: str
    relic_id: str


class ToolResponseData(BaseModel):
    tool_id: str
    status: Literal["processing", "success", "error"]
    message: str | None = None
    result: dict[str, str] | None = None
