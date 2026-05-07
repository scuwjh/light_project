"""
Finalize logic and report generation.

Handles canonical schema output and Markdown/JSON report generation.
"""

from __future__ import annotations

import json
import logging
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, TypedDict
from uuid import uuid4

from .config import EvaluationMode, RULE_NAME_MAP


logger = logging.getLogger(__name__)


def _generate_run_id(
    prompt_keys: list[str],
    file_name: str,
    output_dir: Path,
) -> str:
    """
    Generate run ID based on Chinese rule name + file name + number.

    Format: {中文规则名}+{文件名}+{数字}
    Example: 时间框架+batch_healux+1

    Args:
        prompt_keys: List of prompt keys (rules) evaluated
        file_name: File name being evaluated
        output_dir: Output directory to check for existing files

    Returns:
        Generated run_id
    """
    # Get Chinese rule name (use first rule if multiple)
    rule_key = prompt_keys[0] if prompt_keys else "unknown"
    rule_name_cn = RULE_NAME_MAP.get(rule_key, rule_key)

    # Clean file name (remove extension)
    clean_file_name = file_name.replace('.txt', '').replace('batch_', '').replace('1.6.9B_', '')

    # Find next available number
    prefix = f"{rule_name_cn}+{clean_file_name}+"
    existing_numbers = []

    if output_dir.exists():
        for file_path in output_dir.glob(f"{prefix}*.json"):
            # Extract number from filename
            stem = file_path.stem  # Remove .json extension
            if stem.startswith(prefix):
                try:
                    num_str = stem[len(prefix):]
                    existing_numbers.append(int(num_str))
                except ValueError:
                    continue

    # Get next number
    next_num = max(existing_numbers, default=0) + 1

    return f"{prefix}{next_num}"


class FinalizeResult(TypedDict):
    """Result of finalize operation."""
    final_report_json_path: str
    final_report_md_path: str
    run_id: str
    canonical_results: dict[str, Any]


def _get_schema_classes():
    """Lazy import schema classes to avoid circular imports."""
    from ..schema.canonical import (
        CanonicalSchema, FileReport, RuleResult, RunInfo, create_run_info,
        Severity, Judgement, Granularity, RawOutput, Finding, Evidence
    )
    return CanonicalSchema, FileReport, RuleResult, RunInfo, create_run_info, Severity, Judgement, Granularity, RawOutput, Finding, Evidence


def _get_findings_from_review_run(reviewed_run) -> list:
    """Extract findings list from either dict or ReviewedRun object."""
    if hasattr(reviewed_run, 'findings'):
        # It's a ReviewedRun object
        return reviewed_run.findings
    elif isinstance(reviewed_run, dict):
        return reviewed_run.get("findings", [])
    return []


def finalize_with_canonical(
    all_judge_outputs: list[dict[str, Any]],
    reviewed_outputs: list,
    state: dict[str, Any],
    output_dir: Path,
) -> FinalizeResult:
    """
    Generate final reports using canonical schema.

    Args:
        all_judge_outputs: List of judge outputs from each evaluation run
        reviewed_outputs: List of reviewed outputs (can be dict or ReviewedRun objects)
        state: Agent state
        output_dir: Output directory for reports

    Returns:
        FinalizeResult with paths and schema
    """
    CanonicalSchema, FileReport, RuleResult, RunInfo, create_run_info, Severity, Judgement, Granularity, RawOutput, Finding, Evidence = _get_schema_classes()

    # Generate run ID using new naming format: {中文规则名}+{文件名}+{数字}
    prompt_keys = state.get("prompt_keys", [])
    run_id = _generate_run_id(prompt_keys, state["selected_file"], output_dir)

    # Get mode strings safely
    eval_mode = state["evaluation_mode"].value if hasattr(state["evaluation_mode"], 'value') else str(state["evaluation_mode"])

    # Create RunInfo
    run_info = create_run_info(
        run_id=run_id,
        query=state.get("query", ""),
        evaluation_mode=eval_mode,
        evaluation_count=state["evaluation_count"],
    )

    # Build rule results from judge outputs with review integration
    rule_results = _build_rule_results(all_judge_outputs, prompt_keys, reviewed_outputs)

    # Create FileReport
    file_id = state["selected_file"].replace('.txt', '').replace('.', '_')
    file_path = state.get("file_map", {}).get(state["selected_file"]) if state.get("file_map") else None

    file_report = FileReport(
        file_id=file_id,
        file_name=state["selected_file"],
        file_path=file_path,
        total_cases=len(state.get("cases", [])),
        rule_results=rule_results,
    )

    # Add file summary
    file_report.file_summary = _build_file_summary(rule_results, reviewed_outputs)

    # Create CanonicalSchema
    canonical = CanonicalSchema(
        run_info=run_info,
        files=[file_report],
        warnings=state.get("warnings", []),
    )

    # Ensure output directory
    output_dir.mkdir(parents=True, exist_ok=True)

    # Write JSON report
    json_path = output_dir / f"{run_id}.json"
    json_path.write_text(
        json.dumps(canonical.model_dump(mode="json"), ensure_ascii=False, indent=2),
        encoding="utf-8"
    )
    logger.info(f"JSON 报告已写入: {json_path}")

    # Generate and write Markdown report
    from ..report import render_markdown_report
    markdown_content = render_markdown_report(canonical)
    md_path = output_dir / f"{run_id}.md"
    md_path.write_text(markdown_content, encoding="utf-8")
    logger.info(f"Markdown 报告已写入: {md_path}")

    return {
        "final_report_json_path": str(json_path),
        "final_report_md_path": str(md_path),
        "run_id": run_id,
        "canonical_results": canonical.model_dump(mode="json"),
    }


