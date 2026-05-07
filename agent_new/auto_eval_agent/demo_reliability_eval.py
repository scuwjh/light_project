"""
Demonstration script for reliability evaluation feature.

Shows how to use the new reliability evaluation capability to compare
ground truth against agent reports.
"""

from pathlib import Path

from src.agent.reliability_eval import (
    load_canonical_report,
    extract_finding_keys,
    compute_metrics,
    group_metrics_by_dimension,
    extract_examples,
)


def demo_basic_comparison():
    """Demonstrate basic reliability evaluation."""
    print("=" * 70)
    print("RELIABILITY EVALUATION DEMO")
    print("=" * 70)
    print()

    # Load test fixtures
    fixtures_dir = Path(__file__).parent / "tests" / "fixtures"
    gt_path = fixtures_dir / "gt_report.json"
    agent_path = fixtures_dir / "agent_report.json"

    print(f"📁 Ground Truth: {gt_path.name}")
    print(f"📁 Agent Report: {agent_path.name}")
    print()

    # Load reports
    print("Loading canonical reports...")
    gt_canonical = load_canonical_report(gt_path)
    agent_canonical = load_canonical_report(agent_path)
    print(f"✓ Ground truth: {len(gt_canonical.files[0].rule_results[0].findings)} findings")
    print(f"✓ Agent report: {len(agent_canonical.files[0].rule_results[0].findings)} findings")
    print()

    # Extract keys (case_tag mode)
    print("Extracting finding keys (case_tag mode)...")
    gt_keys = extract_finding_keys(gt_canonical, "case_tag")
    agent_keys = extract_finding_keys(agent_canonical, "case_tag")
    print(f"✓ Ground truth keys: {len(gt_keys)}")
    print(f"✓ Agent keys: {len(agent_keys)}")
    print()

    # Compute metrics
    print("Computing metrics...")
    metrics = compute_metrics(gt_keys, agent_keys)
    print(f"✓ True Positives (TP): {metrics['tp']}")
    print(f"✓ False Positives (FP): {metrics['fp']}")
    print(f"✓ False Negatives (FN): {metrics['fn']}")
    print()

    # Display metrics
    print("=" * 70)
    print("METRICS SUMMARY")
    print("=" * 70)
    print(f"Precision: {metrics['precision']:.1%} (TP / (TP + FP))")
    print(f"Recall:    {metrics['recall']:.1%} (TP / (TP + FN))")
    print(f"F1 Score:  {metrics['f1']:.3f}")
    print()

    # Extract examples
    print("=" * 70)
    print("FALSE POSITIVE EXAMPLES")
    print("=" * 70)
    examples = extract_examples(
        metrics["fp_keys"],
        metrics["fn_keys"],
        gt_canonical,
        agent_canonical,
        top_n=3,
    )

    for i, ex in enumerate(examples["fp"], 1):
        finding = ex["finding"]
        print(f"\nFP {i}: {finding['tag']}")
        print(f"  Case ID: {finding['case_id']}")
        print(f"  Description: {finding['description']}")
        print(f"  Reason: {ex['reason']}")

    print()
    print("=" * 70)
    print("FALSE NEGATIVE EXAMPLES")
    print("=" * 70)

    for i, ex in enumerate(examples["fn"], 1):
        finding = ex["finding"]
        print(f"\nFN {i}: {finding['tag']}")
        print(f"  Case ID: {finding['case_id']}")
        print(f"  Description: {finding['description']}")
        print(f"  Reason: {ex['reason']}")

    print()


