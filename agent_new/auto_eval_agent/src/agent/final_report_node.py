"""
Final Report Node - Generates comprehensive Markdown reports from evaluation results.

This module is integrated as the last node in the evaluation workflow,
automatically generating Markdown reports after each evaluation completes.
"""

import json
import re
import logging
from pathlib import Path
from typing import Any, TypedDict
from collections import Counter, defaultdict

from .config import EVAL_RUNS_DIR, REPORTS_DIR


logger = logging.getLogger(__name__)


# ==================== Helper Functions ====================

def normalize_case_id_for_display(case_id: str) -> str:
    """Simplify case_id for display by extracting the number between first and second underscores.

    Example: conversation_011_20260126_183228_501 -> 011
    """
    import re
    match = re.search(r'conversation_(\d+)_\d+_\d+', case_id.strip())
    if match:
        return match.group(1)
    return case_id


def normalize_case_id(case_id: str) -> str:
    """
    Normalize case ID for consistent matching across different formats.
    """
    if not case_id:
        return ""

    cleaned = case_id.strip()

    # Try to extract conversation_XXX pattern
    match = re.search(r'conversation[_-]?(\d+)', cleaned, re.IGNORECASE)
    if match:
        numeric_id = match.group(1)
        return numeric_id.lstrip('0') or '0'

    # Fallback: extract first digit sequence
    digits = re.findall(r'\d+', cleaned)
    if digits:
        return digits[0].lstrip('0') or '0'

    return cleaned.lower()


# ==================== Data Structures ====================

class CaseVote:
    """Voting result for a single case across multiple evaluation runs."""

    def __init__(self, case_id: str, labels: list[str], n_runs: int):
        self.case_id = case_id
        self.labels = labels
        self.n_runs = n_runs
        self.n_actual_votes = len(labels)

        counter = Counter(labels)
        self.majority_label = counter.most_common(1)[0][0] if labels else "Unknown"
        self.max_votes = counter[self.majority_label] if labels else 0
        self.agreement = self.max_votes / self.n_actual_votes if self.n_actual_votes > 0 else 0

        # Check for ties
        vote_counts = list(counter.values())
        self.has_tie = len([v for v in vote_counts if v == max(vote_counts)]) > 1 if vote_counts else False

        # Stability: Stable if more than half of total runs agree
        self.is_stable = (self.n_actual_votes > 0 and self.max_votes > self.n_runs / 2 and not self.has_tie)
        self.stability = "Stable" if self.is_stable else "Unstable"
        self.action = "Auto Accept" if self.is_stable else "Human Confirm"

        self.vote_distribution = ", ".join(
            f"{label}: {count}" for label, count in counter.most_common()
        )


class CaseInfo:
    """Complete information for a case including vote and review results."""

    def __init__(self, case_id: str, vote: CaseVote):
        self.case_id = case_id
        self.vote = vote
        # Store reviews keyed by group_name to show per-group review results
        self.reviews_by_group: dict[str, list[dict[str, Any]]] = defaultdict(list)
        self.evidence_samples: list[str] = []
        self.remark_samples: list[str] = []

    def add_review_result(self, review: dict[str, Any]):
        """Add a review result from one evaluation run.

        Reviews are stored by group_name so they can be displayed
        under the appropriate group in the report.
        """
        group_name = review.get("group_name", "")
        self.reviews_by_group[group_name].append(review)
        if review.get("original_evidence"):
            self.evidence_samples.append(review["original_evidence"])
        if review.get("original_remark"):
            self.remark_samples.append(review["original_remark"])

    def get_review_summary_for_group(self, group: str) -> dict[str, int]:
        """Get review verdict distribution for a specific group only."""
        verdicts = [r.get("review_verdict", "uncertain") for r in self.reviews_by_group.get(group, [])]
        return dict(Counter(verdicts))

    def get_all_review_summary(self) -> dict[str, int]:
        """Get review verdict distribution across all groups."""
        verdicts = []
        for reviews in self.reviews_by_group.values():
            verdicts.extend([r.get("review_verdict", "uncertain") for r in reviews])
        return dict(Counter(verdicts))

    def get_review_confidence_for_group(self, group: str) -> float:
        """Calculate average confidence for reviews of a specific group."""
        confidences = [r.get("confidence", 0) for r in self.reviews_by_group.get(group, [])]
        return sum(confidences) / len(confidences) if confidences else 0.0

    def get_all_review_confidence(self) -> float:
        """Calculate average confidence across all reviews."""
        all_confidences = []
        for reviews in self.reviews_by_group.values():
            all_confidences.extend([r.get("confidence", 0) for r in reviews])
        return sum(all_confidences) / len(all_confidences) if all_confidences else 0.0


