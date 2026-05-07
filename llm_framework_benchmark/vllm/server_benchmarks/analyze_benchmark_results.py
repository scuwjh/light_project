#!/usr/bin/env python3
"""
Benchmark Results Analyzer

Aggregates, visualizes, and analyzes vLLM server benchmark results.
Supports:
- Data aggregation/summary
- Line chart visualization
- Performance comparison analysis

Usage:
    python analyze_benchmark_results.py --output-dir ./analysis_results
    python analyze_benchmark_results.py --results-dir ./results --output-dir ./analysis
"""

import argparse
import json
from pathlib import Path
from typing import Dict, List, Any, Optional
from dataclasses import dataclass, field
import numpy as np
import matplotlib.pyplot as plt
import matplotlib
matplotlib.use('Agg')

# Default configuration
DEFAULT_RESULTS_DIR = Path(__file__).parent / "results"
DEFAULT_OUTPUT_DIR = Path(__file__).parent / "analysis_results"
METRICS = ["avg_latency", "p50_latency", "p90_latency", "p99_latency", "throughput", "time_to_first_token"]


@dataclass
class BenchmarkResult:
    """Single benchmark result"""
    benchmark_type: str
    config_name: str
    config_value: Any
    avg_latency: float
    p50_latency: float
    p90_latency: float
    p99_latency: float
    throughput: float
    time_to_first_token: float
    metadata: Dict = field(default_factory=dict)


@dataclass
class AggregatedResults:
    """Aggregated results for a benchmark type"""
    benchmark_type: str
    results: List[BenchmarkResult] = field(default_factory=list)
    best_config: Optional[str] = None
    best_throughput: float = 0
    worst_config: Optional[str] = None
    worst_throughput: float = 0
    latency_improvement_pct: float = 0
    throughput_improvement_pct: float = 0


def load_benchmark_results(results_dir: Path) -> Dict[str, List[BenchmarkResult]]:
    """Load all benchmark results from JSON files (recursively searches subdirectories)"""
    all_results = {}

    if not results_dir.exists():
        print(f"Results directory not found: {results_dir}")
        return all_results

    # Find all JSON files recursively
    json_files = list(results_dir.rglob("*.json"))
    if not json_files:
        print(f"No JSON files found in {results_dir}")
        return all_results

    for json_file in json_files:
        try:
            with open(json_file, 'r') as f:
                data = json.load(f)

            benchmark_type = json_file.stem.replace("_server_", "_").replace("_deepseek-ai_deepseek-llm-7b-chat", "")
            benchmark_type = benchmark_type.replace("_server", "")

            for result in data.get("results", []):
                config = result.get("config", {})
                config_name = list(config.keys())[0] if config else "unknown"
                config_value = list(config.values())[0] if config else None

                benchmark_result = BenchmarkResult(
                    benchmark_type=benchmark_type,
                    config_name=config_name,
                    config_value=config_value,
                    avg_latency=result.get("avg_latency", 0),
                    p50_latency=result.get("p50_latency", 0),
                    p90_latency=result.get("p90_latency", 0),
                    p99_latency=result.get("p99_latency", 0),
                    throughput=result.get("throughput", 0),
                    time_to_first_token=result.get("time_to_first_token", 0),
                    metadata=data.get("metadata", {})
                )

                if benchmark_type not in all_results:
                    all_results[benchmark_type] = []
                all_results[benchmark_type].append(benchmark_result)

        except Exception as e:
            print(f"Error loading {json_file}: {e}")

    return all_results


