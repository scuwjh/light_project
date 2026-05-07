"""
Review node for quality assurance of judge outputs.

Reviews cases mentioned in "处理结果详情" (Detailed Breakdown) to verify
if violations/goodcases are correctly identified.

Each judge run is reviewed independently, and review results are aligned
with the corresponding judge run index.
"""

from __future__ import annotations

import re
import logging
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass, field, asdict
from pathlib import Path
from typing import Any

from langchain_openai import ChatOpenAI

from .config import PROMPT_REGISTRY, get_config


logger = logging.getLogger(__name__)


# ==================== Helper Functions ====================

def _save_raw_review_response(
    run_idx: int,
    case_id: str,
    prompt_key: str,
    finding: dict[str, str],
    response_text: str,
    workflow_dirs: dict[str, Path] | None = None,
) -> None:
    """
    Save raw review response to file.

    Args:
        run_idx: Evaluation run index
        case_id: Case ID being reviewed
        prompt_key: The rule being reviewed
        finding: The parsed finding dict (from parse_judge_output)
        response_text: Raw response from review model
        workflow_dirs: Optional dict mapping prompt_key -> workflow directory
    """
    if not workflow_dirs:
        return  # Skip if no workflow directories

    # Get the specific workflow_dir for this prompt_key
    workflow_dir = workflow_dirs.get(prompt_key)
    if not workflow_dir:
        return

    # Build content
    content_parts = []
    content_parts.append("=" * 60 + "\n")
    content_parts.append(f"# Review 节点原始输入输出\n")
    content_parts.append(f"# 规则: {prompt_key}\n")
    content_parts.append(f"# 轮次: {run_idx}\n")
    content_parts.append(f"# Case ID: {case_id}\n")
    content_parts.append("=" * 60 + "\n\n")

    # Input (Finding) - 使用标准化数据结构
    content_parts.append("-" * 60 + "\n")
    content_parts.append("# INPUT (Finding from Parse Node)\n")
    content_parts.append("-" * 60 + "\n\n")
    content_parts.append(f"**Case ID**: {finding.get('case_id', case_id)}\n")
    content_parts.append(f"**Group**: {finding.get('group', 'N/A')}\n")
    content_parts.append(f"**Evidence**: {finding.get('evidence', 'N/A')}\n")
    content_parts.append(f"**Remark**: {finding.get('remark', 'N/A')}\n\n")

    # Output (Response)
    content_parts.append("-" * 60 + "\n")
    content_parts.append("# OUTPUT (Response)\n")
    content_parts.append("-" * 60 + "\n\n")
    content_parts.append(response_text)
    content_parts.append("\n")

    full_content = "".join(content_parts)

    # Save to workflow directory with .md extension
    # Use case_id in filename to make it unique
    safe_case_id = case_id.replace("/", "_").replace("\\", "_")

    # Use simple naming without rule suffix in filename (rule is in directory name)
    output_path = workflow_dir / "review" / f"{run_idx}_{safe_case_id}.md"

    output_path.write_text(full_content, encoding="utf-8")
    logger.info(f"[Review] Raw input/output saved: {output_path}")


# ==================== Data Classes ====================

@dataclass
class ParsedFinding:
    """A parsed finding from Detailed Breakdown."""
    case_id: str
    group_name: str
    evidence: str
    remark: str
    original_judgment: str = ""


@dataclass
class ReviewFinding:
    """Result of reviewing a single finding."""
    case_id: str
    group_name: str
    original_evidence: str
    original_remark: str
    review_verdict: str  # "confirmed" | "overturned" | "uncertain"
    review_reasoning: str
    confidence: float


# ==================== Prompt Templates ====================

