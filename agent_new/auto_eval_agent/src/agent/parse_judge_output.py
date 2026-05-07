from __future__ import annotations

import json
import logging
import re
from dataclasses import dataclass
from typing import Any

from langchain_openai import ChatOpenAI


logger = logging.getLogger(__name__)


# ==================== Data Classes ====================

@dataclass
class ParsedCase:
    """Standardized case parsing result."""
    case_id: str
    group: str
    evidence: str
    remark: str

    def to_dict(self) -> dict[str, str]:
        return {
            "case_id": self.case_id,
            "group": self.group,
            "evidence": self.evidence,
            "remark": self.remark,
        }


@dataclass
class ParsedJudgeOutput:
    """Parse node output for a single judge run."""
    run_index: int
    prompt_key: str
    cases: list[ParsedCase]
    total_cases: int
    violation_count: int
    clean_cases: int

    def to_dict(self) -> dict[str, Any]:
        return {
            "run_index": self.run_index,
            "prompt_key": self.prompt_key,
            "cases": [c.to_dict() for c in self.cases],
            "stats": {
                "total_cases": self.total_cases,
                "violation_count": self.violation_count,
                "clean_cases": self.clean_cases,
            }
        }


@dataclass
class ReviewFinding:
    """Review 节点使用的统一数据结构（Parse → Review）。"""
    case_id: str           # 已标准化的 case_id
    group: str             # 完整组别名称（如 "A: 细节描写突兀"）
    evidence: str          # 证据原文
    remark: str            # 备注说明
    original_judgment: str = ""  # 原始判定（可选）

    def to_dict(self) -> dict[str, str]:
        return {
            "case_id": self.case_id,
            "group": self.group,
            "evidence": self.evidence,
            "remark": self.remark,
            "original_judgment": self.original_judgment,
        }


# ==================== Parsing Functions ====================

def clean_remark(remark: str) -> str:
    """Clean remark text by removing separators and extra whitespace."""
    if "---" in remark:
        remark = remark.split("---")[0].strip()
    remark = remark.replace("**", "")
    remark = remark.strip().lstrip("-* ")
    return remark.strip()


def parse_stats_from_output(content: str) -> dict[str, int]:
    """Extract statistics from judge output."""
    stats = {"total_cases": 0, "violation_count": 0, "clean_cases": 0}
    pattern = r"##\s*2\.?\s*整体统计[^\n]*\n([\s\S]*?)(?=##\s|\Z)"
    match = re.search(pattern, content, re.IGNORECASE)

    if not match:
        pattern = r"Total Cases[:：]\s*(\d+)"
        match = re.search(pattern, content, re.IGNORECASE)
        if match:
            stats["total_cases"] = int(match.group(1))
        return stats

    stats_section = match.group(1)
    total_pattern = r"(?:Total Cases|总案例数)[:：]\s*(\d+)"
    match = re.search(total_pattern, stats_section, re.IGNORECASE)
    if match:
        stats["total_cases"] = int(match.group(1))

    clean_pattern = r"Clean Cases[:：]?\s*(\d+)"
    match = re.search(clean_pattern, stats_section, re.IGNORECASE)
    if match:
        stats["clean_cases"] = int(match.group(1))

    stats["violation_count"] = stats["total_cases"] - stats["clean_cases"]
    return stats


def normalize_case_id(case_id: str) -> str:
    """Normalize case_id to consistent format (extract just the number)."""
    if not case_id:
        return ""

    cleaned = case_id.strip()
    conv_match = re.search(r'conversation[_-]?(\d+)', cleaned, re.IGNORECASE)
    if conv_match:
        numeric_id = conv_match.group(1)
        return numeric_id.lstrip('0') or '0'

    three_digit_match = re.search(r'^(\d{3})$', cleaned)
    if three_digit_match:
        return three_digit_match.group(1).lstrip('0') or '0'

    suffix_match = re.search(r'^(\d+)(?:_[A-Z]\d)?$', cleaned)
    if suffix_match:
        return suffix_match.group(1).lstrip('0') or '0'

    digit_sequences = re.findall(r'\d+', cleaned)
    if digit_sequences:
        numeric_id = digit_sequences[0]
        return numeric_id.lstrip('0') or '0'

    return cleaned