def aggregate_results(all_results: Dict[str, List[BenchmarkResult]]) -> Dict[str, AggregatedResults]:
    """Aggregate and analyze results for each benchmark type"""
    aggregated = {}

    for benchmark_type, results in all_results.items():
        # Sort by config value for consistent plotting
        try:
            sorted_results = sorted(results, key=lambda x: float(x.config_value) if isinstance(x.config_value, (int, float)) or (isinstance(x.config_value, str) and x.config_value.replace('.', '').replace('-', '').isdigit()) else 0)
        except (ValueError, TypeError):
            sorted_results = results

        # Find best and worst configurations
        best = max(results, key=lambda x: x.throughput)
        worst = min(results, key=lambda x: x.throughput)

        # Calculate improvements (if comparing boolean configs like prefix_caching)
        latency_improvement = 0
        throughput_improvement = 0
        if len(results) == 2:
            r1, r2 = results
            if isinstance(r1.config_value, bool) and isinstance(r2.config_value, bool):
                true_result = r1 if r1.config_value else r2
                false_result = r2 if r2.config_value == False else r1
                latency_improvement = ((false_result.avg_latency - true_result.avg_latency) / false_result.avg_latency) * 100
                throughput_improvement = ((true_result.throughput - false_result.throughput) / false_result.throughput) * 100

        aggregated[benchmark_type] = AggregatedResults(
            benchmark_type=benchmark_type,
            results=sorted_results,
            best_config=str(best.config_value),
            best_throughput=best.throughput,
            worst_config=str(worst.config_value),
            worst_throughput=worst.throughput,
            latency_improvement_pct=latency_improvement,
            throughput_improvement_pct=throughput_improvement
        )

    return aggregated


def generate_summary(aggregated: Dict[str, AggregatedResults]) -> str:
    """Generate text summary of all results"""
    lines = []
    lines.append("=" * 80)
    lines.append("vLLM Server Benchmark Analysis Summary")
    lines.append("=" * 80)
    lines.append("")

    for benchmark_type, data in aggregated.items():
        lines.append(f"\n## {benchmark_type.upper()}")
        lines.append("-" * 40)

        # Config summary
        lines.append(f"Number of configurations tested: {len(data.results)}")
        lines.append(f"Configurations: {[str(r.config_value) for r in data.results]}")
        lines.append("")

        # Performance summary
        lines.append("Performance Metrics:")
        lines.append(f"  Best configuration:  {data.best_config}")
        lines.append(f"  Best throughput:     {data.best_throughput:.2f} tokens/sec")
        lines.append(f"  Worst configuration: {data.worst_config}")
        lines.append(f"  Worst throughput:    {data.worst_throughput:.2f} tokens/sec")
        lines.append("")

        # Detail table
        lines.append("Detailed Results:")
        lines.append(f"{'Config':<15} {'Avg Latency':<12} {'P50':<10} {'P90':<10} {'P99':<10} {'Throughput':<12} {'TTFT':<10}")
        lines.append("-" * 80)

        for r in data.results:
            lines.append(f"{str(r.config_value):<15} {r.avg_latency:<12.4f} {r.p50_latency:<10.4f} {r.p90_latency:<10.4f} {r.p99_latency:<10.4f} {r.throughput:<12.2f} {r.time_to_first_token:<10.4f}")

        if data.throughput_improvement_pct != 0:
            lines.append("")
            lines.append(f"Optimization improvement: {data.throughput_improvement_pct:+.2f}% throughput, {data.latency_improvement_pct:+.2f}% latency")

        lines.append("")

    # Overall recommendations
    lines.append("\n" + "=" * 80)
    lines.append("OPTIMIZATION RECOMMENDATIONS")
    lines.append("=" * 80)

    for benchmark_type, data in aggregated.items():
        if len(data.results) > 1:
            best = data.best_config
            throughput_gain = ((data.best_throughput - data.worst_throughput) / data.worst_throughput) * 100
            if throughput_gain > 5:  # Only show significant improvements
                lines.append(f"- {benchmark_type}: Use '{best}' for +{throughput_gain:.1f}% throughput gain")

    return "\n".join(lines)