REVIEW_SYSTEM_PROMPT = """# 复核任务

你是一名质检专家，需要复核原始评估（Judge）的结论是否准确。

## 原始评估规则
以下是本次评估所遵循的原始规则，请仔细阅读：

---
{prompt_template}
---

## 复核标准

请根据原始规则和提供的对话内容，独立判断原始评估结论是否准确。

### 判定标准：
1. **confirmed (确认)**: 原始评估结论正确，对话内容确实违反了规则/符合规则描述
2. **overturned (推翻)**: 原始评估结论错误，判定理由不成立
3. **uncertain (不确定)**: 信息不足以做出判断，或存在歧义

### 复核原则：
1. 仅基于提供的对话内容判断，不要引入外部知识
2. 关注Message Index标注的具体位置
3. 判断原始判定推理是否合理
4. 对于边界情况，标记为"uncertain"并说明原因

## 输出格式

请按以下格式输出复核结论：

```
## 复核结论
**Case**: {case_id}
**原始判定**: {original_group} - {original_remark}
**复核判定**: [confirmed/overturned/uncertain]
**复核理由**: [详细说明判断依据]
**置信度**: [0-100的置信度评分]
```
"""


# ==================== Parsing Functions ====================

def parse_detailed_breakdown(content: str) -> list[ParsedFinding]:
    """
    Parse the '处理结果详情' section from judge output.

    Args:
        content: The markdown content from judge output

    Returns:
        List of ParsedFinding objects
    """
    findings = []

    # Find the "处理结果详情" section
    pattern = r"##\s*1\.\s*处理结果详情[^\n]*\n([\s\S]*?)(?=##\s*\d|\Z)"
    match = re.search(pattern, content, re.IGNORECASE)

    if not match:
        logger.warning("No '处理结果详情' section found")
        return findings

    section = match.group(1)

    # Extract each Group section first
    # Group format: ### GroupX: name ... until next ### or end
    group_pattern = r"###\s*Group[A-C]?[:\s]*([^\n]+)\n([\s\S]*?)(?=###|\Z)"
    group_matches = list(re.finditer(group_pattern, section, re.IGNORECASE))

    for group_match in group_matches:
        group_name = group_match.group(1).strip()
        group_content = group_match.group(2).strip()

        # Skip if "无命中" (no hits) and content is short
        if "无命中" in group_content and len(group_content) < 100:
            continue

        # Find all Case IDs in this group
        case_pattern = r"\*\s*\*\*Case\s*\[?([^\]\n]+)\]?\*\*"
        case_ids = re.findall(case_pattern, group_content)

        # For each case, extract its Evidence and Remark
        # Split by Case marker to get individual blocks
        case_blocks = re.split(r"\*\s*\*\*Case\s*", group_content)

        # First block is before first Case, skip it
        for i, block in enumerate(case_blocks[1:], start=1):
            if i-1 >= len(case_ids):
                break

            case_id = case_ids[i-1]

            # Extract Evidence
            evidence_match = re.search(r"\*\*Evidence\*\*:\s*([^\n]+)", block)
            evidence = evidence_match.group(1).strip() if evidence_match else ""

            # Extract Remark - everything after **Remark** until next Case or end
            remark_match = re.search(r"\*\*Remark\*\*:\s*([^\n]*(?:\n(?!\*\*Case|\*\*Evidence|\*\*Remark).*)*)", block, re.IGNORECASE)
            remark = remark_match.group(1).strip() if remark_match else ""

            findings.append(ParsedFinding(
                case_id=case_id,
                group_name=group_name,
                evidence=evidence,
                remark=remark,
            ))

    return findings


# ==================== Review Logic ====================

def build_review_prompt(
    prompt_key: str,
    finding: ParsedFinding,
    case_content: str,
) -> tuple[str, str]:
    """
    Build the review prompt for a single finding.

    Args:
        prompt_key: The rule being reviewed
        finding: The parsed finding from Detailed Breakdown
        case_content: Full conversation content

    Returns:
        Tuple of (system_prompt, user_prompt)
    """
    # Get the original rule prompt
    registry = PROMPT_REGISTRY()
    prompt_template = registry.get(prompt_key, "")

    # Build system prompt
    # Use string replacement to avoid .format() conflicts with other placeholders
    system_prompt = REVIEW_SYSTEM_PROMPT.replace("{prompt_template}", prompt_template)

    # Build user prompt with case content
    user_prompt = f"""## 待复核案例

⚠️ **重要提醒**：以下内容为**独立的复核任务**，请仅针对此 Case ID 进行判断。

**当前复核的 Case ID**: {finding.case_id}
**原始判定组别**: {finding.group_name}
**原始证据**: {finding.evidence}
**原始备注**: {finding.remark}

❌ **请勿复核备注中提及的其他 Case ID**
✅ **请仅基于当前 Case ID 对应的内容独立判断**

## 完整对话内容

以下是对应的完整对话内容（已解析为消息序列）：

{case_content}

---

## 复核要求

请根据原始规则，**仅针对 Case ID `{finding.case_id}`** 进行独立复核判断。"""

    return system_prompt, user_prompt


