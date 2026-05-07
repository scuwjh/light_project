"""
Legacy compatibility code.

Contains deprecated/legacy functions that are kept for backward compatibility.
These are NOT used by the main workflow but may be referenced in tests or fallbacks.
"""

from __future__ import annotations

import logging
from typing import Any

from .config import (
    EvaluationType,
    EvaluationMode,
    PROMPT_REGISTRY,
    get_evaluation_type,
    RULE_NAME_MAP,
)

# Note: RuleResult is defined in src.schema.canonical, not used in legacy.py
# The legacy functions work with dicts, not RuleResult objects


logger = logging.getLogger(__name__)


# ==================== Legacy Report Generation ====================

def generate_markdown_report_legacy(final_conclusion: dict, query: str) -> str:
    """
    Legacy Markdown report generator (deprecated).

    This function is kept for fallback compatibility only.
    New code should use finalize_with_canonical and render_markdown_report.
    """
    from datetime import datetime, timezone

    lines = []

    lines.append("# 📊 评估报告")
    lines.append("")
    lines.append(f"**评估时间**: {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M:%S UTC')}")
    lines.append(f"**用户需求**: {query}")
    lines.append("")
    lines.append("---")
    lines.append("")

    # Configuration
    lines.append("## ⚙️ 评估配置")
    lines.append("")
    lines.append(f"- **评估模式**: {final_conclusion['evaluation_mode']}")
    lines.append(f"- **评估文件**: `{final_conclusion['file']}`")
    lines.append(f"- **评估标准**: {', '.join(final_conclusion['prompt_keys'])}")
    lines.append(f"- **评估次数**: {final_conclusion['evaluation_count']} 次")
    lines.append(f"- **聚合方法**: 直接输出（无聚合）")

    lines.append("")
    lines.append("---")
    lines.append("")

    # Summary
    lines.append("## 📈 统计摘要")
    lines.append("")

    violations_by_standard = final_conclusion.get('violations_by_standard', {})
    total_violations = 0
    for prompt_key, data in violations_by_standard.items():
        eval_type = get_evaluation_type(prompt_key)
        if isinstance(data, list):
            total_violations += len(data)
        elif isinstance(data, dict):
            violations = data.get('violations', [])
            total_violations += len(violations)

    lines.append(f"- **评估规则数**: {len(final_conclusion.get('prompt_keys', []))} 个")
    lines.append(f"- **评估次数**: {final_conclusion.get('evaluation_count', 0)} 次")
    lines.append(f"- **检测到问题**: {total_violations} 项")

    lines.append("")

    if total_violations == 0:
        lines.append("✅ **未发现违规行为**")
    else:
        lines.append(f"⚠️ **发现 {total_violations} 项违规行为，详见下文**")

    lines.append("")
    lines.append("---")
    lines.append("")

    # Detailed results
    lines.append("## 📋 详细结果")
    lines.append("")

    for prompt_key, data in violations_by_standard.items():
        eval_type = get_evaluation_type(prompt_key)
        rule_name = RULE_NAME_MAP.get(prompt_key, prompt_key)

        lines.append(f"### 📊 评估标准: {rule_name} ({prompt_key})")
        lines.append("")

        if isinstance(data, list) and data:
            lines.append(f"发现 **{len(data)}** 项问题")
            lines.append("")
            for item in data:
                lines.append(f"- **{item.get('tag', 'N/A')}**: {item.get('description', '')}")
            lines.append("")
        elif isinstance(data, dict):
            raw_outputs_count = data.get('raw_outputs_count', 0)
            lines.append(f"评估完成，原始输出数量: {raw_outputs_count}")
            if data.get('overall_analysis'):
                lines.append("")
                lines.append(f"**分析**: {data['overall_analysis']}")
            lines.append("")
        else:
            lines.append("未发现问题")
            lines.append("")

    # Warnings
    warnings = final_conclusion.get('warnings', [])
    if warnings:
        lines.append("---")
        lines.append("")
        lines.append("## ⚠️ 警告信息")
        lines.append("")
        for warning in warnings:
            lines.append(f"- {warning}")
        lines.append("")

    # Footer
    lines.append("---")
    lines.append("")
    lines.append("*本报告由自动评估系统生成（Legacy）*")
    lines.append("")

    return "\n".join(lines)