def generate_line_charts(all_results: Dict[str, List[BenchmarkResult]], charts_dir: Path):
    """Generate line charts for all benchmark types and metrics"""
    charts_dir.mkdir(parents=True, exist_ok=True)

    # Color scheme
    colors = plt.cm.tab10(np.linspace(0, 1, 10))

    for benchmark_type, results in all_results.items():
        if len(results) < 2:
            continue  # Skip single-point benchmarks

        # Get config values as x-axis (handle None values)
        config_values = []
        for r in results:
            val = r.config_value
            if val is None:
                val = "none"
            elif isinstance(val, (int, float)):
                val = float(val)
            else:
                try:
                    val = float(str(val).replace('.', '').replace('-', ''))
                except (ValueError, AttributeError):
                    val = str(val)
            config_values.append(val)

        # Create figure with subplots for each metric
        fig, axes = plt.subplots(2, 3, figsize=(15, 10))
        fig.suptitle(f'{benchmark_type.replace("_", " ").title()} - Performance Analysis', fontsize=14, fontweight='bold')

        metric_titles = {
            'avg_latency': 'Average Latency (s)',
            'p50_latency': 'P50 Latency (s)',
            'p90_latency': 'P90 Latency (s)',
            'p99_latency': 'P99 Latency (s)',
            'throughput': 'Throughput (tokens/s)',
            'time_to_first_token': 'Time to First Token (s)'
        }

        metric_keys = list(metric_titles.keys())

        for idx, (ax, metric) in enumerate(zip(axes.flat, metric_keys)):
            values = [getattr(r, metric) for r in results]

            # Plot line
            ax.plot(config_values, values, marker='o', linewidth=2, markersize=6, color=colors[idx])

            # Fill area under curve for better visibility
            ax.fill_between(config_values, values, alpha=0.2, color=colors[idx])

            ax.set_title(metric_titles[metric], fontsize=11)
            ax.set_xlabel('Configuration Value', fontsize=10)
            ax.grid(True, alpha=0.3)
            ax.tick_params(axis='x', rotation=45)

            # Add value labels on points
            for x, y in zip(config_values, values):
                ax.annotate(f'{y:.2f}', (x, y), textcoords="offset points", xytext=(0, 5), ha='center', fontsize=7)

        plt.tight_layout()

        # Save chart
        chart_file = charts_dir / f"{benchmark_type}_analysis.png"
        plt.savefig(chart_file, dpi=150, bbox_inches='tight')
        plt.close()

        print(f"Generated chart: {chart_file}")