def parse_review_response(response: str) -> tuple[str, str, float]:
    """
    Parse the review response to extract verdict and reasoning.

    Args:
        response: The review LLM response

    Returns:
        Tuple of (verdict, reasoning, confidence)
    """
    # Extract verdict
    verdict_pattern = r"复核判定[:\s]*\[?([^\]\n]+)\]?"
    verdict_match = re.search(verdict_pattern, response, re.IGNORECASE)

    if verdict_match:
        verdict_raw = verdict_match.group(1).strip().lower()
        if "confirmed" in verdict_raw or "确认" in verdict_raw:
            verdict = "confirmed"
        elif "overturned" in verdict_raw or "推翻" in verdict_raw:
            verdict = "overturned"
        else:
            verdict = "uncertain"
    else:
        if "confirmed" in response.lower():
            verdict = "confirmed"
        elif "overturned" in response.lower():
            verdict = "overturned"
        else:
            verdict = "uncertain"

    # Extract confidence (support Markdown bold format)
    confidence_pattern = r"\*?\*?置信度\*?\*?[:\s：]+\*?\*?(\d+(?:\.\d+)?)\*?\*?"
    confidence_match = re.search(confidence_pattern, response, re.IGNORECASE)
    confidence = float(confidence_match.group(1)) if confidence_match else 50.0

    # Extract reasoning
    reasoning_pattern = r"复核理由[:\s]*(.+?)(?=\*\*复核判定\*\*|$)"
    reasoning_match = re.search(reasoning_pattern, response, re.IGNORECASE | re.DOTALL)
    reasoning = reasoning_match.group(1).strip() if reasoning_match else response

    return verdict, reasoning, confidence


def normalize_case_id(case_id: str) -> str:
    """Normalize case_id for consistent lookup.

    Handles both:
    - Simple IDs: "001" → "1", "conversation_1" → "1"
    - Full filenames: "conversation_001_20260129_105332_363" → "1"
    """
    cleaned = case_id.strip()
    if not cleaned:
        return cleaned

    # First try to extract just the conversation_XXX pattern
    conv_match = re.search(r'conversation_(\d+)', cleaned)
    if conv_match:
        # Extract just the first 3-digit sequence (case number)
        numeric_id = conv_match.group(1)
        return numeric_id.lstrip("0") or "0"

    # Fallback: extract all digit sequences
    digit_sequences = re.findall(r'\d+', cleaned)

    if digit_sequences:
        # Take the last digit sequence
        numeric_id = digit_sequences[-1]
        # Strip leading zeros
        return numeric_id.lstrip("0") or "0"

    # No digits found, return lowercased original
    return cleaned.lower()


