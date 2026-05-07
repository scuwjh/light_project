"""
Reliability evaluation intent resolution.

Parses user queries to extract ground truth and agent report file paths
for reliability evaluation (precision/recall analysis).
"""

from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Literal

from langchain_openai import ChatOpenAI
from pydantic import BaseModel, Field

from .config import EVAL_RUNS_DIR, OUTPUTS_DIR

logger = logging.getLogger(__name__)


class ReliabilityIntentParams(BaseModel):
    """Parameters for reliability evaluation task."""

    task_type: Literal["evaluate_reliability"] = "evaluate_reliability"
    ground_truth_file: str = Field(
        description="Ground truth file name or path (human check/reference)"
    )
    agent_report_file: str = Field(
        description="Agent report file name or path (to be evaluated)"
    )
    prompt_keys: list[str] | None = Field(
        default=None,
        description="Optional filter: only evaluate specific rules"
    )
    match_level: Literal["case_tag", "case_only"] = Field(
        default="case_tag",
        description="Matching granularity: case_tag or case_only"
    )
    confidence: float = Field(
        default=1.0,
        description="Confidence score for intent parsing"
    )
    inferred_fields: list[str] = Field(
        default_factory=list,
        description="Fields that were inferred by LLM"
    )


RELIABILITY_INTENT_PROMPT = """You are an intent parser for a reliability evaluation system.

Your task is to parse user queries about comparing evaluation reports and extract:
1. **ground_truth_file**: The reference file (human check, ground truth)
2. **agent_report_file**: The file being evaluated (agent output)
3. **match_level**: "case_tag" (default) or "case_only"
4. **prompt_keys**: Optional list of specific rules to evaluate

Common query patterns:
- "用 A 文件评价 B 文件"
- "用 催单+v170A+7.json 评价 催单+v170A+8.json"
- "比较 ground_truth.json 和 agent_report.json 的准确率"
- "用人工标注结果检查agent的催单检测准确性"

Rules:
1. The FIRST file mentioned is usually the ground truth (reference)
2. The SECOND file is usually the agent report (being evaluated)
3. Keywords like "人工", "标注", "ground truth", "参考" indicate ground truth
4. Keywords like "agent", "自动", "生成" indicate agent report
5. If only file names are given (no .json), assume they are in outputs/eval_runs/
6. Default match_level is "case_tag" unless user specifies "只看case" or "case_only"

Output JSON format:
{
  "ground_truth_file": "催单+v170A+7.json",
  "agent_report_file": "催单+v170A+8.json",
  "match_level": "case_tag",
  "prompt_keys": null,
  "confidence": 0.95,
  "inferred_fields": ["match_level"]
}

User query: {query}

Output only valid JSON, no explanation.
"""


def resolve_reliability_intent_node(state: dict) -> dict:
    """
    Parse user query to extract reliability evaluation parameters.

    Args:
        state: Graph state containing 'query'

    Returns:
        Updated state with 'reliability_params' and 'task_type'
    """
    from .graph import get_judge_model

    query = state.get("query", "")
    model = get_judge_model()

    logger.info(f"[ReliabilityIntent] Parsing query: {query}")

    # Use structured output for reliable JSON parsing
    structured_llm = model.with_structured_output(
        ReliabilityIntentParams,
        method="json_mode"
    )

    messages = [
        ("system", RELIABILITY_INTENT_PROMPT.format(query=query)),
        ("user", query)
    ]

    try:
        params = structured_llm.invoke(messages)
        logger.info(f"[ReliabilityIntent] Parsed params: {params.model_dump()}")

        # Resolve file paths
        gt_path = _resolve_file_path(params.ground_truth_file)
        agent_path = _resolve_file_path(params.agent_report_file)

        if not gt_path.exists():
            raise FileNotFoundError(f"Ground truth file not found: {gt_path}")
        if not agent_path.exists():
            raise FileNotFoundError(f"Agent report file not found: {agent_path}")

        # Update params with resolved paths
        params.ground_truth_file = str(gt_path)
        params.agent_report_file = str(agent_path)

        return {
            **state,
            "task_type": "evaluate_reliability",
            "reliability_params": params.model_dump(),
        }

    except Exception as e:
        logger.error(f"[ReliabilityIntent] Failed to parse query: {e}")
        return {
            **state,
            "task_type": "evaluate_reliability",
            "errors": state.get("errors", []) + [f"Intent parsing failed: {str(e)}"],
        }


def _resolve_file_path(file_name: str) -> Path:
    """
    Resolve file path by searching in known directories.

    Search order:
    1. Absolute path (if provided)
    2. outputs/eval_runs/
    3. outputs/ground_truth/
    4. outputs/

    Args:
        file_name: File name or path

    Returns:
        Resolved Path object
    """
    # If absolute path, return as-is
    path = Path(file_name)
    if path.is_absolute():
        return path

    # Search in known directories
    search_dirs = [
        EVAL_RUNS_DIR,
        OUTPUTS_DIR / "ground_truth",
        OUTPUTS_DIR,
    ]

    for directory in search_dirs:
        candidate = directory / file_name
        if candidate.exists():
            logger.info(f"[ReliabilityIntent] Resolved {file_name} -> {candidate}")
            return candidate

    # If not found, default to eval_runs (will fail later with clear error)
    return EVAL_RUNS_DIR / file_name
