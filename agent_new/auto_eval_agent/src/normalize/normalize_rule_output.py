"""
Normalizer: Convert raw evaluation outputs to Canonical Schema

This module provides functionality to normalize diverse evaluation outputs
(JSON, Markdown, lists, mixed formats) into the unified Canonical Schema.
"""

from __future__ import annotations

import json
import logging
import re
from pathlib import Path
from typing import Any, cast

from langchain_openai import ChatOpenAI
from pydantic import BaseModel, Field

from src.schema.canonical import (
    RuleResult,
    Metric,
    Finding,
    Highlight,
    Insight,
    RawOutput,
    Granularity,
    Severity,
    Judgement,
    make_finding_id,
    truncate_text,
    slugify_tag,
)

logger = logging.getLogger(__name__)

# Load normalizer prompt
NORMALIZER_PROMPT_PATH = Path(__file__).parent.parent.parent / "prompts" / "normalizer" / "normalize_to_canonical.md"
NORMALIZER_PROMPT = NORMALIZER_PROMPT_PATH.read_text(encoding="utf-8")


# ==================== Input/Output Models ====================

class RuleMeta(BaseModel):
    """Metadata about the rule being evaluated."""
    rule_id: str
    rule_name: str
    rule_version: str | None = None


class FileMeta(BaseModel):
    """Metadata about the file being evaluated."""
    file_id: str
    file_name: str
    file_path: str | None = None
    total_cases: int | None = None


class RawOutputItem(BaseModel):
    """A single raw output from an evaluation run."""
    run_index: int
    text: str
    timestamp: str | None = None


class NormalizerInput(BaseModel):
    """Input to the normalizer."""
    rule_meta: RuleMeta
    file_meta: FileMeta
    raw_outputs: list[RawOutputItem]
    case_ids: list[str] = Field(default_factory=list)


class NormalizerOutput(BaseModel):
    """Output from the normalizer."""
    rule_result: RuleResult
    success: bool = True
    error_message: str | None = None


# ==================== Extraction Models (for LLM) ====================

class ExtractedMetric(BaseModel):
    """Extracted metric from raw output."""
    name: str
    value: float | int | str | None
    unit: str | None = None
    description: str | None = None


class ExtractedEvidence(BaseModel):
    """Extracted evidence."""
    case_id: str | None = None
    order_id: str | None = None
    conversation_id: str | None = None
    msg_index: int | None = None
    text: str
    context: str | None = None
    truncated: bool = False


class ExtractedFinding(BaseModel):
    """Extracted finding."""
    tag: str
    severity: str | None = None
    judgement: str | None = None
    case_id: str | None = None
    order_id: str | None = None
    conversation_id: str | None = None
    msg_index: int | None = None
    description: str
    reasoning: str | None = None
    evidence: list[ExtractedEvidence] = Field(default_factory=list)
    confidence: float | None = None
    is_uncertain: bool = False


class ExtractedHighlight(BaseModel):
    """Extracted highlight."""
    case_id: str | None = None
    title: str
    description: str
    strategy: str | None = None
    success_logic: str | None = None


class ExtractedInsight(BaseModel):
    """Extracted insight."""
    title: str
    description: str
    supporting_cases: list[str] = Field(default_factory=list)
    category: str | None = None


class ExtractionResult(BaseModel):
    """Result from LLM extraction."""
    metrics: list[ExtractedMetric] = Field(default_factory=list)
    findings: list[ExtractedFinding] = Field(default_factory=list)
    highlights: list[ExtractedHighlight] = Field(default_factory=list)
    insights: list[ExtractedInsight] = Field(default_factory=list)
    overall_summary: str | None = None
    overall_analysis: str | None = None
    issues: list[str] = Field(default_factory=list)


# ==================== Helper Functions ====================

def _normalize_case_id(case_id: str | None) -> str | None:
    """Normalize case ID to extract numeric part."""
    if not case_id:
        return None

    cleaned = str(case_id).strip()
    if not cleaned:
        return None

    # Extract all digit sequences
    digit_sequences = re.findall(r'\d+', cleaned)

    if digit_sequences:
        # Take the last digit sequence (most likely the actual ID)
        numeric_id = digit_sequences[-1]
        # Strip leading zeros
        return numeric_id.lstrip("0") or "0"

    return cleaned.lower()


def _parse_severity(severity_str: str | None) -> Severity | None:
    """Parse severity string to Severity enum."""
    if not severity_str:
        return None

    severity_lower = severity_str.lower()

    if severity_lower in ["critical", "高危", "🔴"]:
        return Severity.HIGH
    elif severity_lower in ["high", "高"]:
        return Severity.HIGH
    elif severity_lower in ["medium", "中危", "中", "🟠"]:
        return Severity.MEDIUM
    elif severity_lower in ["low", "低危", "低", "🟡"]:
        return Severity.LOW
    elif severity_lower in ["info", "informational"]:
        return Severity.INFO

    return None


