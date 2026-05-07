from __future__ import annotations

from typing import Any


def _guess_data_uri(image_base64: str) -> str:
    raw = image_base64.strip()
    if raw.startswith("data:image/"):
        return raw
    return f"data:image/jpeg;base64,{raw}"


prompt_template = """
请你根据用户上传的图片, 识别出用户上传的图片中的文物信息.
提取出包含但不限于如下信息:

## 基础信息
- 文物名称
- 所属时代
- 现藏地(如果确定)

## 文物副标题
根据文物特征生成一个10-20字的副标题, 例如:
后母戊鼎 -> 商代青铜之王832公斤镇馆巨鼎
四羊方尊 -> 羊首高浮雕商代青铜铸造巅峰
金缕玉衣 -> 西汉王侯殓服2000+玉片金丝编织
马王堆帛画 -> 引魂升天T型帛画汉代仙界想象

## 扩展信息(使用markdown格式输出)
- 图片深度解析
- 文物特色与工艺价值

输出格式:
使用json格式输出你的回复, 包含以下字段:
- title: 文物名称
- subtitle: 文物副标题
- epoch: 所属时代(未知可填空字符串)
- location: 现藏地(未知可填空字符串)
- extended_info: 扩展信息(markdown格式)

示例输出:
{"title": "后母戊鼎", "subtitle": "商代青铜之王832公斤镇馆巨鼎", "epoch": "商代", "location": "中国国家博物馆", "extended_info": "..."}
"""


def build_identify_messages(image_base64: str, image_url: str | None = None) -> list[dict[str, Any]]:
    image_data_uri = _guess_data_uri(image_base64)
    system_prompt = (
        "你是博物馆文物识别助手。请根据用户上传图片识别文物，并输出严格 JSON。"
        "不要输出 markdown 代码块。"
    )
    prompt_text = f"{prompt_template}"

    return [
        {"role": "system", "content": system_prompt},
        {
            "role": "user",
            "content": [
                {"type": "text", "text": prompt_text},
                {"type": "image_url", "image_url": {"url": image_data_uri}},
            ],
        },
    ]


def identify_response_format() -> dict[str, object]:
    return {
        "type": "json_schema",
        "json_schema": {
            "name": "identify_result",
            "schema": {
                "type": "object",
                "properties": {
                    "title": {"type": "string"},
                    "subtitle": {"type": "string"},
                    "epoch": {
                        "anyOf": [{"type": "string"}, {"type": "null"}],
                    },
                    "location": {
                        "anyOf": [{"type": "string"}, {"type": "null"}],
                    },
                    "extended_info": {"type": "string"},
                    # 兼容旧模型可能返回的字段，解析阶段会做统一
                    "info": {"type": "string"},
                },
                "required": ["title", "subtitle", "extended_info"],
                "additionalProperties": False,
            },
        },
    }


relic_name_to_profile_template = """
请你根据文物名称生成该文物的基础信息。

## 文物名称
{relic_name}

## 输出要求
请根据文物名称推断其相关信息，输出以下字段：
- title: 文物名称
- subtitle: 10-20字的文物副标题（体现文物特色）
- epoch: 所属时代（如：清代、唐代、商代等）
- location: 现藏地（如：中国国家博物馆等，不确定可填空字符串）
- extended_info: 扩展信息（markdown格式，包含文物特色、工艺价值等）

示例输出：
{{"title": "清乾隆粉彩九桃天球瓶", "subtitle": "清代乾隆粉彩瓷登峰造极之作", "epoch": "清代", "location": "故宫博物院", "extended_info": "..."}}
"""


def build_relic_profile_messages(relic_name: str) -> list[dict[str, Any]]:
    """根据文物名称生成文物信息的 prompt"""
    prompt = relic_name_to_profile_template.format(relic_name=relic_name)
    return [
        {"role": "system", "content": "你是博物馆文物顾问，请根据文物名称生成详细信息。"},
        {"role": "user", "content": prompt},
    ]
