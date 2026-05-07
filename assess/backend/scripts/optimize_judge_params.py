#!/usr/bin/env python3
"""
Parameter Optimization Script for Judge Models

This script evaluates different parameter combinations for judge models to find
the best configuration based on human-annotated ground truth.

Usage:
    python scripts/optimize_judge_params.py --dry-run --max-combinations 5
    python scripts/optimize_judge_params.py --test-size 0.7 --temperature 0.0,0.3,0.7
"""

import asyncio
import argparse
import json
import os
import time
import random
from typing import List, Dict, Any
from itertools import product

import pandas as pd
from sklearn.model_selection import train_test_split
from sklearn.metrics import (
    accuracy_score,
    cohen_kappa_score,
    classification_report,
    confusion_matrix
)

# Add parent directory to path for imports
import sys
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.core.database import SessionLocal
from app.services.judgment_service import JudgmentService
from app.models.human_annotation import HumanAnnotation
from app.models.config import SystemConfig
from app.models.ctx import Ctx
from app.models.response import Response


def parse_args():
    """Parse command line arguments"""
    parser = argparse.ArgumentParser(
        description="Optimize judge model parameters by testing various combinations"
    )
    parser.add_argument(
        "--test-size",
        type=float,
        default=0.7,
        help="Proportion of data to use for testing (default: 0.7)"
    )
    parser.add_argument(
        "--max-combinations",
        type=int,
        default=50,
        help="Maximum number of parameter combinations to test (default: 50)"
    )
    parser.add_argument(
        "--temperature",
        default="0.0,0.3,0.7",
        help="Comma-separated temperature values to test (default: 0.0,0.3,0.7)"
    )
    parser.add_argument(
        "--fewshot-k",
        default="0,4,8",
        help="Comma-separated few-shot sizes to test (default: 0,4,8)"
    )
    parser.add_argument(
        "--fewshot-strategy",
        default="random,balanced",
        help="Comma-separated sampling strategies (default: random,balanced)"
    )
    parser.add_argument(
        "--output-dir",
        default="results/",
        help="Directory to save results (default: results/)"
    )
    parser.add_argument(
        "--metric",
        default="kappa",
        choices=["kappa", "accuracy", "f1"],
        help="Primary metric for optimization (default: kappa)"
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Run without calling LLM APIs (for testing)"
    )
    parser.add_argument(
        "--debug",
        action="store_true",
        help="Enable debug mode to print first few LLM responses"
    )
    parser.add_argument(
        "--concurrency",
        type=int,
        default=10,
        help="Maximum concurrent API calls (default: 10)"
    )
    return parser.parse_args()


def load_annotated_data(db):
    """
    Load all human-annotated data from the database.

    Returns:
        List of dictionaries containing annotation, ctx, response, and label
    """
    print("  Loading human annotations...")
    annotations = db.query(HumanAnnotation).filter(
        HumanAnnotation.grade.isnot(None),
        HumanAnnotation.reasoning.isnot(None)
    ).all()

    print(f"  Found {len(annotations)} annotations")

    # Associate ctx and response for each annotation
    data = []
    for ann in annotations:
        ctx = db.query(Ctx).filter(Ctx.ctx_id == ann.ctx_id).first()
        resp = db.query(Response).filter(Response.resp_id == ann.resp_id).first()

        if ctx and resp:
            data.append({
                "annotation": ann,
                "ctx": ctx,
                "response": resp,
                "label": ann.grade  # P/N/M
            })
        else:
            print(f"  Warning: Missing ctx or response for annotation {ann.annotation_id}")

    print(f"  Successfully loaded {len(data)} complete samples")
    return data