def _parse_judgement(judgement_str: str | None) -> Judgement | None:
    """Parse judgement string to Judgement enum."""
    if not judgement_str:
        return None

    judgement_lower = judgement_str.lower()

    if judgement_lower in ["excellent", "优", "优秀"]:
        return Judgement.EXCELLENT
    elif judgement_lower in ["good", "良好", "好"]:
        return Judgement.GOOD
    elif judgement_lower in ["average", "中", "一般", "acceptable"]:
        return Judgement.AVERAGE
    elif judgement_lower in ["poor", "差", "bad"]:
        return Judgement.POOR
    elif judgement_lower in ["critical", "严重"]:
        return Judgement.CRITICAL

    return None


def _try_fast_path(raw_text: str) -> dict | None:
    """
    Try to parse raw output as JSON directly (fast path).

    Returns:
        Parsed dict if successful, None otherwise
    """
    try:
        # Try to parse as JSON
        data = json.loads(raw_text)

        # Check if it looks like it's already in a compatible format
        if isinstance(data, dict):
            # Check for common keys that suggest it's already structured
            has_metrics = "metrics" in data
            has_findings = "findings" in data or "issues" in data
            has_analysis = "overall_analysis" in data or "overall_summary" in data

            if has_metrics or has_findings or has_analysis:
                logger.info("Fast path: Raw output is already structured JSON")
                return data
    except (json.JSONDecodeError, ValueError):
        pass

    return None


def _extract_with_llm(
    model: ChatOpenAI,
    rule_meta: RuleMeta,
    file_meta: FileMeta,
    raw_outputs: list[RawOutputItem],
) -> ExtractionResult:
    """
    Use LLM to extract structured data from raw outputs.

    Args:
        model: ChatOpenAI model
        rule_meta: Rule metadata
        file_meta: File metadata
        raw_outputs: List of raw outputs

    Returns:
        ExtractionResult
    """
    # Combine raw outputs
    combined_text = "\n\n---\n\n".join([
        f"[Run {item.run_index + 1}]\n{item.text}"
        for item in raw_outputs
    ])

    # Truncate if too long
    if len(combined_text) > 20000:
        combined_text = combined_text[:20000] + "\n\n...[truncated for length]"

    # Build user prompt
    user_prompt = f"""
## Rule Metadata
- Rule ID: {rule_meta.rule_id}
- Rule Name: {rule_meta.rule_name}
- Rule Version: {rule_meta.rule_version or "N/A"}

## File Metadata
- File ID: {file_meta.file_id}
- File Name: {file_meta.file_name}
- Total Cases: {file_meta.total_cases or "Unknown"}

## Raw Evaluation Outputs
{combined_text}

## Your Task
Extract structured data from the above evaluation outputs and return ONLY the JSON result according to the schema defined in the system prompt.
"""

    messages = [
        ("system", NORMALIZER_PROMPT),
        ("user", user_prompt)
    ]

    # Use structured output
    structured_llm = model.with_structured_output(ExtractionResult, method="json_mode")

    try:
        response = cast(ExtractionResult, structured_llm.invoke(messages))
        logger.info(f"LLM extraction successful: {len(response.findings)} findings, {len(response.metrics)} metrics")
        return response
    except Exception as e:
        logger.error(f"LLM extraction failed: {e}")
        # Return empty result with error
        return ExtractionResult(
            issues=[f"LLM extraction failed: {str(e)}"]
        )


