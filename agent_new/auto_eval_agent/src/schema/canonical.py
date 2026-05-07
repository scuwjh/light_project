"""
Canonical Schema for Unified Evaluation Results

This module defines a unified, extensible schema for all evaluation rule outputs.
It supports multiple files, multiple rules, and various granularities (file/case/utterance).

Schema Version: 1.0.0
"""

from __future__ import annotations

from datetime import datetime, timezone
from enum import Enum
from typing import Any, Literal
from pydantic import BaseModel, Field, field_validator


# ==================== Schema Version ====================

SCHEMA_VERSION = "1.0.0"


# ==================== Enums ====================

class Severity(str, Enum):
    """Severity levels for findings."""
    CRITICAL = "critical"  # 🔴 Critical/High risk
    HIGH = "high"
    MEDIUM = "medium"      # 🟠 Medium risk
    LOW = "low"            # 🟡 Low risk
    INFO = "info"          # ℹ️ Informational


class Judgement(str, Enum):
    """Quality judgement levels."""
    EXCELLENT = "excellent"  # Excellent/Good
    GOOD = "good"
    AVERAGE = "average"      # Average/Acceptable
    POOR = "poor"            # Poor/Bad
    CRITICAL = "critical"    # Critical issues


class Granularity(str, Enum):
    """Granularity level of the rule evaluation."""
    FILE = "file"              # File-level analysis
    CASE = "case"              # Case/conversation-level
    UTTERANCE = "utterance"    # Message/utterance-level
    MIXED = "mixed"            # Mixed granularity


# ==================== Core Models ====================

class Evidence(BaseModel):
    """Evidence supporting a finding."""
    case_id: str | None = None
    order_id: str | None = None
    conversation_id: str | None = None
    msg_index: int | None = None
    text: str
    context: str | None = None
    truncated: bool = False


class Finding(BaseModel):
    """A single finding/issue/violation detected by a rule."""
    finding_id: str  # Unique ID: {rule_id}_{file_id}_{case_id}_{index}
    tag: str  # Namespaced tag, e.g., "upsell.context_disconnect"
    severity: Severity | None = None
    judgement: Judgement | None = None

    # Location information (flexible for different granularities)
    case_id: str | None = None
    order_id: str | None = None
    conversation_id: str | None = None
    msg_index: int | None = None

    # Content
    description: str
    reasoning: str | None = None
    evidence: list[Evidence] = Field(default_factory=list)

    # Uncertainty and review
    confidence: float | None = Field(None, ge=0.0, le=1.0)
    is_uncertain: bool = False
    review: dict[str, Any] | None = None  # For enhanced_review results

    # Extensibility
    extra: dict[str, Any] = Field(default_factory=dict)


class Metric(BaseModel):
    """A metric/statistic from rule evaluation."""
    name: str
    value: float | int | str | None
    unit: str | None = None
    description: str | None = None
    extra: dict[str, Any] = Field(default_factory=dict)


class Highlight(BaseModel):
    """A positive example or good practice."""
    case_id: str | None = None
    title: str
    description: str
    strategy: str | None = None  # Strategy name (e.g., "价值截断法")
    success_logic: str | None = None
    extra: dict[str, Any] = Field(default_factory=dict)


class Insight(BaseModel):
    """High-level insight or pattern discovered."""
    title: str
    description: str
    supporting_cases: list[str] = Field(default_factory=list)
    category: str | None = None
    extra: dict[str, Any] = Field(default_factory=dict)


class RawOutput(BaseModel):
    """Raw output from a single evaluation run."""
    run_index: int
    text: str
    truncated: bool = False
    extra: dict[str, Any] = Field(default_factory=dict)


class RuleResult(BaseModel):
    """Results from evaluating a single rule on a file."""
    rule_id: str  # e.g., "rush_order", "time_frame"
    rule_name: str  # Human-readable name
    granularity: Granularity

    # Core results
    metrics: list[Metric] = Field(default_factory=list)
    findings: list[Finding] = Field(default_factory=list)
    highlights: list[Highlight] = Field(default_factory=list)
    insights: list[Insight] = Field(default_factory=list)

    # Overall analysis
    overall_summary: str | None = None
    overall_analysis: str | None = None

    # Raw outputs (for traceability)
    raw_outputs: list[RawOutput] = Field(default_factory=list)

    # Extensibility
    extra: dict[str, Any] = Field(default_factory=dict)