def review_single_finding(
    model: ChatOpenAI,
    prompt_key: str,
    finding: ParsedFinding,
    case_map: dict,
    run_idx: int = 0,
    workflow_dirs: dict[str, Path] | None = None,
) -> dict | None:
    """
    Review a single finding.

    Args:
        model: Review model
        prompt_key: The rule being reviewed
        finding: The parsed finding
        case_map: Map of case_id to case content
        run_idx: Evaluation run index
        workflow_dirs: Optional dict mapping prompt_key -> workflow directory

    Returns:
        Dict of review result or None if review fails
    """
    # Get case content
    case_id_normalized = normalize_case_id(finding.case_id)

    case_content = None
    for key in [case_id_normalized, finding.case_id, f"conversation_{finding.case_id}"]:
        if key in case_map:
            value = case_map[key]
            case_content = value.get("content", "") if isinstance(value, dict) else str(value)
            break

    if not case_content:
        logger.warning(f"Case content not found for: {finding.case_id}")
        return {
            "prompt_key": prompt_key,
            "case_id": finding.case_id,
            "group_name": finding.group_name,
            "original_evidence": finding.evidence,
            "original_remark": finding.remark,
            "review_verdict": "uncertain",
            "review_reasoning": f"无法找到Case内容: {finding.case_id}",
            "confidence": 0.0,
        }

    # Build prompts
    system_prompt, user_prompt = build_review_prompt(
        prompt_key, finding, case_content
    )

    try:
        messages = [
            ("system", system_prompt),
            ("user", user_prompt),
        ]

        response = model.invoke(messages)
        response_text = response.content if hasattr(response, 'content') else str(response)

        # Save raw review response
        _save_raw_review_response(
            run_idx=run_idx,
            case_id=finding.case_id,
            prompt_key=prompt_key,
            finding=finding,
            response_text=response_text,
            workflow_dirs=workflow_dirs,
        )

        verdict, reasoning, confidence = parse_review_response(response_text)

        return {
            "prompt_key": prompt_key,
            "case_id": finding.case_id,
            "group_name": finding.group_name,
            "original_evidence": finding.evidence,
            "original_remark": finding.remark,
            "review_verdict": verdict,
            "review_reasoning": reasoning,
            "confidence": confidence,
        }

    except Exception as e:
        logger.error(f"Review failed for {prompt_key}/{finding.case_id}: {e}")
        return {
            "prompt_key": prompt_key,
            "case_id": finding.case_id,
            "group_name": finding.group_name,
            "original_evidence": finding.evidence,
            "original_remark": finding.remark,
            "review_verdict": "uncertain",
            "review_reasoning": f"复核过程出错: {str(e)}",
            "confidence": 0.0,
        }


def _review_single_with_parsed_data(
    model: ChatOpenAI,
    prompt_key: str,
    finding: dict[str, str],
    case_map: dict,
    run_idx: int = 0,
    workflow_dirs: dict[str, Path] | None = None,
) -> dict | None:
    """
    Review a single finding using pre-parsed standardized data.

    Args:
        model: Review model
        prompt_key: The rule being reviewed
        finding: The parsed finding dict (from parse_judge_output)
        case_map: Map of case_id to case content
        run_idx: Evaluation run index
        workflow_dirs: Optional dict mapping prompt_key -> workflow directory

    Returns:
        Dict of review result or None if review fails
    """
    # Get case_id directly from standardized data (already normalized)
    case_id = finding.get("case_id", "")
    group = finding.get("group", "")
    evidence = finding.get("evidence", "")
    remark = finding.get("remark", "")

    # Look up case content using normalized case_id
    case_content = None
    for key in [case_id, f"conversation_{case_id}"]:
        if key in case_map:
            value = case_map[key]
            case_content = value.get("content", "") if isinstance(value, dict) else str(value)
            break

    if not case_content:
        logger.warning(f"Case content not found for: {case_id}")
        return {
            "prompt_key": prompt_key,
            "case_id": case_id,
            "group_name": group,
            "original_evidence": evidence,
            "original_remark": remark,
            "review_verdict": "uncertain",
            "review_reasoning": f"无法找到Case内容: {case_id}",
            "confidence": 0.0,
        }

    # Build prompts
    system_prompt, user_prompt = _build_review_prompt_with_parsed(
        prompt_key=prompt_key,
        case_id=case_id,
        group=group,
        evidence=evidence,
        remark=remark,
        case_content=case_content,
    )

    try:
        messages = [
            ("system", system_prompt),
            ("user", user_prompt),
        ]

        response = model.invoke(messages)
        response_text = response.content if hasattr(response, 'content') else str(response)

        # Save raw review response
        _save_raw_review_response(
            run_idx=run_idx,
            case_id=case_id,
            prompt_key=prompt_key,
            finding=finding,
            response_text=response_text,
            workflow_dirs=workflow_dirs,
        )

        verdict, reasoning, confidence = parse_review_response(response_text)

        return {
            "prompt_key": prompt_key,
            "case_id": case_id,
            "group_name": group,
            "original_evidence": evidence,
            "original_remark": remark,
            "review_verdict": verdict,
            "review_reasoning": reasoning,
            "confidence": confidence,
        }

    except Exception as e:
        logger.error(f"Review failed for {prompt_key}/{case_id}: {e}")
        return {
            "prompt_key": prompt_key,
            "case_id": case_id,
            "group_name": group,
            "original_evidence": evidence,
            "original_remark": remark,
            "review_verdict": "uncertain",
            "review_reasoning": f"复核过程出错: {str(e)}",
            "confidence": 0.0,
        }