def split_data(data, test_size=0.7):
    """
    Split data into fewshot and test sets by ctx_id to avoid data leakage.

    Args:
        data: List of data samples
        test_size: Proportion of data for testing

    Returns:
        Tuple of (fewshot_set, test_set)
    """
    print("  Grouping samples by ctx_id...")

    # Group by ctx_id
    ctx_to_samples = {}
    for sample in data:
        ctx_id = sample["ctx"].ctx_id
        if ctx_id not in ctx_to_samples:
            ctx_to_samples[ctx_id] = []
        ctx_to_samples[ctx_id].append(sample)

    print(f"  Found {len(ctx_to_samples)} unique contexts")

    # Get ctx_ids and labels for stratification
    ctx_ids = list(ctx_to_samples.keys())
    labels = [ctx_to_samples[cid][0]["label"] for cid in ctx_ids]

    # Count label distribution
    from collections import Counter
    label_dist = Counter(labels)
    print(f"  Label distribution: {dict(label_dist)}")

    # Check if we have enough data
    if len(ctx_ids) < 2:
        print(f"\n  Warning: Only {len(ctx_ids)} context(s) available.")
        print("  For meaningful evaluation, at least 2 contexts are needed.")
        print("  Using all data for both fewshot and test (for demonstration)")
        return data, data

    # Split ctx_ids with stratification
    try:
        fewshot_ctx_ids, test_ctx_ids = train_test_split(
            ctx_ids,
            test_size=test_size,
            stratify=labels,
            random_state=42
        )
    except ValueError as e:
        print(f"  Warning: Stratified split failed ({e}), using random split")
        try:
            fewshot_ctx_ids, test_ctx_ids = train_test_split(
                ctx_ids,
                test_size=test_size,
                random_state=42
            )
        except ValueError as e2:
            print(f"  Warning: Random split also failed ({e2})")
            print("  Using 50-50 split manually")
            mid = len(ctx_ids) // 2
            if mid == 0:
                mid = 1
            fewshot_ctx_ids = ctx_ids[:mid]
            test_ctx_ids = ctx_ids[mid:]

    # Collect samples
    fewshot_set = [s for cid in fewshot_ctx_ids for s in ctx_to_samples[cid]]
    test_set = [s for cid in test_ctx_ids for s in ctx_to_samples[cid]]

    return fewshot_set, test_set


def generate_param_grid(args, db):
    """
    Generate parameter combinations for testing.

    Args:
        args: Command line arguments
        db: Database session

    Returns:
        List of tuples (judger, temperature, fewshot_k, strategy)
    """
    print("  Loading judger configurations...")

    # Load all judgers from system_configs
    judgers = db.query(SystemConfig).filter(
        SystemConfig.config_type == "judger"
    ).all()

    print(f"  Found {len(judgers)} judgers")

    if not judgers:
        raise ValueError("No judgers found in system_configs")

    # Parse parameters
    temperatures = [float(t.strip()) for t in args.temperature.split(",")]
    fewshot_ks = [int(k.strip()) for k in args.fewshot_k.split(",")]
    strategies = [s.strip() for s in args.fewshot_strategy.split(",")]

    print(f"  Temperature values: {temperatures}")
    print(f"  Few-shot k values: {fewshot_ks}")
    print(f"  Sampling strategies: {strategies}")

    # Generate all combinations
    combinations = list(product(judgers, temperatures, fewshot_ks, strategies))

    print(f"  Total combinations: {len(combinations)}")

    # Limit combinations if needed
    if len(combinations) > args.max_combinations:
        print(f"  Randomly sampling {args.max_combinations} combinations")
        random.seed(42)
        combinations = random.sample(combinations, args.max_combinations)

    return combinations


def build_prompt_with_fewshot(base_template, fewshot_examples):
    """
    Insert few-shot examples into the prompt template.

    Args:
        base_template: Base prompt template string
        fewshot_examples: List of example samples

    Returns:
        Prompt string with few-shot examples
    """
    if not fewshot_examples:
        return base_template

    # Build few-shot section
    fewshot_section = "\n\nHere are some examples of how to evaluate responses:\n\n"

    for i, example in enumerate(fewshot_examples, 1):
        fewshot_section += f"Example {i}:\n"
        fewshot_section += f"Context: {example['ctx'].msc_prompt}\n"
        fewshot_section += f"Response: {example['response'].content}\n"
        fewshot_section += f"Grade: {example['annotation'].grade}\n"
        fewshot_section += f"Reasoning: {example['annotation'].reasoning}\n\n"

    # Insert into template
    if "{fewshot_examples}" in base_template:
        return base_template.replace("{fewshot_examples}", fewshot_section)
    else:
        # Default: insert at beginning
        return fewshot_section + base_template


