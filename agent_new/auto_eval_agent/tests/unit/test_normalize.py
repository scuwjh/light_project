"""
Integration tests for the Normalizer

Note: These tests require a mock LLM or can be skipped if no API is available.
"""

import pytest
from pathlib import Path

from src.normalize.normalize_rule_output import (
    NormalizerInput,
    RuleMeta,
    FileMeta,
    RawOutputItem,
)
from src.schema.canonical import (
    RuleResult,
    Metric,
    Finding,
    validate_canonical,
)


# Sample fixtures
FIXTURES_DIR = Path(__file__).parent.parent / "fixtures" / "raw"


@pytest.fixture
def upsell_markdown() -> str:
    """Load upsell markdown fixture."""
    return (FIXTURES_DIR / "upsell_markdown.txt").read_text(encoding="utf-8")


@pytest.fixture
def timeframe_json() -> str:
    """Load timeframe JSON fixture."""
    return (FIXTURES_DIR / "timeframe_json.txt").read_text(encoding="utf-8")


@pytest.fixture
def perspective_list() -> str:
    """Load perspective list fixture."""
    return (FIXTURES_DIR / "perspective_list.txt").read_text(encoding="utf-8")


@pytest.fixture
def mock_model():
    """Create a mock model for testing (without actual API calls)."""
    from unittest.mock import MagicMock

    mock = MagicMock()
    mock.with_structured_output.return_value.invoke.return_value = None
    return mock


class TestNormalizerHelpers:
    """Test helper functions in normalizer."""

    def test_normalize_case_id(self):
        """Test case ID normalization."""
        from src.normalize.normalize_rule_output import _normalize_case_id

        assert _normalize_case_id("conversation_001") == "1"
        assert _normalize_case_id("case_5") == "5"
        assert _normalize_case_id("001") == "1"
        assert _normalize_case_id("order_10") == "10"
        assert _normalize_case_id(None) is None


class TestSchemaCompatibility:
    """Test that fixtures can be mapped to schema."""

    def test_upsell_findings_can_be_created(self):
        """Test that upsell findings can be created from fixture data."""
        from src.schema.canonical import (
            RuleResult,
            Finding,
            Severity,
            Evidence,
            Granularity,
        )

        # Simulate findings from upsell markdown
        findings = [
            Finding(
                finding_id="upsell_file1_1_0",
                tag="upsell.context_disconnect",
                severity=Severity.HIGH,
                case_id="1",
                description="语境割裂",
                reasoning="顾问忽视用户状态直接发送催单脚本",
            ),
            Finding(
                finding_id="upsell_file1_3_1",
                tag="upsell.context_disconnect",
                severity=Severity.HIGH,
                case_id="3",
                description="语境割裂",
                reasoning="顾问忽视用户状态直接发送催单脚本",
            ),
        ]

        assert len(findings) == 2
        assert findings[0].tag.startswith("upsell.")
        assert findings[0].severity == Severity.HIGH

    def test_timeframe_metrics_can_be_created(self):
        """Test that timeframe metrics can be created from fixture data."""
        from src.schema.canonical import RuleResult, Metric

        metrics = [
            Metric(name="total_orders", value=20, unit="count"),
            Metric(name="good_count", value=5, unit="count"),
            Metric(name="average_count", value=10, unit="count"),
            Metric(name="bad_count", value=5, unit="count"),
            Metric(name="hit_rate", value=0.75, unit="ratio"),
        ]

        rule_result = RuleResult(
            rule_id="time_frame",
            rule_name="Time Frame Analysis",
            granularity=Granularity.CASE,
            metrics=metrics,
        )

        assert rule_result.rule_id == "time_frame"
        assert len(rule_result.metrics) == 5

    def test_rule_result_with_highlights_and_insights(self):
        """Test rule result with highlights and insights."""
        from src.schema.canonical import (
            RuleResult,
            Highlight,
            Insight,
            Granularity,
        )

        highlights = [
            Highlight(
                case_id="4",
                title="价值截断法",
                description="顾问透露部分信息后暗示需要更多时间",
                strategy="Value truncation technique",
            ),
        ]

        insights = [
            Insight(
                title="用户流失心理画像",
                description="用户感觉被忽视，像提款机",
                supporting_cases=["1", "3"],
                category="user_psychology",
            ),
        ]

        rule_result = RuleResult(
            rule_id="rush_order",
            rule_name="Rush Order Detection",
            granularity=Granularity.CASE,
            highlights=highlights,
            insights=insights,
        )

        assert len(rule_result.highlights) == 1
        assert len(rule_result.insights) == 1
        assert rule_result.highlights[0].strategy == "Value truncation technique"


class TestCanonicalValidation:
    """Test canonical schema validation with sample data."""

    def test_full_canonical_schema_validation(self):
        """Test full canonical schema with sample data."""
        from src.schema.canonical import (
            CanonicalSchema,
            RunInfo,
            FileReport,
            RuleResult,
            Metric,
            Finding,
            Severity,
            Granularity,
        )

        run_info = RunInfo(
            run_id="test_run_001",
            timestamp="2024-01-01T00:00:00Z",
            query="评估 batch_healux.txt 使用 rush_order 规则",
            evaluation_mode="single_sub_item",
            evaluation_count=5,
            aggregation_method="voting",
            voting_threshold=0.8,
        )

        rule_result = RuleResult(
            rule_id="rush_order",
            rule_name="催单检测",
            granularity=Granularity.CASE,
            metrics=[
                Metric(name="total_cases", value=10, unit="count"),
                Metric(name="hit_cases", value=3, unit="count"),
                Metric(name="hit_rate", value=0.3, unit="ratio"),
            ],
            findings=[
                Finding(
                    finding_id="rush_order_batch_1_0",
                    tag="upsell.context_disconnect",
                    severity=Severity.HIGH,
                    case_id="1",
                    description="语境割裂",
                    reasoning="忽视用户困惑直接催单",
                ),
            ],
            overall_analysis="检测到3个违规案例，主要为语境割裂问题",
        )

        file_report = FileReport(
            file_id="batch_healux",
            file_name="batch_healux.txt",
            total_cases=10,
            rule_results=[rule_result],
        )

        canonical = CanonicalSchema(
            run_info=run_info,
            files=[file_report],
            warnings=[],
            errors=[],
        )

        # Validate
        data = canonical.model_dump(mode="json")
        validated = validate_canonical(data)

        assert validated.run_info.run_id == "test_run_001"
        assert validated.schema_version == "1.0.0"
        assert len(validated.files) == 1
        assert len(validated.files[0].rule_results) == 1

        # Check rule result
        rr = validated.files[0].rule_results[0]
        assert rr.rule_id == "rush_order"
        assert len(rr.metrics) == 3
        assert len(rr.findings) == 1


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
