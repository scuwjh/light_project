"""
File I/O utilities.

Provides consistent file reading/writing with proper encoding.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from .config import (
    TEST_RESULTS_DIR,
    EVAL_RUNS_DIR,
    EVAL_INDEX_FILE,
)


def list_test_result_files() -> list[Path]:
    """List all test result files."""
    if not TEST_RESULTS_DIR.exists():
        raise FileNotFoundError(f"Directory not found: {TEST_RESULTS_DIR}")
    return sorted(TEST_RESULTS_DIR.glob("*.txt"))


def read_test_result(file_path: Path) -> str:
    """Read a test result file."""
    return file_path.read_text(encoding="utf-8")


def write_run_log(
    run_id: str,
    query: str,
    selected_file: str,
    final_conclusion: dict[str, Any],
    json_path: Path,
    md_path: Path,
    compare_targets: list[str],
) -> dict[str, Any]:
    """
    Write evaluation run log (JSON + Markdown).

    Args:
        run_id: Unique run identifier
        query: User query
        selected_file: File that was evaluated
        final_conclusion: Evaluation conclusion
        json_path: Path to JSON report
        md_path: Path to Markdown report
        compare_targets: Comparison targets

    Returns:
        Index record dict
    """
    timestamp = datetime.now(timezone.utc).isoformat()

    # Write JSON report
    run_record = {
        "run_id": run_id,
        "timestamp": timestamp,
        "query": query,
        "selected_file": selected_file,
        "final_conclusion": final_conclusion,
    }
    json_path.write_text(
        json.dumps(run_record, ensure_ascii=False, indent=2),
        encoding="utf-8"
    )

    # Write index record
    index_record = {
        "run_id": run_id,
        "timestamp": timestamp,
        "query": query,
        "selected_file": selected_file,
        "json_report_path": str(json_path),
        "markdown_report_path": str(md_path),
        "compare_targets": compare_targets,
    }

    # Append to index file
    EVAL_INDEX_FILE.parent.mkdir(parents=True, exist_ok=True)
    with EVAL_INDEX_FILE.open("a", encoding="utf-8") as f:
        f.write(json.dumps(index_record, ensure_ascii=False) + "\n")

    return index_record


def ensure_output_dir() -> Path:
    """Ensure eval runs directory exists."""
    EVAL_RUNS_DIR.mkdir(parents=True, exist_ok=True)
    return EVAL_RUNS_DIR


# Import datetime for timestamp
from datetime import datetime, timezone
