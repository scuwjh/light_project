"""
Reliability evaluation logic.

Compares ground truth (human check) against agent reports to compute
precision, recall, and F1 metrics.
"""

from __future__ import annotations

import json
import logging
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from pydantic import ValidationError

from src.schema.canonical import CanonicalSchema, Finding
from .config import OUTPUTS_DIR

logger = logging.getLogger(__name__)


def load_canonical_report(file_path: Path | str) -> CanonicalSchema:
    """
    Load and validate canonical JSON report.

    Args:
        file_path: Path to canonical JSON file

    Returns:
        CanonicalSchema object

    Raises:
        FileNotFoundError: If file doesn't exist
        ValidationError: If JSON doesn't match canonical schema
        json.JSONDecodeError: If invalid JSON
    """
    path = Path(file_path)
    if not path.exists():
        raise FileNotFoundError(f"Report file not found: {path}")

    with open(path, "r", encoding="utf-8") as f:
        data = json.load(f)

    try:
        canonical = CanonicalSchema(**data)
        logger.info(f"[ReliabilityEval] Loaded canonical report: {path.name}")
        return canonical
    except ValidationError as e:
        logger.error(f"[ReliabilityEval] Invalid canonical schema: {e}")
        raise


def extract_finding_keys(
    canonical: CanonicalSchema,
    match_level: str,
    prompt_keys: list[str] | None = None,
) -> set[tuple]:
    """
    Extract match keys from findings in canonical report.

    Args:
        canonical: CanonicalSchema object
        match_level: "case_tag" or "case_only"
        prompt_keys: Optional filter for specific rules

    Returns:
        Set of tuples representing match keys
        - case_tag: (rule_id, file_id, case_id, tag)
        - case_only: (rule_id, file_id, case_id)
    """
    keys = set()

    for file_report in canonical.files:
        file_id = file_report.file_id

        for rule_result in file_report.rule_results:
            rule_id = rule_result.rule_id

            # Filter by prompt_keys if specified
            if prompt_keys and rule_id not in prompt_keys:
                continue

            for finding in rule_result.findings:
                case_id = finding.case_id or "unknown"

                if match_level == "case_tag":
                    key = (rule_id, file_id, case_id, finding.tag)
                elif match_level == "case_only":
                    key = (rule_id, file_id, case_id)
                else:
                    raise ValueError(f"Invalid match_level: {match_level}")

                keys.add(key)

    logger.info(f"[ReliabilityEval] Extracted {len(keys)} keys (match_level={match_level})")
    return keys


def compute_metrics(gt_keys: set[tuple], pr_keys: set[tuple]) -> dict[str, Any]:
    """
    Compute TP, FP, FN, precision, recall, F1.

    Args:
        gt_keys: Ground truth keys
        pr_keys: Predicted (agent) keys

    Returns:
        Dict with metrics: tp, fp, fn, precision, recall, f1
    """
    tp_keys = gt_keys & pr_keys  # Intersection
    fp_keys = pr_keys - gt_keys  # In prediction but not in ground truth
    fn_keys = gt_keys - pr_keys  # In ground truth but not in prediction

    tp = len(tp_keys)
    fp = len(fp_keys)
    fn = len(fn_keys)

    # Compute precision, recall, F1
    precision = tp / (tp + fp) if (tp + fp) > 0 else 0.0
    recall = tp / (tp + fn) if (tp + fn) > 0 else 0.0
    f1 = 2 * precision * recall / (precision + recall) if (precision + recall) > 0 else 0.0

    return {
        "tp": tp,
        "fp": fp,
        "fn": fn,
        "precision": round(precision, 3),
        "recall": round(recall, 3),
        "f1": round(f1, 3),
        "tp_keys": tp_keys,
        "fp_keys": fp_keys,
        "fn_keys": fn_keys,
    }


