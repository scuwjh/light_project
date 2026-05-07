"""
Unit tests for reliability evaluation functionality.

Tests precision/recall computation, finding extraction, and report generation.
"""

import json
from pathlib import Path

import pytest

from src.agent.reliability_eval import (
    load_canonical_report,
    extract_finding_keys,
    compute_metrics,
    group_metrics_by_dimension,
    extract_examples,
    _build_finding_map,
)
from src.schema.canonical import CanonicalSchema


# Fixtures path
FIXTURES_DIR = Path(__file__).parent / "fixtures"
GT_REPORT_PATH = FIXTURES_DIR / "gt_report.json"
AGENT_REPORT_PATH = FIXTURES_DIR / "agent_report.json"


@pytest.fixture
def gt_canonical():
    """Load ground truth canonical report."""
    return load_canonical_report(GT_REPORT_PATH)


@pytest.fixture
def agent_canonical():
    """Load agent canonical report."""
    return load_canonical_report(AGENT_REPORT_PATH)


class TestLoadCanonicalReport:
    """Tests for load_canonical_report function."""

    def test_load_valid_report(self, gt_canonical):
        """Test loading a valid canonical report."""
        assert isinstance(gt_canonical, CanonicalSchema)
        assert gt_canonical.schema_version == "1.0.0"
        assert len(gt_canonical.files) == 1
        assert gt_canonical.files[0].file_id == "test_batch"

    def test_load_nonexistent_file(self):
        """Test loading a nonexistent file raises FileNotFoundError."""
        with pytest.raises(FileNotFoundError):
            load_canonical_report(FIXTURES_DIR / "nonexistent.json")

    def test_report_structure(self, gt_canonical):
        """Test that loaded report has expected structure."""
        file_report = gt_canonical.files[0]
        assert file_report.total_cases == 3
        assert len(file_report.rule_results) == 1

        rule_result = file_report.rule_results[0]
        assert rule_result.rule_id == "rush_order"
        assert len(rule_result.findings) == 5


class TestExtractFindingKeys:
    """Tests for extract_finding_keys function."""

    def test_extract_case_tag_keys(self, gt_canonical):
        """Test extracting keys with case_tag match level."""
        keys = extract_finding_keys(gt_canonical, "case_tag")

        # Ground truth has 5 findings
        assert len(keys) == 5

        # Check specific keys exist
        expected_keys = [
            ("rush_order", "test_batch", "1", "upsell.upsell.context_disconnect"),
            ("rush_order", "test_batch", "1", "upsell.upsell.perspective_error"),
            ("rush_order", "test_batch", "2", "upsell.upsell.high_frequency_push"),
            ("rush_order", "test_batch", "3", "upsell.upsell.high_frequency_push"),
            ("rush_order", "test_batch", "3", "upsell.upsell.context_disconnect"),
        ]

        for key in expected_keys:
            assert key in keys

    def test_extract_case_only_keys(self, gt_canonical):
        """Test extracting keys with case_only match level."""
        keys = extract_finding_keys(gt_canonical, "case_only")

        # With case_only, multiple findings in same case collapse to one key
        # Case 1: 2 findings -> 1 key
        # Case 2: 1 finding -> 1 key
        # Case 3: 2 findings -> 1 key
        # Total: 3 unique keys
        assert len(keys) == 3

        expected_keys = [
            ("rush_order", "test_batch", "1"),
            ("rush_order", "test_batch", "2"),
            ("rush_order", "test_batch", "3"),
        ]

        for key in expected_keys:
            assert key in keys

    def test_extract_with_prompt_key_filter(self, gt_canonical):
        """Test extracting keys with prompt_keys filter."""
        # Filter by rush_order (should return all)
        keys = extract_finding_keys(gt_canonical, "case_tag", ["rush_order"])
        assert len(keys) == 5

        # Filter by non-existent rule (should return empty)
        keys = extract_finding_keys(gt_canonical, "case_tag", ["nonexistent_rule"])
        assert len(keys) == 0

    def test_invalid_match_level(self, gt_canonical):
        """Test that invalid match_level raises ValueError."""
        with pytest.raises(ValueError, match="Invalid match_level"):
            extract_finding_keys(gt_canonical, "invalid_level")


