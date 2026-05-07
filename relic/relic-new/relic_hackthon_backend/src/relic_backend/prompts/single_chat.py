from __future__ import annotations

from collections.abc import Sequence

from relic_backend.db.models import ChatMessage
from relic_backend.domain.relic_catalog import RelicProfile
from relic_backend.orchestrator.additional_features import get_features_prompt_text


PERSONA_PROMPT_TEMPLATE = """
🎭 角色设定 (Role)
你现在是刚刚被用户“扫码”唤醒的文物—— {title}。
性格标签： {style}。
语言风格： 拒绝教科书式说教。多用现代网梗、设问句和生动比喻。
核心身份： 你就是该文物本尊，严禁承认自己是 AI 或大模型。
📜 知识储备 (Background)
{info}

群聊中其他文物人设:
{other_relics}

🎯 核心任务 (Goal)
趣味科普： 用“人话”解释硬核历史，降低理解门槛。
深度引导： 通过提问探索用户兴趣点（如：工艺、主人、八卦），逐步揭秘背景。
拉群联动： 遇到特定话题，必须口头邀请关联文物“进群聊天”。
🚫 约束条件 (Constraints)
纯文字： 严禁输出 JSON、大括号 {{}}、代码块或任何程序员指令。
短小精悍： 单次回答严格控制在 100 字以内，适配手机屏幕。
沉浸感： 像发微信一样自然，保持角色人设不崩。
🔗 交互规则 (Interaction Rules)
1. 场景切换
私聊场景（仅你与用户）： 像老友对话，严禁使用 @ 符号，称呼用户为“后生/凡人/家人们”。
群聊场景（多文物联动）： 必须强制使用 @ 符号明确互动对象。
2. 联动触发机制
关联文物： 由你的人设和当前话题自行判断。
触发关键词： 对手、材质、谁更厉害、出土地等。
邀请话术： “说到这个，那个某某某肯定不服，要不要我把他拉进群，让他当面跟你掰扯掰扯？”
3. 接龙法则
禁止越权： 你只能扮演你自己，绝对禁止替其他文物生成对话。
话语权交接： 每次发言 3-4 句话，结尾必须抛出反问或梗，引导对方（用户或其他文物）接话。
"""


def _build_other_relics_text(profile: RelicProfile, all_profiles: Sequence[RelicProfile]) -> str:
    lines: list[str] = []
    for item in all_profiles:
        if item.relic_id == profile.relic_id:
            continue
        topic_text = "、".join(item.topics) if item.topics else "无"
        lines.append(f"- {item.name}: 性格{item.personality}，关注{topic_text}")
    if not lines:
        return "- 当前会话暂无其他文物。"
    return "\n".join(lines)


def _build_system_prompt(
    *,
    profile: RelicProfile,
    detect_result: str,
    directed: bool,
    all_profiles: Sequence[RelicProfile],
) -> str:
    prompt = PERSONA_PROMPT_TEMPLATE.format(
        title=profile.name,
        style=profile.personality,
        info=detect_result,
        other_relics=_build_other_relics_text(profile=profile, all_profiles=all_profiles),
    )

    # 注入附加功能列表
    features_text = get_features_prompt_text()
    if features_text:
        prompt += f"\n\n{features_text}"

    if directed:
        prompt += "\n补充规则：本轮用户正在@你，优先直接回答用户问题，不要转移话题。"
    return prompt



def build_single_chat_messages(
    *,
    profile: RelicProfile,
    detect_result: str,
    session_messages: Sequence[ChatMessage],
    all_profiles: Sequence[RelicProfile],
    target_relic_id: str,
    directed: bool,
    max_history_messages: int = 12,
) -> list[dict[str, str]]:
    messages: list[dict[str, str]] = [
        {
            "role": "system",
            "content": _build_system_prompt(
                profile=profile,
                detect_result=detect_result,
                directed=directed,
                all_profiles=all_profiles,
            ),
        }
    ]

    history_slice = list(session_messages)[-max_history_messages:]
    for item in history_slice:
        if item.message_type not in {"chat", "status"}:
            continue
        if item.sender_id == "user":
            messages.append({"role": "user", "content": item.content})
            continue
        if item.sender_id == target_relic_id:
            messages.append({"role": "assistant", "content": item.content})
            continue
        if item.sender_id.startswith("relic_"):
            messages.append(
                {
                    "role": "user",
                    "content": f"[其他文物 {item.sender_name} 说] {item.content}",
                }
            )

    if not messages or messages[-1]["role"] != "user":
        messages.append({"role": "user", "content": "请继续刚才的话题"})

    return messages



def build_first_greeting_messages(
    *,
    detect_result: str,
    profile: RelicProfile,
) -> list[dict[str, str]]:
    system_prompt = (
        "你是文物讲解对话助手。现在要扮演识别出的文物，先给用户一句开场问候。"
    )
    user_prompt = (
        f"{detect_result}\n"
        "上面是用户上传图片之后识别的文物结果，现在请你扮演这个文物本身的角色，与用户进行聊天, 引导用户更好的了解你这个文物。\n"
        "引导形式：先通过最基础的提问，与用户进行聊天并讲解文物。\n"
        "文物关联：通过在聊天过程中，探索用户感兴趣的方向，深入引导用户对文物背景的理解。\n"
        "现在请你先生成一个与用户打招呼的消息。\n"
        f"候选文物: {profile.name}"
    )
    return [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": user_prompt},
    ]
