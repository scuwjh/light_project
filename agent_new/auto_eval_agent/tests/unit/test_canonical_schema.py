"""
Unit tests for Canonical Schema
"""

import pytest
from src.schema.canonical import (
    CanonicalSchema,
    RunInfo,
    FileReport,
    RuleResult,
    Metric,
    Finding,
    Severity,
    Judgement,
    Granularity,
    validate_canonical,
    make_finding_id,
    truncate_text,
    slugify_tag,
)


def test_make_finding_id():
    """Test finding ID generation."""
    finding_id = make_finding_id("rush_order", "file1", "case_1", 0)
    assert finding_id == "rush_order_file1_case_1_0"

    finding_id_no_case = make_finding_id("rush_order", "file1", None, 0)
    assert finding_id_no_case == "rush_order_file1_0"


def test_truncate_text():
    """Test text truncation."""
    short_text = "Hello world"
    result, truncated = truncate_text(short_text, max_length=100)
    assert result == short_text
    assert truncated is False

    long_text = "a" * 7000
    result, truncated = truncate_text(long_text, max_length=6000)
    assert len(result) <= 6020  # 6000 + "[truncated]"
    assert truncated is True
    assert "[truncated]" in result


def test_slugify_tag():
    """Test tag slugification."""
    tag = slugify_tag("rush_order", "语境割裂")
    assert tag == "upsell.context_disconnect"

    tag = slugify_tag("time_frame", "时间线过近")
    assert tag == "timeframe.timeline_too_close"

    tag = slugify_tag("perspective_confusion", "视角混淆")
    assert tag == "perspective.视角混淆"  # Falls back to original if not in map


def test_metric_creation():
    """Test Metric model."""
    metric = Metric(
        name="total_cases",
        value=10,
        unit="count",
        description="Total number of cases"
    )
    assert metric.name == "total_cases"
    assert metric.value == 10
    assert metric.unit == "count"


def test_finding_creation():
    """Test Finding model."""
    finding = Finding(
        finding_id="test_finding_1",
        tag="upsell.context_disconnect",
        severity=Severity.HIGH,
        judgement=None,
        case_id="1",
        description="Test finding",
        reasoning="Test reasoning",
        evidence=[],
        confidence=0.9,
        is_uncertain=False,
    )
    assert finding.finding_id == "test_finding_1"
    assert finding.severity == Severity.HIGH
    assert finding.confidence == 0.9


def test_rule_result_creation():
    """Test RuleResult model."""
    rule_result = RuleResult(
        rule_id="rush_order",
        rule_name="Rush Order Detection",
        rule_version="1.0",
        granularity=Granularity.CASE,
        metrics=[
            Metric(name="total_cases", value=10, unit="count")
        ],
        findings=[],
        highlights=[],
        insights=[],
    )
    assert rule_result.rule_id == "rush_order"
    assert rule_result.granularity == Granularity.CASE
    assert len(rule_result.metrics) == 1


def test_canonical_schema_validation():
    """Test CanonicalSchema validation."""
    run_info = RunInfo(
        run_id="test_run_1",
        timestamp="2024-01-01T00:00:00Z",
        query="Test query",
        evaluation_mode="single_sub_item",
        evaluation_count=5,
        aggregation_method="voting",
        voting_threshold=0.5,
    )

    file_report = FileReport(
        file_id="file1",
        file_name="test.txt",
        total_cases=10,
        rule_results=[],
    )

    canonical = CanonicalSchema(
        run_info=run_info,
        files=[file_report],
    )

    assert canonical.schema_version == "1.0.0"
    assert canonical.run_info.run_id == "test_run_1"
    assert len(canonical.files) == 1

    # Test validation
    data = canonical.model_dump(mode="json")
    validated = validate_canonical(data)
    assert validated.run_info.run_id == "test_run_1"


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
