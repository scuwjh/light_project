"""Embedding server benchmark CLI.

Usage:
    poetry run python scripts/bench_embedding_server.py --config scripts/bench_embedding_config.example.yaml
"""
from __future__ import annotations

import asyncio
import sys
from pathlib import Path

import click
import yaml

# Ensure project root is on sys.path
_PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(_PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(_PROJECT_ROOT))

from src.embedding_bench.runner import run_benchmark  # noqa: E402
from src.embedding_bench.schema import BenchConfig  # noqa: E402


@click.command()
@click.option(
    "--config", "-c",
    required=True,
    type=click.Path(exists=True, dir_okay=False, path_type=Path),
    help="Path to YAML config file.",
)
def main(config: Path) -> None:
    """Run embedding server benchmark from a YAML config."""
    with open(config, encoding="utf-8") as f:
        raw = yaml.safe_load(f)

    bench_config = BenchConfig(**raw)

    click.echo(f"config = {config.as_posix()}")
    click.echo(f"groups = {len(bench_config.groups)}")
    click.echo(f"output = {bench_config.defaults.output_file}")
    click.echo("")

    results = asyncio.run(run_benchmark(bench_config, _PROJECT_ROOT))

    click.echo(f"\nAll done. {len(results)} group(s) benchmarked.")
    click.echo(f"results_file = {bench_config.defaults.output_file}")


if __name__ == "__main__":
    main()
