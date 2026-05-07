from __future__ import annotations

import logging

from relic_backend.llm.client import CharaboardV1LLMClient, LLMClientError
from relic_backend.orchestrator.additional_features import ADDITIONAL_FEATURES
from relic_backend.orchestrator.policies import (
    InvitationIntent,
    MAX_CONTINUOUS_AGENT_TURNS,
    Decision,
    AdditionalFeatureRequest,
)
from relic_backend.prompts.stage_manager import (
    build_stage_manager_messages,
    parse_stage_manager_json,
    stage_manager_response_format,
)

logger = logging.getLogger(__name__)


class NextSpeakerPredictor:
    def __init__(
        self,
        llm_client: CharaboardV1LLMClient | None = None,
        gpt_type: int | None = None,
    ):
        self._llm_client = llm_client
        self._gpt_type = gpt_type

    def predict(self, context: dict[str, object]) -> Decision:
        continuous_agent_turns = int(context.get("continuous_agent_turns", 0))
        if continuous_agent_turns >= MAX_CONTINUOUS_AGENT_TURNS:
            logger.info(
                "predictor stop by continuous limit: turns=%s limit=%s",
                continuous_agent_turns,
                MAX_CONTINUOUS_AGENT_TURNS,
            )
            return Decision.none(confidence=0.1, reason="连续发言次数过高，停止接话")

        raw_candidates = context.get("candidate_agents", [])
        candidates = [str(item) for item in raw_candidates]
        if not candidates:
            logger.info("predictor stop: no candidate agents")
            return Decision.none(confidence=0.0, reason="当前会话没有候选文物")

        forced_speaker_id = context.get("forced_speaker_id")
        if isinstance(forced_speaker_id, str) and forced_speaker_id in candidates:
            logger.info("predictor forced speaker hit: target_id=%s", forced_speaker_id)
            return Decision.agent(forced_speaker_id, confidence=1.0, reason="规则命中：刚被@的文物优先")

        llm_decision = self._predict_by_stage_manager(context=context, candidates=candidates)
        if llm_decision is not None:
            logger.info(
                "predictor stage manager decision: mode=%s target_id=%s reason=%s",
                llm_decision.mode,
                llm_decision.target_id,
                llm_decision.reason,
            )
            return llm_decision

        rule_decision = self._predict_by_rules(context=context, candidates=candidates)
        logger.info(
            "predictor rule decision: mode=%s target_id=%s reason=%s",
            rule_decision.mode,
            rule_decision.target_id,
            rule_decision.reason,
        )
        return rule_decision

    def _predict_by_stage_manager(
        self,
        *,
        context: dict[str, object],
        candidates: list[str],
    ) -> Decision | None:
        if self._llm_client is None or self._gpt_type is None:
            logger.info("predictor stage manager disabled: missing llm_client or gpt_type")
            return None

        metadata = context.get("candidate_agents_metadata", [])
        recent_messages = context.get("recent_messages", [])
        if not isinstance(metadata, list) or not isinstance(recent_messages, list):
            logger.warning(
                "predictor stage manager context invalid: metadata_type=%s recent_type=%s",
                type(metadata).__name__,
                type(recent_messages).__name__,
            )
            return None

        messages = build_stage_manager_messages(
            candidate_agents_metadata=[item for item in metadata if isinstance(item, dict)],
            recent_messages=[item for item in recent_messages if isinstance(item, dict)],
        )

        try:
            logger.info(
                "predictor stage manager request: candidates=%s recent_messages=%s",
                len(candidates),
                len(recent_messages),
            )
            result = self._llm_client.complete(
                gpt_type=self._gpt_type,
                messages=messages,
                temperature=1,
                max_tokens=4096,
                response_format=stage_manager_response_format(),
            )
            payload = parse_stage_manager_json(result.content)
        except LLMClientError as exc:
            logger.warning("predictor stage manager request failed: %s", exc)
            return None
        except (ValueError, TypeError) as exc:
            logger.warning("predictor stage manager parse failed: %s", exc)
            return None

        if not isinstance(payload, dict):
            logger.warning("predictor stage manager payload is not object: payload_type=%s", type(payload).__name__)
            return None

        should_continue = payload.get("should_continue")
        if not isinstance(should_continue, bool):
            logger.warning(
                "predictor stage manager payload missing should_continue: payload_keys=%s",
                list(payload.keys()),
            )
            return Decision.none(confidence=0.0, reason="模型返回缺少 should_continue")

        if not should_continue:
            reason = str(payload.get("reason", "模型判断无需继续接话"))
            logger.info("predictor stage manager stop: reason=%s", reason)
            return Decision.none(confidence=0.1, reason=reason)

        next_speaker = payload.get("next_speaker_id")
        next_speaker_id = str(next_speaker)
        if next_speaker_id not in candidates:
            logger.warning(
                "predictor stage manager invalid target: next_speaker_id=%s candidates=%s",
                next_speaker_id,
                candidates,
            )
            return Decision.none(confidence=0.0, reason="模型返回了无效候选")

        reason = str(payload.get("reason", "模型判断该文物最适合接话"))
        logger.info(
            "predictor stage manager choose target: next_speaker_id=%s reason=%s",
            next_speaker_id,
            reason,
        )

        # 解析邀请意图
        invitation = None
        invitation_data = payload.get("invitation")
        if isinstance(invitation_data, dict):
            inviter_name = invitation_data.get("inviter_name")
            target_relic_name = invitation_data.get("target_relic_name")
            invite_reason = invitation_data.get("reason")
            if inviter_name and target_relic_name and invite_reason:
                # 从 context 获取 inviter_id
                inviter_id = None
                metadata = context.get("candidate_agents_metadata", [])
                for item in metadata:
                    if isinstance(item, dict) and item.get("name") == inviter_name:
                        inviter_id = item.get("relic_id")
                        break
                invitation = InvitationIntent(
                    inviter_id=inviter_id or "",
                    inviter_name=inviter_name,
                    target_relic_name=target_relic_name,
                    reason=invite_reason,
                )
                logger.info(
                    "predictor stage manager invitation detected: inviter=%s target=%s reason=%s",
                    inviter_name,
                    target_relic_name,
                    invite_reason,
                )

        # 解析附加功能请求意图
        additional_feature_request = None
        feature_request_data = payload.get("additional_feature_request")
        if isinstance(feature_request_data, dict):
            feature_id = feature_request_data.get("feature_id")
            if isinstance(feature_id, str) and feature_id in ADDITIONAL_FEATURES:
                feature_def = ADDITIONAL_FEATURES[feature_id]
                initiator_name = feature_request_data.get("initiator_name")
                request_reason = feature_request_data.get("reason", "")
                request_params = feature_request_data.get("params", {})

                # 从 context 获取 initiator_id
                initiator_id = None
                if isinstance(initiator_name, str):
                    metadata = context.get("candidate_agents_metadata", [])
                    for item in metadata:
                        if isinstance(item, dict) and item.get("name") == initiator_name:
                            initiator_id = item.get("relic_id")
                            break

                additional_feature_request = AdditionalFeatureRequest(
                    feature_id=feature_id,
                    feature_name=feature_def.name,
                    initiator_id=initiator_id,
                    initiator_name=initiator_name,
                    params=request_params if isinstance(request_params, dict) else {},
                    reason=str(request_reason),
                )
                logger.info(
                    "predictor stage manager additional feature detected: feature_id=%s initiator=%s reason=%s",
                    feature_id,
                    initiator_name,
                    request_reason,
                )

        return Decision.agent(
            next_speaker_id,
            confidence=0.9,
            reason=reason,
            invitation=invitation,
            additional_feature_request=additional_feature_request,
        )

    def _predict_by_rules(self, *, context: dict[str, object], candidates: list[str]) -> Decision:

        return Decision.agent(candidates[0], confidence=0.55, reason="默认首位候选")

def _build_metadata_map(context: dict[str, object]) -> dict[str, dict[str, object]]:
    raw_metadata = context.get("candidate_agents_metadata", [])
    if not isinstance(raw_metadata, list):
        return {}

    payload: dict[str, dict[str, object]] = {}
    for item in raw_metadata:
        if not isinstance(item, dict):
            continue
        relic_id = str(item.get("relic_id", "")).strip()
        if not relic_id:
            continue
        payload[relic_id] = item
    return payload


def _pick_by_topic(
    *,
    candidates: list[str],
    metadata: dict[str, dict[str, object]],
    topic_keywords: tuple[str, ...],
) -> str | None:
    for candidate in candidates:
        info = metadata.get(candidate, {})
        topics = info.get("topics", [])
        topic_text = ",".join(str(item) for item in topics).lower()
        if any(keyword.lower() in topic_text for keyword in topic_keywords):
            return candidate
    return None