# ==================== Legacy Conclusion Generation ====================

def generate_legacy_conclusion(
    state: dict,
    canonical_results: dict[str, Any],
) -> dict[str, Any]:
    """
    Generate legacy conclusion format from canonical results.

    Used for backward compatibility.
    """
    eval_mode = state["evaluation_mode"].value if hasattr(state["evaluation_mode"], 'value') else str(state["evaluation_mode"])

    final_conclusion = {
        "evaluation_mode": eval_mode,
        "file": state["selected_file"],
        "prompt_keys": state["prompt_keys"],
        "evaluation_count": state["evaluation_count"],
        "aggregation_method": "direct",  # Simplified - no aggregation
    }

    # Convert canonical to legacy format
    violations_by_standard = {}

    # Handle both dict and object formats for canonical_results
    if isinstance(canonical_results, dict):
        for prompt_key, rule_result in canonical_results.items():
            findings = rule_result.get("findings", []) if isinstance(rule_result, dict) else []
            metrics = rule_result.get("metrics", []) if isinstance(rule_result, dict) else []
            overall_analysis = rule_result.get("overall_analysis", "") if isinstance(rule_result, dict) else ""

            violations = []
            for finding in findings:
                case_id = finding.get("case_id") if isinstance(finding, dict) else None
                if case_id:
                    violations.append({
                        "conversation_id": case_id,
                        "tag": finding.get("tag", ""),
                        "description": finding.get("description", ""),
                    })

            if metrics or overall_analysis:
                violations_by_standard[prompt_key] = {
                    "metrics": {m.get("name") if isinstance(m, dict) else m.name: m.get("value") if isinstance(m, dict) else m.value for m in metrics},
                    "overall_analysis": overall_analysis,
                    "violations": violations,
                }
            else:
                violations_by_standard[prompt_key] = violations

    final_conclusion["violations_by_standard"] = violations_by_standard

    if state.get("warnings"):
        final_conclusion["warnings"] = state["warnings"]

    return final_conclusion


def generate_legacy_conclusion_old(state: dict) -> dict[str, Any]:
    """
    Generate legacy conclusion using old parse_loop results.

    Fallback when canonical results are not available.
    """
    eval_mode = state["evaluation_mode"].value if hasattr(state["evaluation_mode"], 'value') else str(state["evaluation_mode"])

    final_conclusion = {
        "evaluation_mode": eval_mode,
        "file": state["selected_file"],
        "prompt_keys": state["prompt_keys"],
        "evaluation_count": state["evaluation_count"],
        "aggregation_method": "direct",  # Simplified - no aggregation
    }

    # Since we've simplified the workflow, generate basic violations_by_standard from all_judge_outputs
    all_judge_outputs = state.get("all_judge_outputs", [])
    prompt_keys = state["prompt_keys"]

    violations_by_standard = {}

    for prompt_key in prompt_keys:
        eval_type = get_evaluation_type(prompt_key)

        # Collect raw outputs for this rule
        raw_outputs = []
        for outputs in all_judge_outputs:
            if prompt_key in outputs:
                output = outputs[prompt_key]
                content = output.content if hasattr(output, 'content') else str(output)
                raw_outputs.append(content)

        if eval_type in (EvaluationType.QUALITY, EvaluationType.HYBRID):
            violations_by_standard[prompt_key] = {
                "raw_outputs_count": len(raw_outputs),
                "overall_analysis": "Raw outputs stored for reference",
            }
        else:
            violations_by_standard[prompt_key] = {
                "raw_outputs_count": len(raw_outputs),
            }

    final_conclusion["violations_by_standard"] = violations_by_standard

    if state.get("warnings"):
        final_conclusion["warnings"] = state["warnings"]

    return final_conclusion