def group_metrics_by_dimension(
    gt_canonical: CanonicalSchema,
    pr_canonical: CanonicalSchema,
    match_level: str,
    prompt_keys: list[str] | None = None,
) -> dict[str, Any]:
    """
    Group metrics by different dimensions.

    Args:
        gt_canonical: Ground truth canonical report
        pr_canonical: Predicted (agent) canonical report
        match_level: "case_tag" or "case_only"
        prompt_keys: Optional filter for specific rules

    Returns:
        Dict with overall, by_prompt_key, and by_file metrics
    """
    # Overall metrics
    gt_keys_all = extract_finding_keys(gt_canonical, match_level, prompt_keys)
    pr_keys_all = extract_finding_keys(pr_canonical, match_level, prompt_keys)
    overall_metrics = compute_metrics(gt_keys_all, pr_keys_all)

    # By prompt_key (rule_id)
    by_prompt_key = {}
    all_rule_ids = set()

    for file_report in gt_canonical.files:
        for rule_result in file_report.rule_results:
            all_rule_ids.add(rule_result.rule_id)

    for file_report in pr_canonical.files:
        for rule_result in file_report.rule_results:
            all_rule_ids.add(rule_result.rule_id)

    # Filter by prompt_keys if specified
    if prompt_keys:
        all_rule_ids = all_rule_ids & set(prompt_keys)

    for rule_id in all_rule_ids:
        gt_keys = extract_finding_keys(gt_canonical, match_level, [rule_id])
        pr_keys = extract_finding_keys(pr_canonical, match_level, [rule_id])
        metrics = compute_metrics(gt_keys, pr_keys)
        # Remove key sets from output (too verbose)
        by_prompt_key[rule_id] = {k: v for k, v in metrics.items() if not k.endswith("_keys")}

    # By file_id
    by_file = {}
    all_file_ids = set()

    for file_report in gt_canonical.files:
        all_file_ids.add(file_report.file_id)

    for file_report in pr_canonical.files:
        all_file_ids.add(file_report.file_id)

    for file_id in all_file_ids:
        # Extract keys for this specific file
        gt_keys = set()
        pr_keys = set()

        for file_report in gt_canonical.files:
            if file_report.file_id == file_id:
                for rule_result in file_report.rule_results:
                    if prompt_keys and rule_result.rule_id not in prompt_keys:
                        continue
                    for finding in rule_result.findings:
                        case_id = finding.case_id or "unknown"
                        if match_level == "case_tag":
                            key = (rule_result.rule_id, file_id, case_id, finding.tag)
                        else:
                            key = (rule_result.rule_id, file_id, case_id)
                        gt_keys.add(key)

        for file_report in pr_canonical.files:
            if file_report.file_id == file_id:
                for rule_result in file_report.rule_results:
                    if prompt_keys and rule_result.rule_id not in prompt_keys:
                        continue
                    for finding in rule_result.findings:
                        case_id = finding.case_id or "unknown"
                        if match_level == "case_tag":
                            key = (rule_result.rule_id, file_id, case_id, finding.tag)
                        else:
                            key = (rule_result.rule_id, file_id, case_id)
                        pr_keys.add(key)

        metrics = compute_metrics(gt_keys, pr_keys)
        by_file[file_id] = {k: v for k, v in metrics.items() if not k.endswith("_keys")}

    return {
        "overall": {k: v for k, v in overall_metrics.items() if not k.endswith("_keys")},
        "by_prompt_key": by_prompt_key,
        "by_file": by_file,
        "overall_keys": overall_metrics,  # Keep for example extraction
    }


def extract_examples(
    fp_keys: set[tuple],
    fn_keys: set[tuple],
    gt_canonical: CanonicalSchema,
    pr_canonical: CanonicalSchema,
    top_n: int = 5,
) -> dict[str, list[dict]]:
    """
    Extract top N FP and FN examples with evidence.

    Args:
        fp_keys: False positive keys
        fn_keys: False negative keys
        gt_canonical: Ground truth canonical report
        pr_canonical: Predicted canonical report
        top_n: Number of examples to extract

    Returns:
        Dict with "fp" and "fn" lists of example dicts
    """
    fp_examples = []
    fn_examples = []

    # Build finding lookup maps
    pr_findings_map = _build_finding_map(pr_canonical)
    gt_findings_map = _build_finding_map(gt_canonical)

    # Extract FP examples (in prediction but not in ground truth)
    for key in list(fp_keys)[:top_n]:
        finding = pr_findings_map.get(key)
        if finding:
            fp_examples.append({
                "key": list(key),
                "finding": finding.model_dump(mode="json"),
                "reason": "Agent detected but not in ground truth (false positive)",
            })

    # Extract FN examples (in ground truth but not in prediction)
    for key in list(fn_keys)[:top_n]:
        finding = gt_findings_map.get(key)
        if finding:
            fn_examples.append({
                "key": list(key),
                "finding": finding.model_dump(mode="json"),
                "reason": "In ground truth but agent missed (false negative)",
            })

    return {
        "fp": fp_examples,
        "fn": fn_examples,
    }