def sample_fewshots_from_set(fewshot_set, k, strategy, exclude_ctx_id):
    """
    Sample few-shot examples from the fewshot set.

    Args:
        fewshot_set: List of fewshot samples
        k: Number of examples to sample
        strategy: Sampling strategy (random, balanced, etc.)
        exclude_ctx_id: Context ID to exclude (avoid data leakage)

    Returns:
        List of sampled examples
    """
    # Filter out samples with the same ctx_id
    available = [s for s in fewshot_set if s["ctx"].ctx_id != exclude_ctx_id]

    if k == 0 or len(available) == 0:
        return []

    k = min(k, len(available))

    if strategy == "random":
        return random.sample(available, k)

    elif strategy == "balanced":
        # Sample evenly across labels
        by_label = {}
        for s in available:
            label = s["label"]
            if label not in by_label:
                by_label[label] = []
            by_label[label].append(s)

        samples = []
        labels = sorted(by_label.keys())
        per_label = k // len(labels)

        for label in labels:
            sample_count = min(per_label, len(by_label[label]))
            samples.extend(random.sample(by_label[label], sample_count))

        # Fill remaining slots if needed
        while len(samples) < k:
            remaining = [s for s in available if s not in samples]
            if not remaining:
                break
            samples.append(random.choice(remaining))

        return samples[:k]

    else:
        # Default to random sampling
        return random.sample(available, k)


def calculate_metrics(predictions, ground_truths):
    """
    Calculate evaluation metrics.

    Args:
        predictions: List of predicted grades
        ground_truths: List of true grades

    Returns:
        Dictionary containing accuracy, kappa, f1 scores, and confusion matrix
    """
    # Filter out None values
    valid_pairs = [(p, g) for p, g in zip(predictions, ground_truths) if p is not None]

    if not valid_pairs:
        return {
            "accuracy": 0.0,
            "kappa": 0.0,
            "f1_macro": 0.0,
            "f1_per_class": {},
            "confusion_matrix": [],
            "valid_predictions": 0,
            "total_predictions": len(predictions)
        }

    predictions_valid = [str(p).upper() for p, g in valid_pairs]
    ground_truths_valid = [str(g).upper() for p, g in valid_pairs]

    # Calculate metrics
    accuracy = accuracy_score(ground_truths_valid, predictions_valid)
    kappa = cohen_kappa_score(ground_truths_valid, predictions_valid)

    report = classification_report(
        ground_truths_valid,
        predictions_valid,
        output_dict=True,
        zero_division=0
    )
    f1_macro = report.get("macro avg", {}).get("f1-score", 0)

    # Get all unique labels from both predictions and ground truth
    all_labels = sorted(set(predictions_valid + ground_truths_valid))
    cm = confusion_matrix(ground_truths_valid, predictions_valid, labels=all_labels)

    return {
        "accuracy": round(accuracy, 4),
        "kappa": round(kappa, 4),
        "f1_macro": round(f1_macro, 4),
        "f1_per_class": {
            label: round(report.get(str(label), {}).get("f1-score", 0), 4)
            for label in all_labels
        },
        "confusion_matrix": cm.tolist(),
        "valid_predictions": len(valid_pairs),
        "total_predictions": len(predictions)
    }


