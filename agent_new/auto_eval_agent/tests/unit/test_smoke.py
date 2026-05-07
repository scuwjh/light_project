"""
Smoke test for the refactored agent.

Tests the core data flow with mocked LLM calls.
"""

import pytest
from unittest.mock import MagicMock, patch
from pathlib import Path

# Add project root to path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))


class TestParsing:
    """Test parsing utilities."""

    def test_parse_conversation_blocks(self):
        """Test conversation block parsing."""
        from src.agent.parsing import parse_conversation_blocks, normalize_case_id

        text = """file: conversation_001
User: Hello
Advisor: Hi

====
file: conversation_002
User: Test
Advisor: Response"""

        cases = parse_conversation_blocks(text)

        assert len(cases) == 2
        assert cases[0]["case_id"] == "001"
        assert cases[0]["case_id_norm"] == "1"
        assert cases[1]["case_id"] == "002"
        assert cases[1]["case_id_norm"] == "2"

    def test_normalize_case_id(self):
        """Test case ID normalization."""
        from src.agent.parsing import normalize_case_id

        assert normalize_case_id("conversation_001") == "1"
        assert normalize_case_id("001") == "1"
        assert normalize_case_id("1") == "1"
        assert normalize_case_id("conversation_conversation_005") == "5"
        # Extracts numeric part from any string
        assert normalize_case_id("abc123") == "123"

    def test_build_case_map(self):
        """Test case map building."""
        from src.agent.parsing import build_case_map

        cases = [
            {"case_id": "1", "case_id_norm": "1", "content": "test1"},
            {"case_id": "2", "case_id_norm": "2", "content": "test2"},
        ]

        case_map = build_case_map(cases)

        assert "1" in case_map
        assert "2" in case_map
        assert case_map["1"]["content"] == "test1"


class TestConfig:
    """Test configuration."""

    def test_config_defaults(self):
        """Test default configuration values."""
        from src.agent.config import get_config, reset_config

        reset_config()
        config = get_config()

        assert config.concurrency_limit == 5
        assert config.voting_threshold == 0.5
        assert config.anchor_confidence_threshold == 0.7

    def test_config_env_override(self, monkeypatch):
        """Test environment variable override."""
        from src.agent.config import reset_config, DEFAULT_VOTING_THRESHOLD

        reset_config()
        monkeypatch.setenv("CONCURRENCY_LIMIT", "10")
        # Note: voting_threshold doesn't have env var support in current config
        # It uses the default value

        from src.agent.config import get_config
        config = get_config()

        assert config.concurrency_limit == 10
        # voting_threshold uses default since no env var support yet


class TestIntent:
    """Test intent resolution."""

    def test_evaluation_type_enum(self):
        """Test evaluation type enum values."""
        from src.agent.config import EvaluationType

        assert EvaluationType.VIOLATION.value == "violation"
        assert EvaluationType.QUALITY.value == "quality"
        assert EvaluationType.HYBRID.value == "hybrid"

    def test_get_evaluation_type(self):
        """Test get_evaluation_type function."""
        from src.agent.config import get_evaluation_type

        # These should return the enum values (not strings)
        result = get_evaluation_type("rush_order")
        assert result.value == "hybrid"

        result = get_evaluation_type("time_frame")
        assert result.value == "quality"

        result = get_evaluation_type("perspective_confusion")
        assert result.value == "violation"


class TestAggregation:
    """Test aggregation functions."""

    def test_aggregate_voting(self):
        """Test voting aggregation."""
        from src.agent.aggregate import aggregate_voting

        all_target_maps = [
            {"rush_order": {"1": {"语境割裂"}}},
            {"rush_order": {"1": {"语境割裂"}}},
            {"rush_order": {"1": {"语境割裂"}}},
        ]

        result = aggregate_voting(
            all_target_maps=all_target_maps,
            prompt_keys=["rush_order"],
            evaluation_count=3,
            threshold=0.5,
        )

        assert "aggregated_targets" in result
        assert result["aggregated_targets"]["rush_order"]["1"][0]["percentage"] == 1.0


class TestJudgeRunner:
    """Test judge runner."""

    def test_judge_output_structure(self):
        """Test JudgeOutput dataclass."""
        from src.agent.interfaces import JudgeOutput

        output = JudgeOutput(
            prompt_key="rush_order",
            content_type="text",
            content="test content"
        )

        assert output.prompt_key == "rush_order"
        assert output.content_type == "text"
        assert output.content == "test content"

    def test_judge_output_json_type(self):
        """Test JudgeOutput with JSON content."""
        from src.agent.interfaces import JudgeOutput

        output = JudgeOutput(
            prompt_key="require_dob",
            content_type="json",
            content={"result": "test"}
        )

        assert output.content_type == "json"
        assert output.content["result"] == "test"


class TestLegacyReport:
    """Test legacy report generation."""

    def test_generate_markdown_report_legacy(self):
        """Test legacy markdown report generation."""
        from src.agent.legacy import generate_markdown_report_legacy
        from src.agent.config import EvaluationType

        # rush_order is HYBRID type, needs dict format with metrics
        conclusion = {
            "evaluation_mode": "single_sub_item",
            "file": "test.txt",
            "prompt_keys": ["time_frame"],  # Use quality type for simple test
            "evaluation_count": 5,
            "aggregation_method": "voting",
            "voting_threshold": 0.8,
            "violations_by_standard": {
                "time_frame": {
                    "metrics": {"total_orders": 10, "good_count": 5},
                    "overall_analysis": "Test analysis"
                }
            }
        }

        report = generate_markdown_report_legacy(conclusion, "test query")

        assert "# 📊 评估报告" in report
        assert "test query" in report
        assert "⚙️ 评估配置" in report


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
