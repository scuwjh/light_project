"""Canonical schema for unified evaluation results."""

from .canonical import (
    CanonicalSchema,
    RunInfo,
    FileReport,
    RuleResult,
    Metric,
    Finding,
    Evidence,
    Highlight,
    Insight,
    RawOutput,
    validate_canonical,
    make_finding_id,
    truncate_text,
    slugify_tag,
)

__all__ = [
    "CanonicalSchema",
    "RunInfo",
    "FileReport",
    "RuleResult",
    "Metric",
    "Finding",
    "Evidence",
    "Highlight",
    "Insight",
    "RawOutput",
    "validate_canonical",
    "make_finding_id",
    "truncate_text",
    "slugify_tag",
]