def _build_review_prompt_with_parsed(
    prompt_key: str,
    case_id: str,
    group: str,
    evidence: str,
    remark: str,
    case_content: str,
) -> tuple[str, str]:
    """
    Build the review prompt using pre-parsed standardized data.

    Args:
        prompt_key: The rule being reviewed
        case_id: Normalized case ID
        group: Group name from parsed data
        evidence: Evidence text from parsed data
        remark: Remark text from parsed data
        case_content: Full conversation content

    Returns:
        Tuple of (system_prompt, user_prompt)
    """
    # Get the original rule prompt
    registry = PROMPT_REGISTRY()
    prompt_template = registry.get(prompt_key, "")

    # Build system prompt
    system_prompt = REVIEW_SYSTEM_PROMPT.replace("{prompt_template}", prompt_template)

    # Build user prompt with parsed case info
    user_prompt = f"""## 待复核案例

**重要提醒**：以下内容为**独立的复核任务**，请仅针对此 Case ID 进行判断。

**当前复核的 Case ID**: {case_id}
**原始判定组别**: {group}
**原始证据**: {evidence}
**原始备注**: {remark}

## 完整对话内容

以下是对应的完整对话内容（已解析为消息序列）：

{case_content}

---

## 复核要求

请根据原始规则，**仅针对 Case ID `{case_id}`** 进行独立复核判断。"""

    return system_prompt, user_prompt


def review_judge_outputs(
    model: ChatOpenAI,
    all_judge_outputs: list[dict[str, Any]],
    case_map: dict,
    prompt_keys: list[str],
    concurrency_limit: int | None = None,
    workflow_dirs: dict[str, Path] | None = None,
    parsed_judge_outputs: list[dict[str, Any]] | None = None,
) -> list[dict]:
    """
    Review all judge outputs. Each judge run is reviewed independently.

    Returns a list of dicts (not dataclass objects) to ensure proper serialization
    through LangGraph state.

    This function prioritizes pre-parsed data from parse_judge_output node.
    When parsed_judge_outputs is provided, it uses the standardized case data
    directly without re-parsing the markdown.

    Args:
        model: Review model (ChatOpenAI)
        all_judge_outputs: List of judge outputs from each evaluation run
        case_map: Map of case_id to case content
        prompt_keys: List of prompt keys being evaluated
        concurrency_limit: Max concurrent review workers
        workflow_dirs: Optional dict mapping prompt_key -> workflow directory
        parsed_judge_outputs: Pre-parsed judge outputs from parse_node (preferred)

    Returns:
        List of reviewed run dicts, one for each judge run (aligned by index)
    """
    cfg = get_config()
    max_workers = min(concurrency_limit or cfg.concurrency_limit, 10)

    # Determine number of runs
    num_runs = len(all_judge_outputs) if all_judge_outputs else 0

    # Prepare all review tasks: (run_idx, prompt_key, finding_dict)
    all_tasks: list[tuple[int, str, dict[str, str]]] = []

    # Primary path: Use pre-parsed data from parse_node
    if parsed_judge_outputs:
        print(f"使用预解析的 {len(parsed_judge_outputs)} 轮输出进行复核...")
        for run_parsed in parsed_judge_outputs:
            run_idx = run_parsed.get("run_index", 0)
            rules = run_parsed.get("rules", {})
            for prompt_key, rule_data in rules.items():
                cases = rule_data.get("cases", [])
                for case in cases:
                    # Handle both dict and ParsedCase dataclass
                    if isinstance(case, dict):
                        finding = case
                    else:
                        # It's a ParsedCase dataclass - convert to dict
                        finding = {
                            "case_id": case.case_id,
                            "group": case.group,
                            "evidence": case.evidence,
                            "remark": case.remark,
                        }
                    all_tasks.append((run_idx, prompt_key, finding))
    elif all_judge_outputs:
        # Fallback: parse judge outputs directly (old approach - deprecated)
        print(f"警告: 未提供预解析数据，直接解析 {len(all_judge_outputs)} 轮Judge输出...")
        for run_idx, outputs in enumerate(all_judge_outputs):
            for prompt_key in prompt_keys:
                if prompt_key not in outputs:
                    continue

                output = outputs[prompt_key]
                content = output.content if hasattr(output, 'content') else str(output)

                if isinstance(content, dict):
                    content = str(content.get("content", str(content)))

                findings = parse_detailed_breakdown(content)

                for finding in findings:
                    finding_dict = {
                        "case_id": finding.case_id,
                        "group": finding.group_name,
                        "evidence": finding.evidence,
                        "remark": finding.remark,
                    }
                    all_tasks.append((run_idx, prompt_key, finding_dict))

    if num_runs == 0:
        return []

    print(f"开始复核 {num_runs} 轮Judge输出，共{len(all_tasks)}个案例...")

    # Initialize reviewed runs as list of dicts
    reviewed_runs: list[dict] = [
        {"run_index": i, "findings": []} for i in range(num_runs)
    ]

    if not all_tasks:
        print("  无需复核（Judge输出中未发现需要复核的案例）")
        return reviewed_runs

    print(f"  待复核案例数: {len(all_tasks)}")

    # Execute reviews concurrently
    with ThreadPoolExecutor(max_workers=max_workers) as executor:
        futures = {
            executor.submit(
                _review_single_with_parsed_data,
                model,
                prompt_key,
                finding,
                case_map,
                run_idx,
                workflow_dirs,
            ): (run_idx, prompt_key, finding["case_id"])
            for run_idx, prompt_key, finding in all_tasks
        }

        completed = 0
        for future in as_completed(futures):
            run_idx, prompt_key, case_id = futures[future]
            try:
                result = future.result()
                if result:
                    reviewed_runs[run_idx]["findings"].append(result)
                    completed += 1
            except Exception as e:
                logger.error(f"Review task failed: {e}")
                reviewed_runs[run_idx]["findings"].append({
                    "prompt_key": prompt_key,
                    "case_id": case_id,
                    "group_name": "unknown",
                    "original_evidence": "",
                    "original_remark": "",
                    "review_verdict": "uncertain",
                    "review_reasoning": f"复核任务失败: {str(e)}",
                    "confidence": 0.0,
                })
                completed += 1

    print(f"  复核完成: {completed}/{len(all_tasks)}")

    return reviewed_runs