async def evaluate_single_sample(test_sample, fewshot_set, judger, temperature, fewshot_k, strategy, prompt_template, args, judgment_service, debug_counter=None):
    """
    Evaluate a single test sample (for parallel execution).

    Args:
        test_sample: Single test sample
        fewshot_set: List of fewshot samples
        judger: Judger config
        temperature: Temperature value
        fewshot_k: Few-shot k value
        strategy: Sampling strategy
        prompt_template: Prompt template
        args: Command line arguments
        judgment_service: JudgmentService instance
        debug_counter: Shared counter for debug printing (dict with 'count' key)

    Returns:
        Tuple of (predicted_grade, ground_truth, error, debug_info)
    """
    try:
        # Sample few-shot examples (exclude current ctx_id)
        fewshot_examples = sample_fewshots_from_set(
            fewshot_set,
            k=fewshot_k,
            strategy=strategy,
            exclude_ctx_id=test_sample["ctx"].ctx_id
        )

        # Build prompt with few-shot examples
        prompt_content = build_prompt_with_fewshot(prompt_template, fewshot_examples)

        # Build judger config
        judger_config = {
            "judger_id": judger.config_key,
            "temperature": temperature,
            "prompt_content": prompt_content
        }

        # Call judgment
        debug_info = None
        if args.dry_run:
            # Dry run mode: random prediction
            predicted_grade = random.choice(["P", "N", "M"])
        else:
            # Create a new db session for this async task
            from app.core.database import SessionLocal
            task_db = SessionLocal()
            try:
                result = await judgment_service.judge_single_async(
                    resp_id=test_sample["response"].resp_id,
                    ctx_id=test_sample["ctx"].ctx_id,
                    judger_config=judger_config,
                    db=task_db
                )
            finally:
                task_db.close()
            predicted_grade = result.get("score")

            # Debug: print first few results
            if args.debug and debug_counter is not None:
                debug_counter['count'] += 1
                if debug_counter['count'] <= 3:
                    debug_info = {
                        "resp_id": test_sample["response"].resp_id,
                        "full_result": result,
                        "predicted": predicted_grade,
                        "ground_truth": test_sample["label"]
                    }
                    print(f"\n=== DEBUG Sample {debug_counter['count']} ===")
                    print(f"Response ID: {test_sample['response'].resp_id}")
                    print(f"Ground Truth: {test_sample['label']}")
                    print(f"Full Result: {json.dumps(result, indent=2, ensure_ascii=False)}")
                    print(f"Extracted Grade: {predicted_grade}")
                    print("=" * 60)

        return (predicted_grade, test_sample["label"], None, debug_info)

    except Exception as e:
        import traceback
        error_detail = {
            "resp_id": test_sample["response"].resp_id,
            "error": str(e),
            "traceback": traceback.format_exc()
        }
        if args.debug:
            print(f"\n=== ERROR in sample {test_sample['response'].resp_id} ===")
            print(error_detail["traceback"])
        return (None, test_sample["label"], error_detail, None)


async def evaluate_single_config(config, test_set, fewshot_set, db, args):
    """
    Evaluate a single parameter configuration on the test set.

    Args:
        config: Tuple of (judger, temperature, fewshot_k, strategy)
        test_set: List of test samples
        fewshot_set: List of fewshot samples
        db: Database session
        args: Command line arguments

    Returns:
        Dictionary containing config and metrics
    """
    judger, temperature, fewshot_k, strategy = config

    judgment_service = JudgmentService()

    # Get judger configuration
    judger_value = judger.config_value
    prompt_template = judger_value.get("prompt_template", "")

    # Create semaphore to limit concurrent API calls (avoid rate limiting)
    semaphore = asyncio.Semaphore(args.concurrency)

    # Debug counter for printing first few results
    debug_counter = {'count': 0} if args.debug else None

    async def evaluate_with_limit(sample):
        async with semaphore:
            return await evaluate_single_sample(
                sample, fewshot_set, judger, temperature, fewshot_k,
                strategy, prompt_template, args, judgment_service, debug_counter
            )

    # Execute all samples concurrently with rate limiting
    results = await asyncio.gather(*[evaluate_with_limit(sample) for sample in test_set])

    # Unpack results
    predictions = []
    ground_truths = []
    errors = []
    debug_samples = []

    for predicted_grade, ground_truth, error, debug_info in results:
        predictions.append(predicted_grade)
        ground_truths.append(ground_truth)
        if error:
            errors.append(error)
        if debug_info:
            debug_samples.append(debug_info)

    # Calculate metrics
    metrics = calculate_metrics(predictions, ground_truths)

    return {
        "config": {
            "judger_id": judger.config_key,
            "judger_name": judger_value.get("display_name", judger.config_key),
            "model": judger_value.get("llm_backend", {}).get("model"),
            "temperature": temperature,
            "fewshot_k": fewshot_k,
            "fewshot_strategy": strategy
        },
        "metrics": metrics,
        "errors": errors if errors else None
    }