def generate_comparison_charts(all_results: Dict[str, List[BenchmarkResult]], charts_dir: Path):
    """Generate comparison charts across benchmark types"""
    charts_dir.mkdir(parents=True, exist_ok=True)

    # Filter benchmarks with continuous x-axis (numeric config values)
    numeric_benchmarks = {}
    for benchmark_type, results in all_results.items():
        try:
            for r in results:
                if r.config_value is None:
                    raise ValueError("None value")
                float(r.config_value) if isinstance(r.config_value, (int, float)) else float(str(r.config_value).replace('.', '').replace('-', ''))
            numeric_benchmarks[benchmark_type] = results
        except (ValueError, TypeError):
            continue

    if not numeric_benchmarks:
        return

    # Throughput comparison chart
    _, ax = plt.subplots(figsize=(12, 7))

    colors = plt.cm.Set2(np.linspace(0, 1, len(numeric_benchmarks)))
    markers = ['o', 's', '^', 'D', 'v', '<', '>', 'p', 'h', '*']

    for idx, (benchmark_type, results) in enumerate(numeric_benchmarks.items()):
        config_values = [float(r.config_value) for r in results]
        throughputs = [r.throughput for r in results]

        ax.plot(config_values, throughputs, marker=markers[idx % len(markers)],
                linewidth=2, markersize=6, label=benchmark_type, color=colors[idx])

    ax.set_xlabel('Configuration Value', fontsize=12)
    ax.set_ylabel('Throughput (tokens/sec)', fontsize=12)
    ax.set_title('Throughput Comparison Across Benchmarks', fontsize=14, fontweight='bold')
    ax.legend(bbox_to_anchor=(1.02, 1), loc='upper left', fontsize=9)
    ax.grid(True, alpha=0.3)

    plt.tight_layout()
    chart_file = charts_dir / "throughput_comparison.png"
    plt.savefig(chart_file, dpi=150, bbox_inches='tight')
    plt.close()

    print(f"Generated comparison chart: {chart_file}")

    # Latency comparison chart
    _, ax = plt.subplots(figsize=(12, 7))

    for idx, (benchmark_type, results) in enumerate(numeric_benchmarks.items()):
        config_values = [float(r.config_value) for r in results]
        latencies = [r.avg_latency for r in results]

        ax.plot(config_values, latencies, marker=markers[idx % len(markers)],
                linewidth=2, markersize=6, label=benchmark_type, color=colors[idx])

    ax.set_xlabel('Configuration Value', fontsize=12)
    ax.set_ylabel('Average Latency (seconds)', fontsize=12)
    ax.set_title('Latency Comparison Across Benchmarks', fontsize=14, fontweight='bold')
    ax.legend(bbox_to_anchor=(1.02, 1), loc='upper left', fontsize=9)
    ax.grid(True, alpha=0.3)

    plt.tight_layout()
    chart_file = charts_dir / "latency_comparison.png"
    plt.savefig(chart_file, dpi=150, bbox_inches='tight')
    plt.close()

    print(f"Generated comparison chart: {chart_file}")


def generate_performance_report(aggregated: Dict[str, AggregatedResults]) -> str:
    """Generate detailed performance analysis report"""
    lines = []
    lines.append("=" * 80)
    lines.append("DETAILED PERFORMANCE ANALYSIS REPORT")
    lines.append("=" * 80)
    lines.append("")

    # Latency analysis
    lines.append("## LATENCY ANALYSIS")
    lines.append("-" * 40)

    latency_data = []
    for benchmark_type, data in aggregated.items():
        if data.results:
            min_latency = min(r.avg_latency for r in data.results)
            max_latency = max(r.avg_latency for r in data.results)
            latency_data.append((benchmark_type, min_latency, max_latency, max_latency - min_latency))

    latency_data.sort(key=lambda x: x[1])  # Sort by min latency

    lines.append(f"{'Benchmark':<25} {'Min (s)':<12} {'Max (s)':<12} {'Range (s)':<12}")
    lines.append("-" * 60)
    for benchmark_type, min_lat, max_lat, range_lat in latency_data:
        lines.append(f"{benchmark_type:<25} {min_lat:<12.4f} {max_lat:<12.4f} {range_lat:<12.4f}")

    lines.append("")

    # Throughput analysis
    lines.append("\n## THROUGHPUT ANALYSIS")
    lines.append("-" * 40)

    throughput_data = []
    for benchmark_type, data in aggregated.items():
        if data.results:
            min_tp = min(r.throughput for r in data.results)
            max_tp = max(r.throughput for r in data.results)
            throughput_data.append((benchmark_type, min_tp, max_tp, ((max_tp - min_tp) / min_tp) * 100))

    throughput_data.sort(key=lambda x: x[2], reverse=True)  # Sort by max throughput

    lines.append(f"{'Benchmark':<25} {'Min (t/s)':<12} {'Max (t/s)':<12} {'Variance %':<12}")
    lines.append("-" * 60)
    for benchmark_type, min_tp, max_tp, variance in throughput_data:
        lines.append(f"{benchmark_type:<25} {min_tp:<12.2f} {max_tp:<12.2f} {variance:<12.1f}%")

    lines.append("")

    # TTFT analysis
    lines.append("\n## TIME TO FIRST TOKEN (TTFT) ANALYSIS")
    lines.append("-" * 40)

    ttft_data = []
    for benchmark_type, data in aggregated.items():
        if data.results:
            avg_ttft = np.mean([r.time_to_first_token for r in data.results])
            ttft_data.append((benchmark_type, avg_ttft))

    ttft_data.sort(key=lambda x: x[1])

    lines.append(f"{'Benchmark':<25} {'Avg TTFT (s)':<15}")
    lines.append("-" * 40)
    for benchmark_type, avg_ttft in ttft_data:
        lines.append(f"{benchmark_type:<25} {avg_ttft:<15.4f}")

    lines.append("")

    # Best configurations summary
    lines.append("\n## BEST CONFIGURATIONS SUMMARY")
    lines.append("-" * 40)

    for benchmark_type, data in aggregated.items():
        if len(data.results) > 1:
            best = data.best_config
            best_tp = data.best_throughput
            worst_tp = data.worst_throughput
            improvement = ((best_tp - worst_tp) / worst_tp) * 100

            lines.append(f"\n{benchmark_type}:")
            lines.append(f"  Recommended: {best}")
            lines.append(f"  Expected throughput: {best_tp:.2f} tokens/sec")
            if improvement > 0:
                lines.append(f"  Improvement vs worst: +{improvement:.1f}%")

    return "\n".join(lines)