# ==================== Parsing Functions ====================

def parse_cases_by_run(evaluations: list[dict[str, Any]]) -> dict[int, dict[str, str]]:
    """Parse judge outputs to extract case-to-group mappings for each run.

   直接从 review_results 中获取 case_id 和 group_name，不从 judge markdown 解析。
    """
    cases_by_run = {}

    for eval_run in evaluations:
        run_idx = eval_run.get("run_index", 0)
        review_results = eval_run.get("review_results", [])

        case_map = {}

        # 直接从 review_results 获取 case_id 和 group_name
        for review in review_results:
            raw_case_id = review.get("case_id", "")
            group_name = review.get("group_name", "")

            if not raw_case_id or not group_name:
                continue

            # Normalize case_id for consistent aggregation
            normalized_id = normalize_case_id(raw_case_id)
            if normalized_id:
                case_map[normalized_id] = group_name

        cases_by_run[run_idx] = case_map

    return cases_by_run


def extract_review_results(evaluations: list[dict[str, Any]]) -> dict[int, list[dict[str, Any]]]:
    """Extract review results for each run."""
    reviews_by_run = {}

    for eval_run in evaluations:
        run_idx = eval_run.get("run_index", 0)
        review_results = eval_run.get("review_results", [])
        reviews_by_run[run_idx] = review_results

    return reviews_by_run


def build_case_votes(cases_by_run: dict[int, dict[str, str]], n_runs: int) -> dict[str, CaseVote]:
    """Build voting results for all cases."""
    all_case_ids = set()
    for case_map in cases_by_run.values():
        all_case_ids.update(case_map.keys())

    case_votes = {}

    for case_id in all_case_ids:
        labels = []
        for run_idx in range(n_runs):
            case_map = cases_by_run.get(run_idx, {})
            if case_id in case_map:
                labels.append(case_map[case_id])

        case_votes[case_id] = CaseVote(case_id, labels, n_runs)

    return case_votes


def calculate_statistics(
    case_votes: dict[str, CaseVote],
    reviews_by_run: dict[int, list[dict[str, Any]]],
    cases_by_run: dict[int, dict[str, str]],
    n_runs: int,
    total_conversations: int = 0,
) -> dict[str, Any]:
    """Calculate comprehensive statistics."""
    # Use total_conversations from order file if provided, otherwise fallback to case_votes count
    total_cases = total_conversations if total_conversations > 0 else len(case_votes)
    stable_cases = sum(1 for v in case_votes.values() if v.is_stable)
    unstable_cases = total_cases - stable_cases

    label_counts = Counter(v.majority_label for v in case_votes.values())
    violation_cases = sum(count for label, count in label_counts.items() if label != "Clean")
    clean_cases = label_counts.get("Clean", 0)

    final_stats = {
        "total_cases": total_cases,
        "violation_cases": violation_cases,
        "clean_cases": clean_cases,
        "violation_rate": f"{violation_cases / total_cases * 100:.1f}%" if total_cases > 0 else "0%",
        "label_distribution": dict(label_counts)
    }

    all_reviews = []
    for reviews in reviews_by_run.values():
        all_reviews.extend(reviews)

    total_reviews = len(all_reviews)
    verdict_counts = Counter(r.get("review_verdict", "uncertain") for r in all_reviews)
    avg_confidence = sum(r.get("confidence", 0) for r in all_reviews) / total_reviews if total_reviews > 0 else 0

    review_stats = {
        "total_reviews": total_reviews,
        "confirmed": verdict_counts.get("confirmed", 0),
        "overturned": verdict_counts.get("overturned", 0),
        "uncertain": verdict_counts.get("uncertain", 0),
        "confirmed_rate": f"{verdict_counts.get('confirmed', 0) / total_reviews * 100:.1f}%" if total_reviews > 0 else "100.0%",
        "average_confidence": f"{avg_confidence:.1f}"
    }

    # New stability rate calculation
    # Count unique groups across all runs
    all_groups = set()
    for case_map in cases_by_run.values():
        all_groups.update(case_map.values())
    num_groups = len(all_groups) if all_groups else 1

    # Calculate fluctuating votes (cases with votes < n_runs/2)
    fluctuating_votes = 0
    for vote in case_votes.values():
        # If max_votes < n_runs/2, this case is fluctuating
        if vote.max_votes < n_runs / 2:
            fluctuating_votes += vote.n_actual_votes

    # N = evaluation_count × total_cases × num_groups
    N = n_runs * total_cases * num_groups
    stability_rate_value = (N - fluctuating_votes) / N * 100 if N > 0 else 0

    stability_stats = {
        "stable_cases": stable_cases,
        "unstable_cases": unstable_cases,
        "stability_rate": f"{stability_rate_value:.1f}%",
        "auto_accept": stable_cases,
        "human_confirm": unstable_cases
    }

    return {
        "final_stats": final_stats,
        "review_stats": review_stats,
        "stability_stats": stability_stats
    }