def _build_rule_results(
    all_judge_outputs: list[dict[str, Any]],
    prompt_keys: list[str],
    reviewed_outputs: list,
) -> list:
    """
    Build rule results from judge outputs with per-run review integration.

    Each judge run has its corresponding review result, and findings are
    created with both original judgment and review information.
    """
    CanonicalSchema, FileReport, RuleResult, RunInfo, create_run_info, Severity, Judgement, Granularity, RawOutput, Finding, Evidence = _get_schema_classes()

    rule_results = []

    for prompt_key in prompt_keys:
        rule_name = RULE_NAME_MAP.get(prompt_key, prompt_key)

        # Collect raw outputs for this rule across all runs
        raw_outputs = []
        for run_idx, outputs in enumerate(all_judge_outputs):
            if prompt_key not in outputs:
                continue

            output = outputs[prompt_key]
            # Convert to dict format
            if hasattr(output, 'model_dump'):
                content = output.model_dump()
            else:
                content = output if isinstance(output, dict) else {"content": str(output)}

            judge_text = content.get("content", str(content))

            # Get corresponding review result for this run
            review_info = None
            if run_idx < len(reviewed_outputs):
                reviewed_run = reviewed_outputs[run_idx]
                findings = _get_findings_from_review_run(reviewed_run)

                # Find findings for this prompt_key
                for f in findings:
                    f_prompt = f.get("prompt_key", "") if isinstance(f, dict) else getattr(f, 'prompt_key', "") if hasattr(f, 'prompt_key') else ""
                    if f_prompt == prompt_key:
                        review_info = f
                        break

            # Build raw output with review info
            raw_output = RawOutput(
                run_index=run_idx,
                text=judge_text,
                extra={
                    "review": review_info if review_info else None
                }
            )
            raw_outputs.append(raw_output)

        # Create basic rule result
        rule_result = RuleResult(
            rule_id=prompt_key,
            rule_name=rule_name,
            granularity=Granularity.FILE,
            raw_outputs=raw_outputs,
        )

        # Build findings with review information
        findings = []
        finding_idx = 0

        for run_idx, reviewed_run in enumerate(reviewed_outputs):
            findings_list = _get_findings_from_review_run(reviewed_run)

            for f in findings_list:
                # Get prompt_key from dict or object
                f_prompt_key = f.get("prompt_key", "") if isinstance(f, dict) else getattr(f, 'prompt_key', "") if hasattr(f, 'prompt_key') else ""
                if f_prompt_key != prompt_key:
                    continue

                # Extract fields from dict or object
                if isinstance(f, dict):
                    f_case_id = f.get("case_id", "")
                    f_group_name = f.get("group_name", "")
                    f_evidence = f.get("original_evidence", "")
                    f_remark = f.get("original_remark", "")
                    f_verdict = f.get("review_verdict", "")
                    f_reasoning = f.get("review_reasoning", "")
                    f_confidence = f.get("confidence", 0.0)
                else:
                    f_case_id = getattr(f, 'case_id', "")
                    f_group_name = getattr(f, 'group_name', "")
                    f_evidence = getattr(f, 'original_evidence', "")
                    f_remark = getattr(f, 'original_remark', "")
                    f_verdict = getattr(f, 'review_verdict', "")
                    f_reasoning = getattr(f, 'review_reasoning', "")
                    f_confidence = getattr(f, 'confidence', 0.0)

                # Create finding with review field
                finding = Finding(
                    finding_id=f"{prompt_key}_{run_idx}_{finding_idx}",
                    tag=f"{prompt_key}.{f_group_name or 'unknown'}",
                    case_id=f_case_id,
                    description=f_remark,
                    confidence=f_confidence / 100.0 if f_confidence > 1 else f_confidence,
                    review={
                        "run_index": run_idx,
                        "prompt_key": prompt_key,
                        "original_verdict": f_group_name,
                        "original_evidence": f_evidence,
                        "review_verdict": f_verdict,
                        "review_reasoning": f_reasoning,
                        "review_confidence": f_confidence,
                    }
                )
                findings.append(finding)
                finding_idx += 1

        if findings:
            rule_result.findings = findings

        rule_results.append(rule_result)

    return rule_results


def _build_file_summary(
    rule_results: list,
    reviewed_outputs: list,
) -> dict[str, Any]:
    """Build file-level summary with review statistics."""
    summary = {}

    # Count total raw outputs
    total_runs = 0
    for rule_result in rule_results:
        total_runs += len(rule_result.raw_outputs)

    summary["total_evaluations"] = total_runs
    summary["total_rules"] = len(rule_results)

    # Add review statistics
    total_confirmed = 0
    total_overturned = 0
    total_uncertain = 0
    total_reviewed = 0

    for reviewed_run in reviewed_outputs:
        findings_list = _get_findings_from_review_run(reviewed_run)

        for f in findings_list:
            total_reviewed += 1
            verdict = f.get("review_verdict", "") if isinstance(f, dict) else getattr(f, 'review_verdict', "") if hasattr(f, 'review_verdict') else ""
            if verdict == "confirmed":
                total_confirmed += 1
            elif verdict == "overturned":
                total_overturned += 1
            else:
                total_uncertain += 1

    if total_reviewed > 0:
        summary["review_stats"] = {
            "total_reviewed": total_reviewed,
            "confirmed": total_confirmed,
            "overturned": total_overturned,
            "uncertain": total_uncertain,
            "confirmed_rate": round(total_confirmed / total_reviewed * 100, 1),
            "overturned_rate": round(total_overturned / total_reviewed * 100, 1),
            "uncertain_rate": round(total_uncertain / total_reviewed * 100, 1),
        }

    return summary