class TestComputeMetrics:
    """Tests for compute_metrics function."""

    def test_perfect_match(self):
        """Test metrics when ground truth and prediction are identical."""
        gt_keys = {("rule", "file", "1", "tag1"), ("rule", "file", "2", "tag2")}
        pr_keys = {("rule", "file", "1", "tag1"), ("rule", "file", "2", "tag2")}

        metrics = compute_metrics(gt_keys, pr_keys)

        assert metrics["tp"] == 2
        assert metrics["fp"] == 0
        assert metrics["fn"] == 0
        assert metrics["precision"] == 1.0
        assert metrics["recall"] == 1.0
        assert metrics["f1"] == 1.0

    def test_with_fp_and_fn(self):
        """Test metrics with false positives and false negatives."""
        gt_keys = {
            ("rule", "file", "1", "tag1"),
            ("rule", "file", "2", "tag2"),
            ("rule", "file", "3", "tag3"),
        }
        pr_keys = {
            ("rule", "file", "1", "tag1"),  # TP
            ("rule", "file", "2", "tag2"),  # TP
            ("rule", "file", "4", "tag4"),  # FP
            ("rule", "file", "5", "tag5"),  # FP
        }

        metrics = compute_metrics(gt_keys, pr_keys)

        assert metrics["tp"] == 2
        assert metrics["fp"] == 2
        assert metrics["fn"] == 1  # tag3 missed
        assert metrics["precision"] == 0.5  # 2/(2+2)
        assert metrics["recall"] == round(2/3, 3)  # 2/(2+1)
        assert metrics["f1"] == round(2 * 0.5 * (2/3) / (0.5 + 2/3), 3)

    def test_empty_prediction(self):
        """Test metrics when prediction is empty."""
        gt_keys = {("rule", "file", "1", "tag1")}
        pr_keys = set()

        metrics = compute_metrics(gt_keys, pr_keys)

        assert metrics["tp"] == 0
        assert metrics["fp"] == 0
        assert metrics["fn"] == 1
        assert metrics["precision"] == 0.0
        assert metrics["recall"] == 0.0
        assert metrics["f1"] == 0.0

    def test_empty_ground_truth(self):
        """Test metrics when ground truth is empty."""
        gt_keys = set()
        pr_keys = {("rule", "file", "1", "tag1")}

        metrics = compute_metrics(gt_keys, pr_keys)

        assert metrics["tp"] == 0
        assert metrics["fp"] == 1
        assert metrics["fn"] == 0
        assert metrics["precision"] == 0.0
        assert metrics["recall"] == 0.0
        assert metrics["f1"] == 0.0


class TestGroupMetricsByDimension:
    """Tests for group_metrics_by_dimension function."""

    def test_overall_metrics(self, gt_canonical, agent_canonical):
        """Test overall metrics computation."""
        grouped = group_metrics_by_dimension(
            gt_canonical, agent_canonical, "case_tag"
        )

        overall = grouped["overall"]

        # Expected: TP=3, FP=2, FN=2
        # GT: context_disconnect(1), perspective_error(1), high_frequency_push(2,3), context_disconnect(3)
        # Agent: context_disconnect(1), high_frequency_push(2,3), aggressive_tone(1), premature_upsell(2)
        # TP: context_disconnect(1), high_frequency_push(2), high_frequency_push(3)
        # FP: aggressive_tone(1), premature_upsell(2)
        # FN: perspective_error(1), context_disconnect(3)

        assert overall["tp"] == 3
        assert overall["fp"] == 2
        assert overall["fn"] == 2
        assert overall["precision"] == 0.6  # 3/(3+2)
        assert overall["recall"] == 0.6  # 3/(3+2)

    def test_by_prompt_key(self, gt_canonical, agent_canonical):
        """Test metrics grouped by prompt_key."""
        grouped = group_metrics_by_dimension(
            gt_canonical, agent_canonical, "case_tag"
        )

        by_prompt_key = grouped["by_prompt_key"]

        # Only one rule in test data
        assert "rush_order" in by_prompt_key
        rush_metrics = by_prompt_key["rush_order"]

        assert rush_metrics["tp"] == 3
        assert rush_metrics["fp"] == 2
        assert rush_metrics["fn"] == 2

    def test_by_file(self, gt_canonical, agent_canonical):
        """Test metrics grouped by file_id."""
        grouped = group_metrics_by_dimension(
            gt_canonical, agent_canonical, "case_tag"
        )

        by_file = grouped["by_file"]

        # Only one file in test data
        assert "test_batch" in by_file
        file_metrics = by_file["test_batch"]

        assert file_metrics["tp"] == 3
        assert file_metrics["fp"] == 2
        assert file_metrics["fn"] == 2

    def test_case_only_matching(self, gt_canonical, agent_canonical):
        """Test metrics with case_only match level."""
        grouped = group_metrics_by_dimension(
            gt_canonical, agent_canonical, "case_only"
        )

        overall = grouped["overall"]

        # With case_only:
        # GT: cases 1, 2, 3
        # Agent: cases 1, 2, 3
        # All match -> TP=3, FP=0, FN=0
        assert overall["tp"] == 3
        assert overall["fp"] == 0
        assert overall["fn"] == 0
        assert overall["precision"] == 1.0
        assert overall["recall"] == 1.0


