"""
Markdown Report Renderer

This module generates human-readable Markdown reports from Canonical Schema.
"""

from __future__ import annotations

import logging
from datetime import datetime, timezone

from src.schema.canonical import (
    CanonicalSchema,
    FileReport,
    RuleResult,
    Finding,
    Severity,
)

logger = logging.getLogger(__name__)


def render_markdown_report(canonical: CanonicalSchema) -> str:
    """
    Generate a comprehensive Markdown report from Canonical Schema.

    Args:
        canonical: CanonicalSchema instance

    Returns:
        Markdown report as string
    """
    lines = []

    # Header
    lines.append("# 📊 评估报告")
    lines.append("")
    lines.append(f"**评估时间**: {canonical.run_info.timestamp}")
    if canonical.run_info.query:
        lines.append(f"**用户需求**: {canonical.run_info.query}")
    lines.append("")
    lines.append("---")
    lines.append("")

    # Configuration
    lines.append("## ⚙️ 评估配置")
    lines.append("")
    lines.append(f"- **评估模式**: {canonical.run_info.evaluation_mode}")
    lines.append(f"- **评估次数**: {canonical.run_info.evaluation_count} 次")
    lines.append(f"- **Schema 版本**: {canonical.schema_version}")
    lines.append("")

    # Dashboard (cross-file summary)
    if len(canonical.files) > 1:
        lines.extend(_render_dashboard(canonical))

    # Per-file reports
    for file_report in canonical.files:
        lines.extend(_render_file_report(file_report))

    # Warnings
    if canonical.warnings:
        lines.append("---")
        lines.append("")
        lines.append("## ⚠️ 警告信息")
        lines.append("")
        for warning in canonical.warnings:
            lines.append(f"- {warning}")
        lines.append("")

    # Footer
    lines.append("---")
    lines.append("")
    lines.append("*本报告由自动评估系统生成*")
    lines.append(f"*Report ID: {canonical.run_info.run_id}*")
    lines.append("")

    return "\n".join(lines)


def _render_dashboard(canonical: CanonicalSchema) -> list[str]:
    """Render cross-file dashboard."""
    lines = []

    lines.append("## 📈 总览 Dashboard")
    lines.append("")

    # Aggregate statistics across all files
    total_cases = sum(f.total_cases for f in canonical.files)
    total_findings = sum(
        len(rr.findings)
        for f in canonical.files
        for rr in f.rule_results
    )

    # Count by severity
    severity_counts = {
        "critical": 0,
        "high": 0,
        "medium": 0,
        "low": 0,
        "info": 0,
    }

    for file_report in canonical.files:
        for rule_result in file_report.rule_results:
            for finding in rule_result.findings:
                if finding.severity:
                    severity_counts[finding.severity.value] += 1

    lines.append(f"- **总文件数**: {len(canonical.files)}")
    lines.append(f"- **总案例数**: {total_cases}")
    lines.append(f"- **总发现数**: {total_findings}")
    lines.append("")

    if total_findings > 0:
        lines.append("**按严重程度分布**:")
        if severity_counts["high"] > 0:
            lines.append(f"- 🔴 高危: {severity_counts['high']}")
        if severity_counts["medium"] > 0:
            lines.append(f"- 🟠 中危: {severity_counts['medium']}")
        if severity_counts["low"] > 0:
            lines.append(f"- 🟡 低危: {severity_counts['low']}")
        lines.append("")

    lines.append("---")
    lines.append("")

    return lines


def _render_file_report(file_report: FileReport) -> list[str]:
    """Render report for a single file."""
    lines = []

    lines.append(f"## 📄 文件: {file_report.file_name}")
    lines.append("")

    # Data integrity
    lines.append(f"**总案例数**: {file_report.total_cases}")
    lines.append("")

    # File summary
    if file_report.file_summary:
        lines.append("### 文件摘要")
        lines.append("")
        for key, value in file_report.file_summary.items():
            lines.append(f"- **{key}**: {value}")
        lines.append("")

    # Per-rule results
    for rule_result in file_report.rule_results:
        lines.extend(_render_rule_result(rule_result))

    # Consolidated risk list (across all rules)
    all_findings = [
        finding
        for rule_result in file_report.rule_results
        for finding in rule_result.findings
    ]

    if all_findings:
        lines.extend(_render_consolidated_risk_list(all_findings))

    lines.append("---")
    lines.append("")

    return lines


