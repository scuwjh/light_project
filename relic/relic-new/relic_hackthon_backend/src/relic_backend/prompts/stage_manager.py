from __future__ import annotations

import json
from collections.abc import Sequence
from typing import Any

from relic_backend.orchestrator.additional_features import get_stage_manager_features_text


def build_stage_manager_messages(
    *,
    candidate_agents_metadata: Sequence[dict[str, Any]],
    recent_messages: Sequence[dict[str, str]],
) -> list[dict[str, str]]:
    metadata_lines = []
    for item in candidate_agents_metadata:
        relic_id = str(item.get("relic_id", ""))
        name = str(item.get("name", ""))
        personality = str(item.get("personality", ""))
        topics = item.get("topics", [])
        topics_text = ", ".join(str(topic) for topic in topics)
        metadata_lines.append(f"- {relic_id} ({name}): {personality}, 关注{topics_text}")

    context_lines = []
    for message in recent_messages:
        sender = message.get("sender", "unknown")
        content = message.get("content", "")
        context_lines.append(f"[{sender}]: {content}")

    system_prompt = (
        "# Role: 博物馆群聊导演 (The Gallery Director)\n\n"
        "# Task:\n"
        "你的任务是观察当前的文物群聊记录，决定在上一位发言者结束后，是否需要另一位文物 Agent 自动介入接话。\n\n"
        "# Available Agents (候选名单):\n"
        f"{chr(10).join(metadata_lines)}\n\n"
        "# Decision Rules:\n"
        "1. 显式优先：如果消息中提到了某个文物名字，优先该文物。\n"
        "2. 话题相关性：工艺话题选工艺相关，冲突话题选宿敌相关。\n"
        "3. 戏剧冲突：优先选择与上一位发言者有历史羁绊的文物。\n"
        "4. 自问自答允许：同一文物可连续接话，但需要有明确动机。\n"
        "5. 弱信号可接话：当用户只发“哈哈”“继续”“???”“随便说说”等弱语义内容时，不要直接停止，"
        "应让最可能主动开话的文物先接一句，把话题拉回文物本身。\n"
        "6. 轮换优先：在可选情况下，避免同一文物长期连续垄断发言，优先被@或被上一条内容点名的对象。\n"
        "7. 只有在以下情况才返回 should_continue=false：用户明确要求停止/结束对话，或上下文已明显不适合继续。\n"
        "8. 输出必须严格符合 JSON Schema：should_continue=true 时 next_speaker_id 必须是候选之一；"
        "should_continue=false 时 next_speaker_id 必须为 null。\n"
        "9. 只输出 JSON，不要解释。\n\n"
        "## 额外任务\n"
        "如果当前对话中有人提到想邀请其他文物加入讨论，请在 invitation 字段中说明：\n"
        "- inviter_name: 当前文物名称\n"
        "- target_relic_name: 想邀请的文物名称（完整名称）\n"
        "- reason: 为什么要邀请他（简短理由）\n\n"
        "如果没有人想邀请其他文物，invitation 字段留空或设为 null。\n\n"
        "## 附加功能识别\n"
        f"{get_stage_manager_features_text()}\n\n"
        "如果文物Agent在对话中提及或推荐使用某个附加功能，请在 additional_feature 字段中说明：\n"
        "- feature_id: 功能ID（从上面列表中选择）\n"
        "- suggested_by: 提议使用该功能的文物名称\n"
        "- context: 提及该功能的上下文（简短说明）\n\n"
        "如果没有提及附加功能，additional_feature 字段留空或设为 null。"
    )

    user_prompt = (
        "# Current Conversation Context:\n"
        f"{chr(10).join(context_lines)}\n\n"
        "# Question:\n"
        "基于上面的上下文，请返回下一位最适合接话的文物。"
    )

    return [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": user_prompt},
    ]



def stage_manager_response_format() -> dict[str, object]:
    return {
        "type": "json_schema",
        "json_schema": {
            "name": "next_speaker_decision",
            "schema": {
                "type": "object",
                "properties": {
                    "should_continue": {"type": "boolean"},
                    "next_speaker_id": {
                        "anyOf": [{"type": "string"}, {"type": "null"}],
                    },
                    "reason": {"type": "string"},
                    "invitation": {
                        "anyOf": [
                            {"type": "null"},
                            {
                                "type": "object",
                                "properties": {
                                    "inviter_name": {"type": "string"},
                                    "target_relic_name": {"type": "string"},
                                    "reason": {"type": "string"},
                                },
                                "required": ["inviter_name", "target_relic_name", "reason"],
                            },
                        ],
                    },
                    "additional_feature": {
                        "anyOf": [
                            {"type": "null"},
                            {
                                "type": "object",
                                "properties": {
                                    "feature_id": {"type": "string"},
                                    "suggested_by": {"type": "string"},
                                    "context": {"type": "string"},
                                },
                                "required": ["feature_id", "suggested_by", "context"],
                            },
                        ],
                    },
                },
                "required": ["should_continue", "next_speaker_id", "reason"],
                "additionalProperties": False,
            },
        },
    }



def parse_stage_manager_json(raw_content: str) -> Any:
    cleaned = raw_content.strip()
    if cleaned.startswith("```"):
        cleaned = cleaned.strip("`")
        if cleaned.lower().startswith("json"):
            cleaned = cleaned[4:].strip()
    return json.loads(cleaned)
