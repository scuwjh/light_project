#!/usr/bin/env python3
"""
Final Report Generator

Generates comprehensive Markdown reports from evaluation JSON files.
Performs voting-based stability analysis and identifies cases requiring human review.

Usage:
    python final_report.py <input_json> [--output <output_md>]

Example:
    python final_report.py eval_runs/催单+healux+1.json --output reports/final_report.md
"""

import json
import re
import argparse
from pathlib import Path
from typing import List, Dict, Any, Tuple
from collections import Counter, defaultdict


# ==================== Helper Functions ====================

def normalize_case_id(case_id: str) -> str:
    """
    Normalize case ID for consistent matching across different formats.

    Handles formats like:
    - "001" -> "1"
    - "conversation_001" -> "1"
    - "conversation_001_20260205_161422_194_qwen3-max" -> "1"

    Args:
        case_id: Raw case identifier

    Returns:
        Normalized case identifier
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

    # No digits found, return lowercased original
    return cleaned.lower()


# ==================== Data Structures ====================

class CaseVote:
    """Voting result for a single case across multiple evaluation runs."""

    def __init__(self, case_id: str, labels: List[str], n_runs: int):
        """
        Args:
            case_id: Case identifier
            labels: List of labels from actual evaluations (may be less than n_runs)
            n_runs: Total number of evaluation runs
        """
        self.case_id = case_id
        self.labels = labels
        self.n_runs = n_runs
        self.n_actual_votes = len(labels)  # Actual number of votes received

        # Vote counting
        counter = Counter(labels)
        self.majority_label = counter.most_common(1)[0][0] if labels else "Unknown"
        self.max_votes = counter[self.majority_label] if labels else 0
        self.agreement = self.max_votes / self.n_actual_votes if self.n_actual_votes > 0 else 0

        # Check for ties
        vote_counts = list(counter.values())
        self.has_tie = len([v for v in vote_counts if v == max(vote_counts)]) > 1 if vote_counts else False

        # Stability: Stable if more than half of total runs agree on the same label
        self.is_stable = (self.n_actual_votes > 0 and self.max_votes > self.n_runs / 2 and not self.has_tie)
        self.stability = "Stable" if self.is_stable else "Unstable"
        self.action = "Auto Accept" if self.is_stable else "Human Confirm"

        # Vote distribution string
        self.vote_distribution = ", ".join(
            f"{label}: {count}" for label, count in counter.most_common()
        )


class CaseInfo:
    """Complete information for a case including vote and review results."""

    def __init__(self, case_id: str, vote: CaseVote):
        self.case_id = case_id
        self.vote = vote
        self.review_results: List[Dict[str, Any]] = []
        self.evidence_samples: List[str] = []
        self.remark_samples: List[str] = []

    def add_review_result(self, review: Dict[str, Any]):
        """Add a review result from one evaluation run."""
        self.review_results.append(review)

        # Collect evidence and remark samples
        if review.get("original_evidence"):
            self.evidence_samples.append(review["original_evidence"])
        if review.get("original_remark"):
            self.remark_samples.append(review["original_remark"])

    def get_review_summary(self) -> Dict[str, int]:
        """Get review verdict distribution."""
        verdicts = [r.get("review_verdict", "uncertain") for r in self.review_results]
        return dict(Counter(verdicts))

    def get_average_confidence(self) -> float:
        """Calculate average confidence across all reviews."""
        confidences = [r.get("confidence", 0) for r in self.review_results]
        return sum(confidences) / len(confidences) if confidences else 0.0


# ==================== JSON Loading ====================

def load_evaluation_json(json_path: Path) -> Dict[str, Any]:
    """Load evaluation JSON file."""
    with open(json_path, 'r', encoding='utf-8') as f:
        return json.load(f)


# ==================== Judge Output Parsing ====================

def parse_cases_by_run(evaluations: List[Dict[str, Any]]) -> Dict[int, Dict[str, str]]:
    """
    Parse judge outputs to extract case-to-group mappings for each run.

    Args:
        evaluations: List of evaluation runs from JSON

    Returns:
        Dict mapping run_index to {case_id: group_name}
    """
    cases_by_run = {}

    for eval_run in evaluations:
        run_idx = eval_run.get("run_index", 0)
        judge_output = eval_run.get("judge_output", "")

        # Parse groups from judge output
        case_map = {}

        # Find "处理结果详情" section
        pattern = r"##\s*1\.\s*处理结果详情[^\n]*\n([\s\S]*?)(?=##\s*\d|\Z)"
        match = re.search(pattern, judge_output, re.IGNORECASE)

        if not match:
            cases_by_run[run_idx] = case_map
            continue

        section = match.group(1)

        # Parse each Group
        group_pattern = r"###\s*(?:Group)?([ABCDEF]?)[\s:]*([^\n]+)\n([\s\S]*?)(?=###\s*(?:Group)?[ABCDEF]?:|##\s*\d|$)"
        group_matches = re.findall(group_pattern, section, re.IGNORECASE)

        for group_prefix, group_name, group_content in group_matches:
            # Determine if this is a violation group or clean group
            is_clean = "未发现" in group_name or "clean" in group_name.lower()
            label = "Clean" if is_clean else group_name.strip()

            # Parse cases within this group
            case_pattern = r"\*\s*\*\*Case\s*\[?([^\]\n]+)\]?\*\*"
            case_ids = re.findall(case_pattern, group_content, re.IGNORECASE)

            for case_id in case_ids:
                case_map[case_id.strip()] = label

        cases_by_run[run_idx] = case_map

    return cases_by_run


# ==================== Review Results Processing ====================

def extract_review_results(evaluations: List[Dict[str, Any]]) -> Dict[int, List[Dict[str, Any]]]:
    """
    Extract review results for each run.

    Returns:
        Dict mapping run_index to list of review results
    """
    reviews_by_run = {}

    for eval_run in evaluations:
        run_idx = eval_run.get("run_index", 0)
        review_results = eval_run.get("review_results", [])
        reviews_by_run[run_idx] = review_results

    return reviews_by_run


# ==================== Voting Logic ====================

def build_case_votes(cases_by_run: Dict[int, Dict[str, str]], n_runs: int) -> Dict[str, CaseVote]:
    """
    Build voting results for all cases.

    Args:
        cases_by_run: Dict mapping run_index to {case_id: label}
        n_runs: Total number of evaluation runs

    Returns:
        Dict mapping case_id to CaseVote
    """
    # Collect all case IDs
    all_case_ids = set()
    for case_map in cases_by_run.values():
        all_case_ids.update(case_map.keys())

    # Build votes for each case
    case_votes = {}

    for case_id in all_case_ids:
        labels = []
        for run_idx in range(n_runs):
            case_map = cases_by_run.get(run_idx, {})
            # Only add label if case was actually mentioned in this run
            if case_id in case_map:
                labels.append(case_map[case_id])

        case_votes[case_id] = CaseVote(case_id, labels, n_runs)

    return case_votes


# ==================== Statistics Calculation ====================

def calculate_statistics(
    case_votes: Dict[str, CaseVote],
    reviews_by_run: Dict[int, List[Dict[str, Any]]]
) -> Dict[str, Any]:
    """
    Calculate comprehensive statistics.

    Returns:
        Dict with three sections: final_stats, review_stats, stability_stats
    """
    # Final Statistics (based on voting)
    total_cases = len(case_votes)
    stable_cases = sum(1 for v in case_votes.values() if v.is_stable)
    unstable_cases = total_cases - stable_cases

    # Count by final label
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

    # Review Statistics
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
        "confirmed_rate": f"{verdict_counts.get('confirmed', 0) / total_reviews * 100:.1f}%" if total_reviews > 0 else "0%",
        "average_confidence": f"{avg_confidence:.1f}"
    }

    # Stability Statistics
    stability_stats = {
        "stable_cases": stable_cases,
        "unstable_cases": unstable_cases,
        "stability_rate": f"{stable_cases / total_cases * 100:.1f}%" if total_cases > 0 else "0%",
        "auto_accept": stable_cases,
        "human_confirm": unstable_cases
    }

    return {
        "final_stats": final_stats,
        "review_stats": review_stats,
        "stability_stats": stability_stats
    }


# ==================== Case Info Building ====================

def build_case_infos(
    case_votes: Dict[str, CaseVote],
    reviews_by_run: Dict[int, List[Dict[str, Any]]]
) -> List[CaseInfo]:
    """
    Build complete CaseInfo objects with vote and review data.

    Returns:
        List of CaseInfo objects sorted by case_id
    """
    case_infos = []

    for case_id, vote in case_votes.items():
        case_info = CaseInfo(case_id, vote)

        # Normalize case_id for matching
        normalized_case_id = normalize_case_id(case_id)

        # Add review results for this case using normalized IDs
        for reviews in reviews_by_run.values():
            for review in reviews:
                review_case_id = normalize_case_id(review.get("case_id", ""))
                if review_case_id == normalized_case_id:
                    case_info.add_review_result(review)

        case_infos.append(case_info)

    # Sort by normalized case_id (numeric if possible)
    def sort_key(info):
        normalized = normalize_case_id(info.case_id)
        try:
            return int(normalized)
        except:
            return normalized

    return sorted(case_infos, key=sort_key)


# ==================== Markdown Rendering ====================

def render_markdown_report(
    intent_params: Dict[str, Any],
    case_infos: List[CaseInfo],
    statistics: Dict[str, Any]
) -> str:
    """
    Generate complete Markdown report.

    Args:
        intent_params: Intent parameters from JSON
        case_infos: List of CaseInfo objects
        statistics: Statistics dict with final_stats, review_stats, stability_stats

    Returns:
        Markdown string
    """
    lines = []

    # Header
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

    # Section 1: Detailed Breakdown
    lines.append("---")
    lines.append("")
    lines.append("## 1. 处理结果详情 (Detailed Breakdown)")
    lines.append("")

    # Group cases by all groups they received votes in
    # Each case can appear under multiple groups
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
            review_summary = case_info.get_review_summary()

            lines.append(f"* **Case [{case_info.case_id}]**")
            lines.append(f"  - **投票结果**: {group}: {votes_in_group}/{vote.n_runs} 票")
            lines.append(f"  - **稳定性**: {vote.stability}")
            lines.append(f"  - **处理动作**: {vote.action}")
            lines.append(f"  - **平均置信度**: {case_info.get_average_confidence():.1f}")

            if review_summary:
                review_str = ", ".join(f"{k}: {v}" for k, v in review_summary.items())
                lines.append(f"  - **复核结果**: {review_str}")

            lines.append("")

    # Section 2: Overall Statistics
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
    lines.append(f"- **违规案例**: {final_stats['violation_cases']} ({final_stats['violation_rate']})")
    lines.append(f"- **合规案例**: {final_stats['clean_cases']}")
    lines.append("")
    lines.append("**标签分布**:")
    for label, count in sorted(final_stats['label_distribution'].items(), key=lambda x: -x[1]):
        lines.append(f"- {label}: {count}")
    lines.append("")

    lines.append("### 复核统计")
    lines.append("")
    lines.append(f"- **复核总数**: {review_stats['total_reviews']}")
    lines.append(f"- **确认**: {review_stats['confirmed']} ({review_stats['confirmed_rate']})")
    lines.append(f"- **推翻**: {review_stats['overturned']}")
    lines.append(f"- **不确定**: {review_stats['uncertain']}")
    lines.append(f"- **平均置信度**: {review_stats['average_confidence']}")
    lines.append("")

    lines.append("### 稳定性统计")
    lines.append("")
    lines.append(f"- **稳定案例**: {stability_stats['stable_cases']} ({stability_stats['stability_rate']})")
    lines.append(f"- **不稳定案例**: {stability_stats['unstable_cases']}")
    lines.append(f"- **自动接受**: {stability_stats['auto_accept']}")
    lines.append(f"- **需人工确认**: {stability_stats['human_confirm']}")
    lines.append("")

    # Section 3: Insights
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
            lines.append(f"* **Case [{case_info.case_id}]**")
            lines.append(f"  - 投票分布: {vote.vote_distribution}")
            lines.append(f"  - 一致性: {vote.agreement * 100:.0f}%")
            lines.append(f"  - 建议标签: {vote.majority_label}")
            lines.append("")
    else:
        lines.append("### ✅ 所有案例评估结果稳定")
        lines.append("")
        lines.append("所有案例在多次评估中结果完全一致，无需人工复核。")
        lines.append("")

    # Quality Assessment
    lines.append("### 评估质量分析")
    lines.append("")

    confirmed_rate = review_stats['confirmed'] / review_stats['total_reviews'] * 100 if review_stats['total_reviews'] > 0 else 0
    stability_rate = stability_stats['stable_cases'] / final_stats['total_cases'] * 100 if final_stats['total_cases'] > 0 else 0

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


# ==================== Main Function ====================

def generate_final_report(json_path: Path, output_path: Path | None = None) -> str:
    """
    Generate final report from evaluation JSON.

    Args:
        json_path: Path to evaluation JSON file
        output_path: Optional output path for Markdown report

    Returns:
        Markdown report string
    """
    # Load JSON
    data = load_evaluation_json(json_path)

    intent_params = data.get("intent_params", {})
    evaluations = data.get("evaluations", [])
    n_runs = len(evaluations)

    if n_runs == 0:
        raise ValueError("No evaluation runs found in JSON")

    # Parse judge outputs
    cases_by_run = parse_cases_by_run(evaluations)

    # Extract review results
    reviews_by_run = extract_review_results(evaluations)

    # Build voting results
    case_votes = build_case_votes(cases_by_run, n_runs)

    # Calculate statistics
    statistics = calculate_statistics(case_votes, reviews_by_run)

    # Build case infos
    case_infos = build_case_infos(case_votes, reviews_by_run)

    # Render Markdown
    markdown = render_markdown_report(intent_params, case_infos, statistics)

    # Write to file if output path provided
    if output_path:
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_text(markdown, encoding='utf-8')
        print(f"✅ 报告已生成: {output_path}")

    return markdown


# ==================== CLI ====================

def main():
    parser = argparse.ArgumentParser(
        description="Generate final evaluation report from JSON",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  python final_report.py eval_runs/催单+healux+1.json
  python final_report.py eval_runs/催单+healux+1.json --output reports/final.md
        """
    )

    parser.add_argument(
        "input_json",
        type=Path,
        help="Path to evaluation JSON file"
    )

    parser.add_argument(
        "--output", "-o",
        type=Path,
        help="Output path for Markdown report (optional)"
    )

    args = parser.parse_args()

    # Validate input
    if not args.input_json.exists():
        print(f"❌ 错误: 文件不存在: {args.input_json}")
        return 1

    try:
        # Generate report
        markdown = generate_final_report(args.input_json, args.output)

        # Print to stdout if no output file specified
        if not args.output:
            print(markdown)

        return 0

    except Exception as e:
        print(f"❌ 生成报告失败: {e}")
        import traceback
        traceback.print_exc()
        return 1


if __name__ == "__main__":
    exit(main())