def extract_cases_by_regex(content: str) -> list[dict[str, str]]:
    """Extract cases using regex patterns from markdown."""
    cases = []
    pattern = r"##\s*1\.?\s*处理结果详情[^\n]*\n([\s\S]*?)(?=##\s*2|##\s*总结|\Z)"
    match = re.search(pattern, content, re.IGNORECASE)

    if not match:
        return cases

    section = match.group(1)
    # Match patterns like: ### Group A: 细节描写突兀, ### A: 细节描写突兀, ### A 细节描写突兀
    group_pattern = r"###\s*(?:Group\s*)?([A-Z]?)[:\s]*([^\n]+)\n([\s\S]*?)(?=###\s*(?:Group\s*)?[A-Z]?:|##\s*\d|\Z)"
    group_matches = re.findall(group_pattern, section, re.IGNORECASE)

    for group_prefix, group_name, group_content in group_matches:
        group_prefix = group_prefix.strip()
        group_name = group_name.strip()
        # Build full group name with prefix
        if group_prefix:
            full_group_name = f"{group_prefix}: {group_name}"
        else:
            full_group_name = group_name

        if ("无命中" in group_content or "clean" in full_group_name.lower()) and len(group_content) < 100:
            continue

        case_blocks = re.split(r"\*\s*\*\*Case\s*", group_content)

        for i, block in enumerate(case_blocks[1:], start=1):
            case_id_match = re.search(r"\[?([^\]\n]+)\]?\*\*", block)
            if not case_id_match:
                continue

            raw_case_id = case_id_match.group(1).strip()
            case_id = normalize_case_id(raw_case_id)

            evidence_match = re.search(
                r"\*\*Evidence\*\*[:：]?\s*([^\n]+(?:\n(?!\*\*Case|\*\*Evidence|\*\*Remark).*)*)",
                block,
                re.IGNORECASE,
            )
            evidence = evidence_match.group(1).strip() if evidence_match else ""
            evidence = evidence.replace("'", "'").replace("'", "'").replace(""", '"').replace(""", '"').strip()

            remark_match = re.search(
                r"\*\*Remark\*\*[:：]?\s*([^\n]*(?:\n(?!\*\*Case|\*\*Evidence|\*\*Remark).*)*)",
                block,
                re.IGNORECASE,
            )
            remark = remark_match.group(1).strip() if remark_match else ""
            remark = clean_remark(remark)

            cases.append({
                "case_id": case_id,
                "group": full_group_name,
                "evidence": evidence,
                "remark": remark,
            })

    return cases


def extract_cases_by_llm(content: str, model: ChatOpenAI) -> list[dict[str, str]]:
    """Use LLM to extract cases from judge output."""
    system_prompt = """# 评估结果解析器

你是一个专业的评估结果解析器，负责从 Judge 节点的输出中提取结构化信息。

## 任务说明
将 Judge 节点的 Markdown 格式输出解析为标准 JSON 格式，确保：
1. Case ID 格式统一（只保留数字，去掉前导零）
2. 保留原始组别名称
3. 完整提取 Evidence 和 Remark

## 输出格式
请输出 JSON 对象，包含 cases 数组，每个元素包含 case_id, group, evidence, remark

## 解析规则
1. case_id: 提取 conversation_ 后面的数字，去掉前导零
2. group: 保留原始组别名称
3. evidence: 完整保留原始证据文本
4. remark: 完整保留原始备注文本

请直接输出 JSON，不要添加任何其他说明文字。"""

    user_prompt = f"""# Judge 原始输出

请解析以下 Judge 节点的输出内容：

---

{content}

---

请将上述内容解析为 JSON 格式：
{{
  "cases": [
    {{
      "case_id": "数字形式的case_id",
      "group": "原始组别名称",
      "evidence": "原始证据文本",
      "remark": "原始备注文本"
    }}
  ]
}}

请直接输出 JSON，不要添加任何其他说明文字。"""

    try:
        response = model.invoke([("system", system_prompt), ("user", user_prompt)])
        response_text = response.content if hasattr(response, 'content') else str(response)

        json_match = re.search(r'```(?:json)?\s*([\s\S]*?)\s*```', response_text)
        if json_match:
            json_str = json_match.group(1)
        else:
            json_match = re.search(r'\{[\s\S]*\}', response_text)
            if json_match:
                json_str = json_match.group(0)
            else:
                json_str = response_text.strip()

        parsed = json.loads(json_str)
        cases = parsed.get("cases", [])

        for case in cases:
            if "remark" in case:
                case["remark"] = clean_remark(case["remark"])

        return cases

    except json.JSONDecodeError as e:
        logger.error(f"Failed to parse JSON from LLM response: {e}")
        return []
    except Exception as e:
        logger.error(f"LLM parsing failed: {e}")
        return []


