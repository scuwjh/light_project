"""
Simplified finalization logic for evaluation results.

Outputs a minimal JSON format with query, intent params, and evaluation results.
"""

from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any

from .config import EVAL_RUNS_DIR, RULE_NAME_MAP


logger = logging.getLogger(__name__)


def _normalize_case_id(case_id: str) -> str:
    """Normalize case_id to extract the number between first and second underscores.

    Example: conversation_011_20260126_183228_501 -> 011
    """
    import re
    # Extract the number between conversation_ and the next underscore
    match = re.search(r'conversation_(\d+)_\d+_\d+', case_id.strip())
    if match:
        return match.group(1)
    # Fallback: try other patterns
    match = re.search(r'_(\d+)_\d+_\d+$', case_id.strip())
    if match:
        return match.group(1)
    # Final fallback: strip leading zeros from whatever remains
    return re.sub(r'^(conversation_|case_|order_)?0*', '', case_id.strip())


def simplify_finalize(
    state: dict[str, Any],
    output_dir: Path | None = None,
) -> dict[str, Any]:
    """
    Generate simplified evaluation report.

    Args:
        state: Agent state containing all evaluation data
        output_dir: Output directory for reports (uses EVAL_RUNS_DIR if None)

    Returns:
        Dict with report paths and simplified results
    """
    if output_dir is None:
        output_dir = EVAL_RUNS_DIR

    # Ensure output directory exists
    output_dir.mkdir(parents=True, exist_ok=True)

    # Generate run_id
    prompt_keys = state.get("prompt_keys", [])
    file_name = state.get("selected_file", "unknown")

    # Handle multiple rules in naming
    if len(prompt_keys) == 1:
        rule_name = prompt_keys[0]
        rule_name_cn = RULE_NAME_MAP.get(rule_name, rule_name)
    else:
        # For multiple rules, use concatenated Chinese names
        rule_names_cn = [RULE_NAME_MAP.get(pk, pk) for pk in prompt_keys]
        rule_name_cn = "+".join(rule_names_cn)

    clean_file_name = file_name.replace('.txt', '').replace('batch_', '').replace('1.6.9B_', '')

    # Find next available number
    prefix = f"{rule_name_cn}+{clean_file_name}+"
    existing_numbers = []

    if output_dir.exists():
        for file_path in output_dir.glob(f"{prefix}*.json"):
            stem = file_path.stem
            if stem.startswith(prefix):
                try:
                    num_str = stem[len(prefix):]
                    existing_numbers.append(int(num_str))
                except ValueError:
                    continue

    next_num = max(existing_numbers, default=0) + 1
    run_id = f"{prefix}{next_num}"

    # Build intent_params
    eval_mode = state.get("evaluation_mode")
    if hasattr(eval_mode, 'value'):
        eval_mode = eval_mode.value
    else:
        eval_mode = str(eval_mode)

    # Count total conversations from order file
    cases = state.get("cases", [])
    total_conversations = len(cases) if cases else 0

    intent_params = {
        "file_name": file_name,
        "prompt_keys": prompt_keys,
        "evaluation_mode": eval_mode,
        "evaluation_count": state.get("evaluation_count", 1),
        "conversation_id": state.get("conversation_id"),
        "total_conversations": total_conversations,
    }

    # Build evaluations list
    all_judge_outputs = state.get("all_judge_outputs", [])
    reviewed_outputs = state.get("reviewed_outputs", [])

    evaluations = []

    for run_idx, judge_outputs in enumerate(all_judge_outputs):
        eval_entry = {
            "run_index": run_idx,
            "judge_outputs": {},  # Store outputs for all rules
            "review_results": [],
        }

        # Store outputs for all rules
        for prompt_key in prompt_keys:
            if prompt_key in judge_outputs:
                output = judge_outputs[prompt_key]
                if hasattr(output, 'content'):
                    content = output.content
                elif isinstance(output, dict):
                    content = output.get("content", str(output))
                else:
                    content = str(output)
                eval_entry["judge_outputs"][prompt_key] = content

        # Get review results for this run
        if run_idx < len(reviewed_outputs):
            reviewed_run = reviewed_outputs[run_idx]
            findings = reviewed_run.get("findings", [])

            for finding in findings:
                # findings already have prompt_key from review.py, use that
                eval_entry["review_results"].append({
                    "case_id": _normalize_case_id(finding.get("case_id", "")),
                    "prompt_key": finding.get("prompt_key", ""),  # Use from finding
                    "group_name": finding.get("group_name", ""),
                    "original_evidence": finding.get("original_evidence", ""),
                    "original_remark": finding.get("original_remark", ""),
                    "review_verdict": finding.get("review_verdict", ""),
                    "review_reasoning": finding.get("review_reasoning", ""),
                    "confidence": finding.get("confidence", 0),
                })

        evaluations.append(eval_entry)

    # Build simplified result
    result = {
        "query": state.get("query", ""),
        "intent_params": intent_params,
        "evaluations": evaluations,
    }

    # Write JSON report
    json_path = output_dir / f"{run_id}.json"
    json_path.write_text(
        json.dumps(result, ensure_ascii=False, indent=2),
        encoding="utf-8"
    )
    logger.info(f"简化JSON报告已写入: {json_path}")

    return {
        "final_report_json_path": str(json_path),
        "run_id": run_id,
        "simplified_results": result,
    }