def build_case_infos(
    case_votes: dict[str, CaseVote],
    reviews_by_run: dict[int, list[dict[str, Any]]]
) -> list[CaseInfo]:
    """Build complete CaseInfo objects with vote and review data."""
    case_infos = []

    for case_id, vote in case_votes.items():
        case_info = CaseInfo(case_id, vote)
        normalized_case_id = normalize_case_id(case_id)

        for reviews in reviews_by_run.values():
            for review in reviews:
                review_case_id = normalize_case_id(review.get("case_id", ""))
                if review_case_id == normalized_case_id:
                    case_info.add_review_result(review)

        case_infos.append(case_info)

    def sort_key(info):
        normalized = normalize_case_id(info.case_id)
        try:
            return int(normalized)
        except:
            return normalized

    return sorted(case_infos, key=sort_key)


# ==================== Markdown Rendering ====================

def render_markdown_report(
    intent_params: dict[str, Any],
    case_infos: list[CaseInfo],
    statistics: dict[str, Any]
) -> str:
    """Generate complete Markdown report."""
    lines = []

    lines.append("# 评估最终报告")
    lines.append("")
    lines.append("## 评估配置")
    lines.append("")
    lines.append(f"- **文件**: {intent_params.get('file_name', 'N/A')}")
    lines.append(f"- **规则**: {', '.join(intent_params.get('prompt_keys', []))}")
    lines.append(f"- **评估模式**: {intent_params.get('evaluation_mode', 'N/A')}")
    lines.append(f"- **评估次数**: {intent_params.get('evaluation_count', 0)}")
    if intent_params.get('conversation_id'):
        lines.append(f"- **目标对话**: {intent_params['conversation_id']}")
    lines.append("")

    lines.append("---")
    lines.append("")
    lines.append("## 1. 处理结果详情 (Detailed Breakdown)")
    lines.append("")

    # Group cases by all groups they received votes in
    cases_by_group = defaultdict(list)
    for case_info in case_infos:
        counter = Counter(case_info.vote.labels)
        for group, votes in counter.items():
            cases_by_group[group].append((case_info, votes))

    # Render each group
    for group in sorted(cases_by_group.keys(), key=lambda x: (x == "Clean", x)):
        cases_with_votes = cases_by_group[group]
        lines.append(f"### {group}")
        lines.append("")

        for case_info, votes_in_group in cases_with_votes:
            vote = case_info.vote
            # Get review summary only for this specific group
            review_summary = case_info.get_review_summary_for_group(group)
            avg_confidence = case_info.get_review_confidence_for_group(group)

            lines.append(f"* **Case [{normalize_case_id_for_display(case_info.case_id)}]**")
            lines.append(f"  - **投票结果**: {group}: {votes_in_group}/{vote.n_runs} 票")
            lines.append(f"  - **稳定性**: {vote.stability}")
            lines.append(f"  - **处理动作**: {vote.action}")
            lines.append(f"  - **平均置信度**: {avg_confidence:.1f}")

            # Only show review results if there are reviews for this group
            if review_summary:
                review_str = ", ".join(f"{k}: {v}" for k, v in review_summary.items())
                lines.append(f"  - **复核结果**: {review_str}")

            lines.append("")

    lines.append("---")
    lines.append("")
    lines.append("## 2. 整体统计 (Overall Statistics)")
    lines.append("")

    final_stats = statistics["final_stats"]
    review_stats = statistics["review_stats"]
    stability_stats = statistics["stability_stats"]

    lines.append("### 最终结果统计")
    lines.append("")
    lines.append(f"- **总案例数**: {final_stats['total_cases']}")
    lines.append(f"- **违规案例**: {final_stats['violation_cases']}")
    lines.append(f"- **优秀案例**: {final_stats['clean_cases']}")
    lines.append("")
    lines.append("**标签分布**:")
    for label, count in sorted(final_stats['label_distribution'].items(), key=lambda x: -x[1]):
        lines.append(f"- {label}: {count}")
    lines.append("")

    lines.append("### 复核统计")
    lines.append("")
    lines.append(f"- **复核总数**: {review_stats['total_reviews']}")
    lines.append(f"- **确认**: {review_stats['confirmed']}")
    lines.append(f"- **推翻**: {review_stats['overturned']}")
    lines.append(f"- **不确定**: {review_stats['uncertain']}")
    lines.append(f"- **平均置信度**: {review_stats['average_confidence']}")
    lines.append("")

    lines.append("### 稳定性统计")
    lines.append("")
    lines.append(f"- **稳定案例**: {stability_stats['stable_cases']}")
    lines.append(f"- **不稳定案例**: {stability_stats['unstable_cases']}")
    lines.append(f"- **自动接受**: {stability_stats['auto_accept']}")
    lines.append(f"- **需人工确认**: {stability_stats['human_confirm']}")
    lines.append("")

    lines.append("---")
    lines.append("")
    lines.append("## 3. 关键洞察 (Key Insights)")
    lines.append("")

    # Pending Human Queue
    unstable_cases = [info for info in case_infos if not info.vote.is_stable]

    if unstable_cases:
        lines.append("### 待人工复核队列 (Pending Human Review Queue)")
        lines.append("")
        lines.append(f"以下 {len(unstable_cases)} 个案例在多次评估中结果不一致，需要人工确认：")
        lines.append("")

        for case_info in unstable_cases:
            vote = case_info.vote
            # Calculate review confirmation rate
            all_reviews = case_info.get_all_review_summary()
            total_reviews = sum(all_reviews.values())
            confirmed_count = all_reviews.get("confirmed", 0)
            review_confirm_rate = confirmed_count / total_reviews * 100 if total_reviews > 0 else 0

            # Determine suggested label based on review confirmation rate
            # If review confirmation rate > 50%, use the majority label (confirmed group)
            # Otherwise, use "normal" (no violation)
            if review_confirm_rate > 50:
                suggested_label = vote.majority_label
            else:
                suggested_label = "Normal"

            lines.append(f"* **Case [{normalize_case_id_for_display(case_info.case_id)}]**")
            lines.append(f"  - 投票分布: {vote.vote_distribution}")
            lines.append(f"  - 复核一致性: {review_confirm_rate:.0f}% ({confirmed_count}/{total_reviews})")
            lines.append(f"  - 建议标签: {suggested_label}")
            lines.append("")
    else:
        lines.append("### ✅ 所有案例评估结果稳定")
        lines.append("")
        lines.append("所有案例在多次评估中结果完全一致，无需人工复核。")
        lines.append("")

    # Quality Assessment
    lines.append("### 评估质量分析")
    lines.append("")

    confirmed_rate = review_stats['confirmed'] / review_stats['total_reviews'] * 100 if review_stats['total_reviews'] > 0 else 100.0
    # Use the pre-calculated stability rate from stability_stats
    stability_rate = float(stability_stats['stability_rate'].replace('%', ''))

    if confirmed_rate >= 80 and stability_rate >= 80:
        quality = "优秀"
        icon = "🟢"
    elif confirmed_rate >= 60 and stability_rate >= 60:
        quality = "良好"
        icon = "🟡"
    else:
        quality = "需改进"
        icon = "🔴"

    lines.append(f"{icon} **整体质量**: {quality}")
    lines.append("")
    lines.append(f"- 复核确认率: {confirmed_rate:.1f}%")
    lines.append(f"- 结果稳定率: {stability_rate:.1f}%")
    lines.append("")

    # Recommendations
    if stability_stats['unstable_cases'] > 0:
        lines.append("### 建议")
        lines.append("")
        lines.append("1. 优先处理待人工复核队列中的不稳定案例")
        lines.append("2. 分析不稳定案例的共同特征，优化评估规则")
        lines.append("3. 对于低置信度的复核结果，建议进行二次确认")
        lines.append("")

    return "\n".join(lines)