def _build_finding_map(canonical: CanonicalSchema) -> dict[tuple, Finding]:
    """
    Build a map from match keys to Finding objects.

    Args:
        canonical: CanonicalSchema object

    Returns:
        Dict mapping keys to Finding objects
    """
    finding_map = {}

    for file_report in canonical.files:
        file_id = file_report.file_id

        for rule_result in file_report.rule_results:
            rule_id = rule_result.rule_id

            for finding in rule_result.findings:
                case_id = finding.case_id or "unknown"
                # Store both case_tag and case_only keys
                key_case_tag = (rule_id, file_id, case_id, finding.tag)
                key_case_only = (rule_id, file_id, case_id)

                finding_map[key_case_tag] = finding
                finding_map[key_case_only] = finding

    return finding_map


def reliability_eval_node(state: dict) -> dict:
    """
    Main reliability evaluation node.

    Reads ground truth and agent reports, computes metrics, and generates reports.

    Args:
        state: Graph state containing 'reliability_params'

    Returns:
        Updated state with evaluation results
    """
    params = state.get("reliability_params", {})

    if not params:
        return {
            **state,
            "errors": state.get("errors", []) + ["No reliability_params found in state"],
        }

    try:
        # Load reports
        gt_path = Path(params["ground_truth_file"])
        pr_path = Path(params["agent_report_file"])

        logger.info(f"[ReliabilityEval] Loading ground truth: {gt_path}")
        logger.info(f"[ReliabilityEval] Loading agent report: {pr_path}")

        gt_canonical = load_canonical_report(gt_path)
        pr_canonical = load_canonical_report(pr_path)

        # Extract parameters
        match_level = params.get("match_level", "case_tag")
        prompt_keys = params.get("prompt_keys")

        # Compute metrics
        logger.info(f"[ReliabilityEval] Computing metrics (match_level={match_level})")
        grouped_metrics = group_metrics_by_dimension(
            gt_canonical, pr_canonical, match_level, prompt_keys
        )

        # Extract examples
        overall_keys = grouped_metrics["overall_keys"]
        examples = extract_examples(
            overall_keys["fp_keys"],
            overall_keys["fn_keys"],
            gt_canonical,
            pr_canonical,
            top_n=5,
        )

        # Build result
        result = {
            "task_type": "evaluate_reliability",
            "ground_truth_path": str(gt_path),
            "agent_report_path": str(pr_path),
            "match_level": match_level,
            "prompt_keys": prompt_keys,
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "overall": grouped_metrics["overall"],
            "by_prompt_key": grouped_metrics["by_prompt_key"],
            "by_file": grouped_metrics["by_file"],
            "examples": examples,
            "warnings": [],
            "issues": [],
        }

        # Generate reports
        output_dir = OUTPUTS_DIR / "reliability_reports"
        output_dir.mkdir(exist_ok=True)

        timestamp_str = datetime.now().strftime("%Y%m%d_%H%M%S")
        json_path = output_dir / f"reliability_report_{timestamp_str}.json"
        md_path = output_dir / f"reliability_report_{timestamp_str}.md"

        # Write JSON
        with open(json_path, "w", encoding="utf-8") as f:
            json.dump(result, f, ensure_ascii=False, indent=2)

        logger.info(f"[ReliabilityEval] JSON report saved: {json_path}")

        # Write Markdown
        md_content = _render_markdown_report(result)
        with open(md_path, "w", encoding="utf-8") as f:
            f.write(md_content)

        logger.info(f"[ReliabilityEval] Markdown report saved: {md_path}")

        return {
            **state,
            "reliability_result": result,
            "output_files": {
                "json": str(json_path),
                "markdown": str(md_path),
            },
        }

    except Exception as e:
        logger.error(f"[ReliabilityEval] Evaluation failed: {e}", exc_info=True)
        return {
            **state,
            "errors": state.get("errors", []) + [f"Reliability evaluation failed: {str(e)}"],
        }