def main():
    """Main entry point"""
    parser = argparse.ArgumentParser(
        description="Analyze vLLM server benchmark results",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  python analyze_benchmark_results.py
  python analyze_benchmark_results.py --output-dir ./my_analysis
  python analyze_benchmark_results.py --results-dir ./my_results --output-dir ./my_analysis
        """
    )
    parser.add_argument(
        "--results-dir",
        type=str,
        default=str(DEFAULT_RESULTS_DIR),
        help=f"Directory containing benchmark result JSON files (default: {DEFAULT_RESULTS_DIR})"
    )
    parser.add_argument(
        "--output-dir",
        type=str,
        default=str(DEFAULT_OUTPUT_DIR),
        help=f"Directory to save analysis outputs (default: {DEFAULT_OUTPUT_DIR})"
    )

    args = parser.parse_args()

    # Convert to Path objects
    results_dir = Path(args.results_dir)
    output_dir = Path(args.output_dir)
    charts_dir = output_dir / "charts"
    summary_file = output_dir / "summary.txt"

    print("=" * 60)
    print("vLLM Benchmark Results Analyzer")
    print("=" * 60)

    # Create output directories
    output_dir.mkdir(parents=True, exist_ok=True)
    charts_dir.mkdir(parents=True, exist_ok=True)

    # Load results
    print(f"\nLoading results from: {results_dir}")
    all_results = load_benchmark_results(results_dir)
    print(f"Loaded {len(all_results)} benchmark types")

    if not all_results:
        print("No benchmark results found!")
        return

    for benchmark_type, results in all_results.items():
        print(f"  - {benchmark_type}: {len(results)} configurations")

    # Aggregate results
    print("\nAggregating results...")
    aggregated = aggregate_results(all_results)

    # Generate text summaries
    print("\nGenerating summary report...")
    summary = generate_summary(aggregated)
    with open(summary_file, 'w') as f:
        f.write(summary)
    print(f"Summary saved to: {summary_file}")

    # Generate performance report
    print("\nGenerating performance report...")
    report = generate_performance_report(aggregated)
    report_file = output_dir / "performance_report.txt"
    with open(report_file, 'w') as f:
        f.write(report)
    print(f"Report saved to: {report_file}")

    # Generate line charts
    print("\nGenerating line charts...")
    generate_line_charts(all_results, charts_dir)

    # Generate comparison charts
    print("\nGenerating comparison charts...")
    generate_comparison_charts(all_results, charts_dir)

    print("\n" + "=" * 60)
    print("Analysis complete!")
    print(f"Results: {output_dir}")
    print(f"Charts:  {charts_dir}")
    print("=" * 60)


if __name__ == "__main__":
    main()
