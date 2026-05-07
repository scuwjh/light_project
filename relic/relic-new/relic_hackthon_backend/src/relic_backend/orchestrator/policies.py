from __future__ import annotations

import os
from dataclasses import dataclass
from typing import Optional

MAX_CONTINUOUS_AGENT_TURNS = int(os.getenv("AUTO_TURN_MAX_STEPS", "3"))
WAR_KEYWORDS = {"战争", "战场", "吴越", "冲突", "宿敌"}
CRAFT_KEYWORDS = {"工艺", "淬火", "铸造", "青铜"}


@dataclass
class InvitationIntent:
    """邀请意图"""
    inviter_id: str  # 邀请者文物ID
    inviter_name: str  # 邀请者名称
    target_relic_name: str  # 被邀请文物名称
    reason: str  # 邀请理由


@dataclass(slots=True, frozen=True)
class AdditionalFeatureRequest:
    """附加功能请求意图"""

    feature_id: str  # 功能ID，如 "life_snapshot"
    feature_name: str  # 功能名称，如 "生成打卡照"
    initiator_id: str | None  # 发起者文物ID（如果有）
    initiator_name: str | None  # 发起者名称
    params: dict[str, object]  # 调度器识别的参数
    reason: str  # 为什么要调用这个功能


@dataclass(slots=True)
class Decision:
    mode: str
    target_id: str | None
    confidence: float
    reason: str
    invitation: Optional[InvitationIntent] = None
    additional_feature_request: Optional[AdditionalFeatureRequest] = None

    @classmethod
    def agent(
        cls,
        target_id: str,
        confidence: float,
        reason: str,
        invitation: Optional[InvitationIntent] = None,
        additional_feature_request: Optional[AdditionalFeatureRequest] = None,
    ) -> "Decision":
        return cls(
            mode="agent",
            target_id=target_id,
            confidence=confidence,
            reason=reason,
            invitation=invitation,
            additional_feature_request=additional_feature_request,
        )

    @classmethod
    def tool(cls, target_id: str, confidence: float, reason: str) -> "Decision":
        return cls(mode="tool", target_id=target_id, confidence=confidence, reason=reason)

    @classmethod
    def none(cls, confidence: float, reason: str) -> "Decision":
        return cls(mode="none", target_id=None, confidence=confidence, reason=reason)