async def main():
    """Main execution function"""
    args = parse_args()
    db = SessionLocal()

    print("\n" + "=" * 60)
    print("Parameter Optimization for Judge Models")
    print("=" * 60)

    try:
        # Step 1: Load data
        print("\n=== Step 1: Loading Data ===")
        all_data = load_annotated_data(db)

        if len(all_data) == 0:
            print("\nError: No annotated data found in the database!")
            print("Please add human annotations first.")
            return

        print(f"\nTotal samples: {len(all_data)}")

        # Step 2: Split data
        print("\n=== Step 2: Splitting Data ===")
        fewshot_set, test_set = split_data(all_data, test_size=args.test_size)
        print(f"\nFew-shot set size: {len(fewshot_set)}")
        print(f"Test set size: {len(test_set)}")

        # Step 3: Generate parameter grid
        print("\n=== Step 3: Generating Parameter Grid ===")
        param_combinations = generate_param_grid(args, db)
        print(f"\nParameter combinations to test: {len(param_combinations)}")

        if args.dry_run:
            print("\n*** DRY RUN MODE: No actual LLM calls will be made ***")

        # Step 4: Evaluate all configurations
        print("\n=== Step 4: Evaluating Configurations ===")
        results = []

        for i, config in enumerate(param_combinations, 1):
            judger, temp, k, strat = config
            print(f"\n[{i}/{len(param_combinations)}] Evaluating:")
            print(f"  Judger: {judger.config_key}")
            print(f"  Temperature: {temp}")
            print(f"  Few-shot k: {k}")
            print(f"  Strategy: {strat}")

            result = await evaluate_single_config(
                config, test_set, fewshot_set, db, args
            )
            results.append(result)

            print(f"  -> Accuracy: {result['metrics']['accuracy']}")
            print(f"  -> Kappa: {result['metrics']['kappa']}")
            print(f"  -> F1 (macro): {result['metrics']['f1_macro']}")

        # Step 5: Save results
        print("\n=== Step 5: Saving Results ===")
        os.makedirs(args.output_dir, exist_ok=True)
        timestamp = int(time.time())

        # Save JSON report
        json_path = os.path.join(
            args.output_dir,
            f"optimization_report_{timestamp}.json"
        )
        with open(json_path, "w", encoding="utf-8") as f:
            json.dump({
                "metadata": {
                    "timestamp": timestamp,
                    "total_combinations": len(param_combinations),
                    "test_set_size": len(test_set),
                    "fewshot_set_size": len(fewshot_set),
                    "dry_run": args.dry_run,
                    "primary_metric": args.metric
                },
                "results": results
            }, f, indent=2, ensure_ascii=False)

        print(f"JSON report saved: {json_path}")

        # Save CSV summary
        csv_data = []
        for r in results:
            row = {**r["config"], **r["metrics"]}
            # Remove confusion_matrix from CSV (too complex)
            row.pop("confusion_matrix", None)
            row.pop("f1_per_class", None)
            csv_data.append(row)

        df = pd.DataFrame(csv_data)
        csv_path = os.path.join(
            args.output_dir,
            f"optimization_summary_{timestamp}.csv"
        )
        df.to_csv(csv_path, index=False)
        print(f"CSV summary saved: {csv_path}")

        # Find and display best configuration
        print("\n=== Best Configuration ===")
        best_result = max(results, key=lambda x: x["metrics"][args.metric])

        print(f"\nOptimizing for: {args.metric}")
        print(f"Best {args.metric}: {best_result['metrics'][args.metric]}")
        print("\nBest Configuration:")
        print(json.dumps(best_result["config"], indent=2, ensure_ascii=False))
        print("\nMetrics:")
        metrics_display = {k: v for k, v in best_result["metrics"].items()
                          if k not in ["confusion_matrix", "f1_per_class"]}
        print(json.dumps(metrics_display, indent=2, ensure_ascii=False))

        print("\n" + "=" * 60)
        print("Optimization Complete!")
        print("=" * 60)

    except Exception as e:
        print(f"\nError during execution: {e}")
        import traceback
        traceback.print_exc()

    finally:
        db.close()


if __name__ == "__main__":
    asyncio.run(main())
