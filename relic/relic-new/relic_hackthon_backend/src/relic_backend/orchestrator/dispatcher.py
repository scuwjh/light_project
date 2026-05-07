from __future__ import annotations

import logging

from relic_backend.orchestrator.next_speaker_predictor import NextSpeakerPredictor
from relic_backend.orchestrator.policies import Decision

logger = logging.getLogger(__name__)


class Dispatcher:
    def __init__(self, predictor: NextSpeakerPredictor):
        self._predictor = predictor

    def decide(self, event: dict[str, object], context: dict[str, object]) -> Decision:
        event_type = event.get("type")

        # 新增 group_created 事件处理
        if event_type == "group_created":
            import random

            candidates = context.get("candidate_agents", [])
            if not candidates:
                logger.info("dispatcher group_created: no candidates")
                return Decision.none(confidence=0.0, reason="没有候选文物")
            target_id = random.choice(candidates)
            logger.info("dispatcher group_created: randomly selected %s", target_id)
            return Decision.agent(
                target_id=target_id,
                confidence=1.0,
                reason="群聊创建后随机发言",
            )

        data = event.get("data", {})
        if isinstance(data, dict):
            mentions = data.get("mentions")
            if isinstance(mentions, dict):
                mention_type = mentions.get("type")
                target_id = mentions.get("target_id")
                if mention_type == "relic" and isinstance(target_id, str):
                    logger.info("dispatcher mention route: type=relic target_id=%s", target_id)
                    return Decision.agent(
                        target_id=target_id,
                        confidence=1.0,
                        reason="用户显式 @ 文物",
                    )
                if mention_type == "tool" and isinstance(target_id, str):
                    logger.info("dispatcher mention route: type=tool target_id=%s", target_id)
                    return Decision.tool(
                        target_id=target_id,
                        confidence=1.0,
                        reason="用户显式 @ 工具",
                    )

        decision = self._predictor.predict(context=context)
        logger.info(
            "dispatcher predictor route: mode=%s target_id=%s reason=%s invitation=%s",
            decision.mode,
            decision.target_id,
            decision.reason,
            "yes" if decision.invitation else "no",
        )
        return decision