def demo_grouped_metrics():
    """Demonstrate grouped metrics by dimension."""
    print("=" * 70)
    print("GROUPED METRICS DEMO")
    print("=" * 70)
    print()

    # Load test fixtures
    fixtures_dir = Path(__file__).parent / "tests" / "fixtures"
    gt_path = fixtures_dir / "gt_report.json"
    agent_path = fixtures_dir / "agent_report.json"

    gt_canonical = load_canonical_report(gt_path)
    agent_canonical = load_canonical_report(agent_path)

    # Compute grouped metrics
    print("Computing metrics grouped by dimension...")
    grouped = group_metrics_by_dimension(
        gt_canonical, agent_canonical, "case_tag"
    )
    print()

    # Overall
    print("OVERALL METRICS:")
    overall = grouped["overall"]
    print(f"  TP: {overall['tp']}, FP: {overall['fp']}, FN: {overall['fn']}")
    print(f"  Precision: {overall['precision']:.1%}")
    print(f"  Recall: {overall['recall']:.1%}")
    print(f"  F1: {overall['f1']:.3f}")
    print()

    # By rule
    print("METRICS BY RULE:")
    for rule_id, metrics in grouped["by_prompt_key"].items():
        print(f"  {rule_id}:")
        print(f"    TP: {metrics['tp']}, FP: {metrics['fp']}, FN: {metrics['fn']}")
        print(f"    Precision: {metrics['precision']:.1%}, Recall: {metrics['recall']:.1%}")
    print()

    # By file
    print("METRICS BY FILE:")
    for file_id, metrics in grouped["by_file"].items():
        print(f"  {file_id}:")
        print(f"    TP: {metrics['tp']}, FP: {metrics['fp']}, FN: {metrics['fn']}")
        print(f"    Precision: {metrics['precision']:.1%}, Recall: {metrics['recall']:.1%}")
    print()


def demo_case_only_mode():
    """Demonstrate case_only matching mode."""
    print("=" * 70)
    print("CASE_ONLY MODE DEMO")
    print("=" * 70)
    print()

    # Load test fixtures
    fixtures_dir = Path(__file__).parent / "tests" / "fixtures"
    gt_path = fixtures_dir / "gt_report.json"
    agent_path = fixtures_dir / "agent_report.json"

    gt_canonical = load_canonical_report(gt_path)
    agent_canonical = load_canonical_report(agent_path)

    # Compare case_tag vs case_only
    print("Comparing match levels...")
    print()

    # case_tag
    gt_keys_tag = extract_finding_keys(gt_canonical, "case_tag")
    agent_keys_tag = extract_finding_keys(agent_canonical, "case_tag")
    metrics_tag = compute_metrics(gt_keys_tag, agent_keys_tag)

    print("CASE_TAG MODE (granular - matches specific tags):")
    print(f"  Ground truth keys: {len(gt_keys_tag)}")
    print(f"  Agent keys: {len(agent_keys_tag)}")
    print(f"  TP: {metrics_tag['tp']}, FP: {metrics_tag['fp']}, FN: {metrics_tag['fn']}")
    print(f"  Precision: {metrics_tag['precision']:.1%}, Recall: {metrics_tag['recall']:.1%}")
    print()

    # case_only
    gt_keys_only = extract_finding_keys(gt_canonical, "case_only")
    agent_keys_only = extract_finding_keys(agent_canonical, "case_only")
    metrics_only = compute_metrics(gt_keys_only, agent_keys_only)

    print("CASE_ONLY MODE (coarse - matches any finding in case):")
    print(f"  Ground truth keys: {len(gt_keys_only)}")
    print(f"  Agent keys: {len(agent_keys_only)}")
    print(f"  TP: {metrics_only['tp']}, FP: {metrics_only['fp']}, FN: {metrics_only['fn']}")
    print(f"  Precision: {metrics_only['precision']:.1%}, Recall: {metrics_only['recall']:.1%}")
    print()

    print("INTERPRETATION:")
    print("  - case_tag: Strict matching - each specific violation must match")
    print("  - case_only: Lenient matching - just checks if case has any violation")
    print()


if __name__ == "__main__":
    # Run all demos
    demo_basic_comparison()
    print("\n" * 2)
    demo_grouped_metrics()
    print("\n" * 2)
    demo_case_only_mode()

    print("=" * 70)
    print("DEMO COMPLETE")
    print("=" * 70)
    print()
    print("Next steps:")
    print("  1. Place ground truth files in outputs/ground_truth/")
    print("  2. Run evaluation with query: '用 gt.json 评价 agent.json'")
    print("  3. Check outputs/reliability_reports/ for results")
    print()