def parse_judge_outputs(
    content: str,
    prompt_key: str,
    model: ChatOpenAI | None = None,
    use_llm: bool = False,
) -> dict[str, Any]:
    """Parse judge output content into standardized JSON format."""
    stats = parse_stats_from_output(content)

    if use_llm and model:
        logger.info(f"Using LLM to parse judge output for {prompt_key}")
        cases = extract_cases_by_llm(content, model)
        if not cases:
            logger.warning(f"LLM parsing returned no cases, falling back to regex")
            cases = extract_cases_by_regex(content)
    else:
        logger.info(f"Using regex to parse judge output for {prompt_key}")
        cases = extract_cases_by_regex(content)

    parsed_cases = [
        ParsedCase(
            case_id=c["case_id"],
            group=c["group"],
            evidence=c["evidence"],
            remark=c["remark"],
        )
        for c in cases
    ]

    if stats["total_cases"] == 0:
        stats["total_cases"] = len(set(c["case_id"] for c in cases)) + (stats.get("clean_cases", 0) or 0)
    if stats["violation_count"] == 0:
        violation_cases = set()
        for c in cases:
            if "clean" not in c["group"].lower() and "无命中" not in c["group"]:
                violation_cases.add(c["case_id"])
        stats["violation_count"] = len(violation_cases)
    if stats["clean_cases"] == 0:
        stats["clean_cases"] = stats["total_cases"] - stats["violation_count"]

    return {
        "cases": parsed_cases,
        "stats": stats,
    }


def parse_all_judge_outputs(
    all_judge_outputs: list[dict[str, Any]],
    model: ChatOpenAI | None,
    prompt_keys: list[str],
    use_llm: bool = False,
) -> list[dict[str, Any]]:
    """Parse all judge outputs for all runs."""
    parsed_outputs = []

    for run_idx, outputs in enumerate(all_judge_outputs):
        run_parsed = {
            "run_index": run_idx,
            "rules": {},
        }

        for prompt_key in prompt_keys:
            if prompt_key not in outputs:
                continue

            output = outputs[prompt_key]
            content = output.content if hasattr(output, 'content') else str(output)

            parsed = parse_judge_outputs(
                content=content,
                prompt_key=prompt_key,
                model=model,
                use_llm=use_llm,
            )

            run_parsed["rules"][prompt_key] = parsed

        parsed_outputs.append(run_parsed)

    return parsed_outputs


# ==================== Node Function ====================

def parse_judge_outputs_node(state: dict[str, Any]) -> dict[str, Any]:
    """Node: Parse judge outputs to standardized JSON format using regex."""
    all_judge_outputs = state.get("all_judge_outputs", [])
    prompt_keys = state.get("prompt_keys", [])

    if not all_judge_outputs or not prompt_keys:
        logger.warning("No judge outputs or prompt keys found, skipping parse")
        return {"parsed_judge_outputs": []}

    logger.info("Parse node: using regex to parse judge outputs")

    try:
        parsed_outputs = parse_all_judge_outputs(
            all_judge_outputs=all_judge_outputs,
            model=None,
            prompt_keys=prompt_keys,
            use_llm=False,
        )

        print(f"  Parse node: successfully parsed {len(parsed_outputs)} rounds of output")

        total_cases = 0
        for run in parsed_outputs:
            for rule_data in run.get("rules", {}).values():
                total_cases += len(rule_data.get("cases", []))
        print(f"  Parse node: total {total_cases} cases parsed")

        return {"parsed_judge_outputs": parsed_outputs}

    except Exception as e:
        logger.error(f"Parse node failed: {e}")
        import traceback
        traceback.print_exc()
        return {"parsed_judge_outputs": []}