def _render_markdown_report(result: dict) -> str:
    """
    Render reliability evaluation result as Markdown.

    Args:
        result: Evaluation result dict

    Returns:
        Markdown string
    """
    lines = []

    # Header
    lines.append("# Reliability Evaluation Report")
    lines.append("")
    lines.append(f"**Generated**: {result['timestamp']}")
    lines.append(f"**Match Level**: {result['match_level']}")
    lines.append("")

    # Files
    lines.append("## Files Compared")
    lines.append("")
    lines.append(f"- **Ground Truth**: `{Path(result['ground_truth_path']).name}`")
    lines.append(f"- **Agent Report**: `{Path(result['agent_report_path']).name}`")
    lines.append("")

    # Overall metrics
    overall = result["overall"]
    lines.append("## Overall Metrics")
    lines.append("")
    lines.append("| Metric | Value |")
    lines.append("|--------|-------|")
    lines.append(f"| True Positives (TP) | {overall['tp']} |")
    lines.append(f"| False Positives (FP) | {overall['fp']} |")
    lines.append(f"| False Negatives (FN) | {overall['fn']} |")
    lines.append(f"| **Precision** | **{overall['precision']:.1%}** |")
    lines.append(f"| **Recall** | **{overall['recall']:.1%}** |")
    lines.append(f"| **F1 Score** | **{overall['f1']:.3f}** |")
    lines.append("")

    # By prompt key
    if result["by_prompt_key"]:
        lines.append("## Metrics by Rule")
        lines.append("")
        lines.append("| Rule | TP | FP | FN | Precision | Recall | F1 |")
        lines.append("|------|----|----|----|-----------| -------|-----|")
        for rule_id, metrics in result["by_prompt_key"].items():
            lines.append(
                f"| {rule_id} | {metrics['tp']} | {metrics['fp']} | {metrics['fn']} | "
                f"{metrics['precision']:.1%} | {metrics['recall']:.1%} | {metrics['f1']:.3f} |"
            )
        lines.append("")

    # By file
    if result["by_file"]:
        lines.append("## Metrics by File")
        lines.append("")
        lines.append("| File | TP | FP | FN | Precision | Recall | F1 |")
        lines.append("|------|----|----|----|-----------| -------|-----|")
        for file_id, metrics in result["by_file"].items():
            lines.append(
                f"| {file_id} | {metrics['tp']} | {metrics['fp']} | {metrics['fn']} | "
                f"{metrics['precision']:.1%} | {metrics['recall']:.1%} | {metrics['f1']:.3f} |"
            )
        lines.append("")

    # Examples
    examples = result.get("examples", {})

    if examples.get("fp"):
        lines.append("## False Positive Examples (Top 5)")
        lines.append("")
        lines.append("Agent detected these findings but they are NOT in ground truth:")
        lines.append("")
        for i, ex in enumerate(examples["fp"], 1):
            finding = ex["finding"]
            lines.append(f"### FP {i}: {finding.get('tag', 'N/A')}")
            lines.append(f"- **Key**: `{ex['key']}`")
            lines.append(f"- **Case ID**: {finding.get('case_id', 'N/A')}")
            lines.append(f"- **Description**: {finding.get('description', 'N/A')}")
            lines.append(f"- **Reasoning**: {finding.get('reasoning', 'N/A')[:200]}...")
            lines.append("")

    if examples.get("fn"):
        lines.append("## False Negative Examples (Top 5)")
        lines.append("")
        lines.append("Ground truth contains these findings but agent MISSED them:")
        lines.append("")
        for i, ex in enumerate(examples["fn"], 1):
            finding = ex["finding"]
            lines.append(f"### FN {i}: {finding.get('tag', 'N/A')}")
            lines.append(f"- **Key**: `{ex['key']}`")
            lines.append(f"- **Case ID**: {finding.get('case_id', 'N/A')}")
            lines.append(f"- **Description**: {finding.get('description', 'N/A')}")
            lines.append(f"- **Reasoning**: {finding.get('reasoning', 'N/A')[:200]}...")
            lines.append("")

    # Recommendations
    lines.append("## Recommendations")
    lines.append("")

    precision = overall["precision"]
    recall = overall["recall"]

    if precision < 0.8:
        lines.append(f"- ⚠️ **Low Precision ({precision:.1%})**: Agent is generating too many false positives. "
                    "Review detection thresholds or rule definitions.")
    if recall < 0.8:
        lines.append(f"- ⚠️ **Low Recall ({recall:.1%})**: Agent is missing findings. "
                    "Check if rules are too strict or missing edge cases.")
    if precision >= 0.9 and recall >= 0.9:
        lines.append("- ✅ **Excellent Performance**: Both precision and recall are high.")

    lines.append("")

    return "\n".join(lines)