def format_review_summary(reviewed_runs: list[dict]) -> str:
    """
    Generate a summary of review results.

    Args:
        reviewed_runs: List of reviewed run dicts

    Returns:
        Markdown summary string
    """
    lines = []
    lines.append("## 复核结果汇总")
    lines.append("")

    total_confirmed = 0
    total_overturned = 0
    total_uncertain = 0
    total_cases = 0

    # Group by run_index
    for run in reviewed_runs:
        run_idx = run.get("run_index", 0)
        findings = run.get("findings", [])

        if not findings:
            continue

        lines.append(f"### 第 {run_idx + 1} 轮评估复核")
        lines.append("")

        confirmed = sum(1 for f in findings if f.get("review_verdict") == "confirmed")
        overturned = sum(1 for f in findings if f.get("review_verdict") == "overturned")
        uncertain = sum(1 for f in findings if f.get("review_verdict") == "uncertain")
        total = len(findings)

        total_confirmed += confirmed
        total_overturned += overturned
        total_uncertain += uncertain
        total_cases += total

        lines.append(f"- 确认: {confirmed} ({confirmed/total*100:.1f}%)")
        lines.append(f"- 推翻: {overturned} ({overturned/total*100:.1f}%)")
        lines.append(f"- 不确定: {uncertain} ({uncertain/total*100:.1f}%)")
        lines.append("")

    if total_cases > 0:
        lines.append("### 整体统计")
        lines.append("")
        lines.append(f"- 复核总数: {total_cases}")
        lines.append(f"- 确认率: {total_confirmed/total_cases*100:.1f}%")
        lines.append(f"- 推翻率: {total_overturned/total_cases*100:.1f}%")
        lines.append(f"- 不确定率: {total_uncertain/total_cases*100:.1f}%")

    return "\n".join(lines)