class TestExtractExamples:
    """Tests for extract_examples function."""

    def test_extract_fp_examples(self, gt_canonical, agent_canonical):
        """Test extracting false positive examples."""
        gt_keys = extract_finding_keys(gt_canonical, "case_tag")
        pr_keys = extract_finding_keys(agent_canonical, "case_tag")

        metrics = compute_metrics(gt_keys, pr_keys)
        examples = extract_examples(
            metrics["fp_keys"],
            metrics["fn_keys"],
            gt_canonical,
            agent_canonical,
            top_n=5,
        )

        fp_examples = examples["fp"]

        # Should have 2 FP examples
        assert len(fp_examples) == 2

        # Check structure
        for ex in fp_examples:
            assert "key" in ex
            assert "finding" in ex
            assert "reason" in ex
            assert "false positive" in ex["reason"].lower()

    def test_extract_fn_examples(self, gt_canonical, agent_canonical):
        """Test extracting false negative examples."""
        gt_keys = extract_finding_keys(gt_canonical, "case_tag")
        pr_keys = extract_finding_keys(agent_canonical, "case_tag")

        metrics = compute_metrics(gt_keys, pr_keys)
        examples = extract_examples(
            metrics["fp_keys"],
            metrics["fn_keys"],
            gt_canonical,
            agent_canonical,
            top_n=5,
        )

        fn_examples = examples["fn"]

        # Should have 2 FN examples
        assert len(fn_examples) == 2

        # Check structure
        for ex in fn_examples:
            assert "key" in ex
            assert "finding" in ex
            assert "reason" in ex
            assert "false negative" in ex["reason"].lower()

    def test_top_n_limit(self, gt_canonical, agent_canonical):
        """Test that top_n limits number of examples."""
        gt_keys = extract_finding_keys(gt_canonical, "case_tag")
        pr_keys = extract_finding_keys(agent_canonical, "case_tag")

        metrics = compute_metrics(gt_keys, pr_keys)
        examples = extract_examples(
            metrics["fp_keys"],
            metrics["fn_keys"],
            gt_canonical,
            agent_canonical,
            top_n=1,
        )

        # Should limit to 1 example each
        assert len(examples["fp"]) <= 1
        assert len(examples["fn"]) <= 1


class TestBuildFindingMap:
    """Tests for _build_finding_map helper function."""

    def test_build_map(self, gt_canonical):
        """Test building finding map from canonical report."""
        finding_map = _build_finding_map(gt_canonical)

        # Should have entries for both case_tag and case_only keys
        # 5 findings * 2 key types = at least 5 unique entries
        assert len(finding_map) >= 5

        # Check that we can retrieve findings by key
        key_case_tag = ("rush_order", "test_batch", "1", "upsell.upsell.context_disconnect")
        assert key_case_tag in finding_map

        finding = finding_map[key_case_tag]
        assert finding.case_id == "1"
        assert finding.tag == "upsell.upsell.context_disconnect"


class TestIntegration:
    """Integration tests using test fixtures."""

    def test_full_evaluation_workflow(self, gt_canonical, agent_canonical):
        """Test complete evaluation workflow with fixtures."""
        # Extract keys
        gt_keys = extract_finding_keys(gt_canonical, "case_tag")
        pr_keys = extract_finding_keys(agent_canonical, "case_tag")

        # Compute metrics
        metrics = compute_metrics(gt_keys, pr_keys)

        # Verify expected results
        assert metrics["tp"] == 3
        assert metrics["fp"] == 2
        assert metrics["fn"] == 2
        assert metrics["precision"] == 0.6
        assert metrics["recall"] == 0.6

        # Extract examples
        examples = extract_examples(
            metrics["fp_keys"],
            metrics["fn_keys"],
            gt_canonical,
            agent_canonical,
        )

        assert len(examples["fp"]) == 2
        assert len(examples["fn"]) == 2

    def test_grouped_metrics_workflow(self, gt_canonical, agent_canonical):
        """Test grouped metrics computation."""
        grouped = group_metrics_by_dimension(
            gt_canonical, agent_canonical, "case_tag"
        )

        # Verify all dimensions present
        assert "overall" in grouped
        assert "by_prompt_key" in grouped
        assert "by_file" in grouped

        # Verify consistency
        overall = grouped["overall"]
        by_rule = grouped["by_prompt_key"]["rush_order"]

        # Since there's only one rule, overall should match by_rule
        assert overall["tp"] == by_rule["tp"]
        assert overall["fp"] == by_rule["fp"]
        assert overall["fn"] == by_rule["fn"]


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