def _convert_to_canonical(
    extraction: ExtractionResult,
    rule_meta: RuleMeta,
    file_meta: FileMeta,
    raw_outputs: list[RawOutputItem],
) -> RuleResult:
    """
    Convert extraction result to Canonical RuleResult.

    Args:
        extraction: Extraction result from LLM
        rule_meta: Rule metadata
        file_meta: File metadata
        raw_outputs: Original raw outputs

    Returns:
        RuleResult in canonical format
    """
    # Convert metrics
    metrics = [
        Metric(
            name=m.name,
            value=m.value,
            unit=m.unit,
            description=m.description,
        )
        for m in extraction.metrics
    ]

    # Convert findings
    findings = []
    for idx, f in enumerate(extraction.findings):
        # Normalize case ID
        case_id = _normalize_case_id(f.case_id or f.conversation_id or f.order_id)

        # Generate finding ID
        finding_id = make_finding_id(
            rule_meta.rule_id,
            file_meta.file_id,
            case_id,
            idx
        )

        # Map tag to namespaced format
        tag = slugify_tag(rule_meta.rule_id, f.tag)

        # Parse severity and judgement
        severity = _parse_severity(f.severity)
        judgement = _parse_judgement(f.judgement)

        # Convert evidence
        evidence = [
            {
                "case_id": _normalize_case_id(e.case_id),
                "order_id": e.order_id,
                "conversation_id": e.conversation_id,
                "msg_index": e.msg_index,
                "text": e.text,
                "context": e.context,
                "truncated": e.truncated,
            }
            for e in f.evidence
        ]

        finding = Finding(
            finding_id=finding_id,
            tag=tag,
            severity=severity,
            judgement=judgement,
            case_id=case_id,
            order_id=f.order_id,
            conversation_id=f.conversation_id,
            msg_index=f.msg_index,
            description=f.description,
            reasoning=f.reasoning,
            evidence=evidence,
            confidence=f.confidence,
            is_uncertain=f.is_uncertain,
        )
        findings.append(finding)

    # Convert highlights
    highlights = [
        Highlight(
            case_id=_normalize_case_id(h.case_id),
            title=h.title,
            description=h.description,
            strategy=h.strategy,
            success_logic=h.success_logic,
        )
        for h in extraction.highlights
    ]

    # Convert insights
    insights = [
        Insight(
            title=i.title,
            description=i.description,
            supporting_cases=[_normalize_case_id(c) for c in i.supporting_cases if _normalize_case_id(c)],
            category=i.category,
        )
        for i in extraction.insights
    ]

    # Convert raw outputs
    raw_output_objs = []
    for item in raw_outputs:
        text, truncated = truncate_text(item.text, max_length=6000)
        raw_output_objs.append(
            RawOutput(
                run_index=item.run_index,
                text=text,
                truncated=truncated,
                timestamp=item.timestamp,
            )
        )

    # Determine granularity
    granularity = Granularity.FILE
    if any(f.case_id for f in findings):
        granularity = Granularity.CASE
    if any(f.msg_index is not None for f in findings):
        granularity = Granularity.UTTERANCE

    # Create RuleResult
    rule_result = RuleResult(
        rule_id=rule_meta.rule_id,
        rule_name=rule_meta.rule_name,
        rule_version=rule_meta.rule_version,
        granularity=granularity,
        metrics=metrics,
        findings=findings,
        highlights=highlights,
        insights=insights,
        overall_summary=extraction.overall_summary,
        overall_analysis=extraction.overall_analysis,
        raw_outputs=raw_output_objs,
        issues=extraction.issues,
    )

    return rule_result


# ==================== Main Normalizer Function ====================

def normalize_rule_output(
    model: ChatOpenAI,
    normalizer_input: NormalizerInput,
) -> NormalizerOutput:
    """
    Normalize raw evaluation outputs to Canonical Schema.

    This function:
    1. Tries fast path (direct JSON parsing) if possible
    2. Falls back to LLM extraction for complex formats
    3. Maps extracted data to Canonical Schema
    4. Handles errors gracefully

    Args:
        model: ChatOpenAI model for LLM extraction
        normalizer_input: Input containing rule metadata, file metadata, and raw outputs

    Returns:
        NormalizerOutput containing the canonical RuleResult
    """
    logger.info(f"Normalizing outputs for rule={normalizer_input.rule_meta.rule_id}, file={normalizer_input.file_meta.file_name}")

    try:
        # Try fast path first (if single output and looks like JSON)
        if len(normalizer_input.raw_outputs) == 1:
            fast_data = _try_fast_path(normalizer_input.raw_outputs[0].text)
            if fast_data:
                # TODO: Implement fast path conversion
                # For now, fall through to LLM extraction
                pass

        # Use LLM extraction
        extraction = _extract_with_llm(
            model,
            normalizer_input.rule_meta,
            normalizer_input.file_meta,
            normalizer_input.raw_outputs,
        )

        # Convert to canonical format
        rule_result = _convert_to_canonical(
            extraction,
            normalizer_input.rule_meta,
            normalizer_input.file_meta,
            normalizer_input.raw_outputs,
        )

        logger.info(f"Normalization successful: {len(rule_result.findings)} findings, {len(rule_result.metrics)} metrics")

        return NormalizerOutput(
            rule_result=rule_result,
            success=True,
        )

    except Exception as e:
        logger.error(f"Normalization failed: {e}", exc_info=True)

        # Return empty result with error
        rule_result = RuleResult(
            rule_id=normalizer_input.rule_meta.rule_id,
            rule_name=normalizer_input.rule_meta.rule_name,
            rule_version=normalizer_input.rule_meta.rule_version,
            granularity=Granularity.FILE,
            issues=[f"Normalization failed: {str(e)}"],
        )

        return NormalizerOutput(
            rule_result=rule_result,
            success=False,
            error_message=str(e),
        )