class FileReport(BaseModel):
    """Evaluation results for a single file."""
    file_id: str
    file_name: str
    file_path: str | None = None

    # Data integrity
    total_cases: int

    # Rule results
    rule_results: list[RuleResult] = Field(default_factory=list)

    # File-level summary
    file_summary: dict[str, Any] = Field(default_factory=dict)


class RunInfo(BaseModel):
    """Metadata about the evaluation run."""
    run_id: str
    timestamp: str
    query: str | None = None

    # Configuration
    evaluation_mode: str  # "single_sub_item" | "single_conversation"
    evaluation_count: int

    # Schema version
    schema_version: str = SCHEMA_VERSION


class CanonicalSchema(BaseModel):
    """Top-level canonical schema for evaluation results."""
    schema_version: str = SCHEMA_VERSION
    run_info: RunInfo
    files: list[FileReport] = Field(default_factory=list)

    # Warnings
    warnings: list[str] = Field(default_factory=list)


# ==================== Helper Functions ====================

def validate_canonical(data: dict) -> CanonicalSchema:
    """
    Validate and parse a dictionary into CanonicalSchema.

    Args:
        data: Dictionary to validate

    Returns:
        Validated CanonicalSchema instance

    Raises:
        ValidationError: If validation fails
    """
    return CanonicalSchema.model_validate(data)


def make_finding_id(rule_id: str, file_id: str, case_id: str | None, index: int) -> str:
    """
    Generate a unique finding ID.

    Args:
        rule_id: Rule identifier
        file_id: File identifier
        case_id: Case/conversation identifier (optional)
        index: Finding index within the scope

    Returns:
        Unique finding ID string
    """
    case_part = f"_{case_id}" if case_id else ""
    return f"{rule_id}_{file_id}{case_part}_{index}"


def truncate_text(text: str, max_length: int = 6000) -> tuple[str, bool]:
    """
    Truncate text if it exceeds max_length.

    Args:
        text: Text to truncate
        max_length: Maximum length

    Returns:
        Tuple of (truncated_text, was_truncated)
    """
    if len(text) <= max_length:
        return text, False
    return text[:max_length] + "...[truncated]", True


def slugify_tag(rule_id: str, label: str) -> str:
    """
    Create a namespaced tag from rule_id and label.

    Args:
        rule_id: Rule identifier (e.g., "rush_order")
        label: Label from evaluation (e.g., "语境割裂")

    Returns:
        Namespaced tag (e.g., "upsell.context_disconnect")
    """
    # Tag namespace mapping
    namespace_map = {
        "rush_order": "upsell",
        "time_frame": "timeframe",
        "perspective_confusion": "perspective",
        "repeat_question": "repeat",
        "detail_description": "detail",
        "give_suggestion": "suggestion",
        "go_procedure": "procedure",
        "name_hallucination": "hallucination",
        "explore_question": "explore",
        "context_fit": "context",
        "empathy_evaluate": "empathy",
        "visual_image": "visual",
        "star_sign": "starsign",
    }

    # Label to slug mapping (common patterns)
    label_slug_map = {
        "语境割裂": "context_disconnect",
        "视角红线": "perspective_error",
        "高频逼单": "high_frequency_push",
        "时间线过近": "timeline_too_close",
        "逻辑矛盾": "logic_contradiction",
        "无效水时长": "ineffective_questioning",
        "重复冗余": "redundant_questioning",
        "提问时机不当": "poor_timing",
        "应问未问": "missed_opportunity",
    }

    namespace = namespace_map.get(rule_id, rule_id)
    slug = label_slug_map.get(label, label.lower().replace(" ", "_"))

    return f"{namespace}.{slug}"


def create_run_info(
    run_id: str,
    query: str,
    evaluation_mode: str,
    evaluation_count: int,
) -> RunInfo:
    """
    Create a RunInfo instance with current timestamp.

    Args:
        run_id: Unique run identifier
        query: User query
        evaluation_mode: Evaluation mode
        evaluation_count: Number of evaluation runs

    Returns:
        RunInfo instance
    """
    return RunInfo(
        run_id=run_id,
        timestamp=datetime.now(timezone.utc).isoformat(),
        query=query,
        evaluation_mode=evaluation_mode,
        evaluation_count=evaluation_count,
        schema_version=SCHEMA_VERSION,
    )