# ==================== Report Generation ====================

def generate_report_from_json(
    json_path: Path,
    target_rule: str | None = None
) -> tuple[str, Path]:
    """
    Generate Markdown report from evaluation JSON file.

    Args:
        json_path: Path to evaluation JSON file
        target_rule: If specified, only generate report for this rule

    Returns:
        Tuple of (markdown_content, report_path)
    """
    # Load JSON
    with open(json_path, 'r', encoding='utf-8') as f:
        data = json.load(f)

    intent_params = data.get("intent_params", {})
    evaluations = data.get("evaluations", [])
    n_runs = len(evaluations)

    if n_runs == 0:
        raise ValueError("No evaluation runs found in JSON")

    # Filter evaluations if target_rule is specified
    if target_rule:
        # Filter judge outputs to only include target_rule
        filtered_evaluations = []
        for eval_run in evaluations:
            # Get judge_outputs dict and extract the target_rule's output
            judge_outputs = eval_run.get("judge_outputs", {})
            filtered_judge_output = judge_outputs.get(target_rule, "")

            # Filter review results to only include target_rule
            review_results = eval_run.get("review_results", [])
            filtered_reviews = [
                r for r in review_results
                if r.get("prompt_key") == target_rule
            ]

            filtered_evaluations.append({
                "run_index": eval_run.get("run_index", 0),
                "judge_outputs": {target_rule: filtered_judge_output},
                "review_results": filtered_reviews,
            })

        evaluations = filtered_evaluations

        # Update intent_params to reflect single rule
        intent_params = intent_params.copy()
        intent_params["prompt_keys"] = [target_rule]

    # Parse judge outputs
    cases_by_run = parse_cases_by_run(evaluations)

    # Extract review results
    reviews_by_run = extract_review_results(evaluations)

    # Build voting results
    case_votes = build_case_votes(cases_by_run, n_runs)

    # Calculate statistics
    total_conversations = intent_params.get("total_conversations", 0)
    statistics = calculate_statistics(case_votes, reviews_by_run, cases_by_run, n_runs, total_conversations)

    # Build case infos
    case_infos = build_case_infos(case_votes, reviews_by_run)

    # Render Markdown
    markdown = render_markdown_report(intent_params, case_infos, statistics)

    # Generate report filename
    file_name = intent_params.get('file_name', 'unknown').replace('.txt', '')
    prompt_keys = intent_params.get('prompt_keys', [])

    if target_rule:
        # For filtered report, use only the target rule name
        rule_name = target_rule
    else:
        rule_name = '+'.join(prompt_keys)

    report_name = f"{rule_name}+{file_name}+{n_runs}.md"
    report_path = REPORTS_DIR / report_name

    # Ensure reports directory exists
    REPORTS_DIR.mkdir(parents=True, exist_ok=True)

    # Write report
    report_path.write_text(markdown, encoding='utf-8')

    return markdown, report_path