def _render_rule_result(rule_result: RuleResult) -> list[str]:
    """Render results for a single rule."""
    lines = []

    lines.append(f"### 🔍 评估标准: {rule_result.rule_name}")
    lines.append("")

    # Metrics
    if rule_result.metrics:
        lines.append("**指标**:")
        lines.append("")
        for metric in rule_result.metrics:
            value_str = str(metric.value)
            if metric.unit:
                value_str += f" {metric.unit}"
            if metric.description:
                lines.append(f"- **{metric.name}**: {value_str} - {metric.description}")
            else:
                lines.append(f"- **{metric.name}**: {value_str}")
        lines.append("")

    # Overall analysis
    if rule_result.overall_analysis:
        lines.append("**整体分析**:")
        lines.append("")
        lines.append(rule_result.overall_analysis)
        lines.append("")

    # Top findings (show up to 5)
    if rule_result.findings:
        lines.append(f"**发现问题** ({len(rule_result.findings)} 项):")
        lines.append("")

        # Sort by severity
        sorted_findings = sorted(
            rule_result.findings,
            key=lambda f: _severity_sort_key(f.severity),
        )

        for finding in sorted_findings[:5]:
            severity_icon = _severity_icon(finding.severity)
            lines.append(f"- {severity_icon} **{finding.tag}** (Case {finding.case_id or 'N/A'}): {finding.description}")

        if len(rule_result.findings) > 5:
            lines.append(f"- ... 还有 {len(rule_result.findings) - 5} 项")

        lines.append("")

    # Highlights
    if rule_result.highlights:
        lines.append("**优秀案例**:")
        lines.append("")
        for highlight in rule_result.highlights[:3]:
            lines.append(f"- **{highlight.title}** (Case {highlight.case_id or 'N/A'}): {highlight.description}")
        lines.append("")

    # Insights
    if rule_result.insights:
        lines.append("**洞察**:")
        lines.append("")
        for insight in rule_result.insights:
            lines.append(f"- **{insight.title}**: {insight.description}")
        lines.append("")

    return lines


def _render_consolidated_risk_list(findings: list[Finding]) -> list[str]:
    """Render consolidated risk list across all rules."""
    lines = []

    lines.append("### 🚨 综合风险清单")
    lines.append("")

    # Sort by severity
    sorted_findings = sorted(
        findings,
        key=lambda f: _severity_sort_key(f.severity),
    )

    # Group by severity
    by_severity: dict[str, list[Finding]] = {}
    for finding in sorted_findings:
        severity_key = finding.severity.value if finding.severity else "unknown"
        if severity_key not in by_severity:
            by_severity[severity_key] = []
        by_severity[severity_key].append(finding)

    # Render by severity
    for severity_key in ["high", "medium", "low", "info", "unknown"]:
        if severity_key in by_severity:
            findings_list = by_severity[severity_key]
            severity_icon = _severity_icon(findings_list[0].severity if findings_list[0].severity else None)
            lines.append(f"**{severity_icon} {severity_key.upper()} ({len(findings_list)} 项)**:")
            lines.append("")

            for finding in findings_list[:10]:  # Show up to 10 per severity
                case_info = f"Case {finding.case_id}" if finding.case_id else "N/A"
                lines.append(f"- {finding.tag} ({case_info}): {finding.description}")

            if len(findings_list) > 10:
                lines.append(f"- ... 还有 {len(findings_list) - 10} 项")

            lines.append("")

    return lines


def _severity_sort_key(severity: Severity | None) -> int:
    """Get sort key for severity (higher severity = lower number)."""
    if not severity:
        return 999
    severity_order = {
        Severity.CRITICAL: 0,
        Severity.HIGH: 1,
        Severity.MEDIUM: 2,
        Severity.LOW: 3,
        Severity.INFO: 4,
    }
    return severity_order.get(severity, 999)


def _severity_icon(severity: Severity | None) -> str:
    """Get icon for severity."""
    if not severity:
        return "❓"
    icon_map = {
        Severity.CRITICAL: "🔴",
        Severity.HIGH: "🔴",
        Severity.MEDIUM: "🟠",
        Severity.LOW: "🟡",
        Severity.INFO: "ℹ️",
    }
    return icon_map.get(severity, "❓")