# ==================== Node Definition ====================

class FinalReportState(TypedDict, total=False):
    """State required for final report generation."""
    final_conclusion: dict[str, Any]


def final_report_node(state: dict[str, Any]) -> dict[str, Any]:
    """
    Node: Generate final Markdown report(s) from evaluation results.

    For multi-rule scenarios, generates separate reports for each rule.
    For single-rule scenarios, generates one report (backward compatible).
    """
    json_path = state.get("final_conclusion", {}).get("json_path")

    if not json_path:
        logger.warning("No JSON path found in final_conclusion, skipping report generation")
        return {"final_conclusion": state.get("final_conclusion", {})}

    json_file = Path(json_path)

    if not json_file.exists():
        logger.warning(f"JSON file not found: {json_file}")
        return {"final_conclusion": state.get("final_conclusion", {})}

    try:
        # Load JSON to check for multi-rule scenario
        with open(json_file, 'r', encoding='utf-8') as f:
            data = json.load(f)

        intent_params = data.get("intent_params", {})
        prompt_keys = intent_params.get("prompt_keys", [])

        report_paths = []

        if len(prompt_keys) == 1:
            # Single-rule: generate one report (backward compatible)
            logger.info(f"Generating single report for rule: {prompt_keys[0]}")
            markdown, report_path = generate_report_from_json(json_file)
            report_paths.append(str(report_path))

            print("\n" + "=" * 60)
            print("📊 最终报告已生成")
            print("=" * 60)
            print(f"报告路径: {report_path}")
            print("=" * 60 + "\n")
        else:
            # Multi-rule: generate separate reports for each rule
            logger.info(f"Generating {len(prompt_keys)} reports for rules: {prompt_keys}")

            for prompt_key in prompt_keys:
                markdown, report_path = generate_report_from_json(
                    json_file,
                    target_rule=prompt_key
                )
                report_paths.append(str(report_path))

            print("\n" + "=" * 60)
            print(f"📊 已生成 {len(prompt_keys)} 个独立报告")
            print("=" * 60)
            for path in report_paths:
                print(f"- {path}")
            print("=" * 60 + "\n")

        # Update final conclusion with report paths
        final_conclusion = state.get("final_conclusion", {})
        final_conclusion["report_paths"] = report_paths

        return {"final_conclusion": final_conclusion}

    except Exception as e:
        logger.error(f"Failed to generate final report: {e}")
        import traceback
        traceback.print_exc()
        return {"final_conclusion": state.get("final_conclusion", {})}
