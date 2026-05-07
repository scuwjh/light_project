"""
Configuration and constants management.

All paths, registries, and default parameters are centralized here.
Supports override via environment variables and CLI arguments.
"""

from __future__ import annotations

import os
from enum import Enum
from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field


# ==================== Paths ====================

# Base directory
PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
DATA_DIR = PROJECT_ROOT / "data"
OUTPUTS_DIR = PROJECT_ROOT / "outputs"
EVAL_RUNS_DIR = OUTPUTS_DIR / "eval_runs"
RAW_JUDGE_RESPONSE_DIR = OUTPUTS_DIR / "raw_judge_response"
RELIABILITY_REPORTS_DIR = OUTPUTS_DIR / "reliability_reports"
REPORTS_DIR = OUTPUTS_DIR / "reports"
GROUND_TRUTH_DIR = OUTPUTS_DIR / "ground_truth"
EVAL_INDEX_FILE = OUTPUTS_DIR / "eval_index.jsonl"
LOG_DIR = PROJECT_ROOT / "logs"

# Legacy alias for backward compatibility
TEST_RESULTS_DIR = OUTPUTS_DIR

# Ensure directories exist
DATA_DIR.mkdir(exist_ok=True)
OUTPUTS_DIR.mkdir(exist_ok=True)
EVAL_RUNS_DIR.mkdir(exist_ok=True)
RAW_JUDGE_RESPONSE_DIR.mkdir(exist_ok=True)
RELIABILITY_REPORTS_DIR.mkdir(exist_ok=True)
REPORTS_DIR.mkdir(exist_ok=True)
GROUND_TRUTH_DIR.mkdir(exist_ok=True)
LOG_DIR.mkdir(exist_ok=True)


# ==================== Default Values ====================

DEFAULT_CONCURRENCY = 5
DEFAULT_EVALUATION_COUNT = 3
DEFAULT_TEMPERATURE = 0.0


# ==================== Workflow Directory Management ====================

def init_workflow_directory(
    rule_name: str,
    file_name: str,
    evaluation_count: int,
    order_text: str,
    prompt_text: str,
    prompt_keys: list[str] | None = None,
) -> Path:
    """
    Initialize workflow directory structure for a new evaluation run.

    Creates directory structure:
    {规则}+{文件名}+{评估次数}/
        ├── order.txt
        ├── prompt.txt
        ├── judge/
        └── review/

    For multi-rule scenarios, files are distinguished by naming:
    - judge/{run_idx}_{rule_name}.md
    - review/{run_idx}_{rule_name}_{case_id}.md

    Args:
        rule_name: English rule name (e.g., "rush_order" or "rush_order+time_frame")
        file_name: Cleaned file name without extension (e.g., "v1.6.9")
        evaluation_count: Number of evaluation rounds
        order_text: Order message content
        prompt_text: Rule prompt content
        prompt_keys: List of prompt keys (for multi-rule scenarios, not used in directory structure)

    Returns:
        Path to the workflow directory
    """
    # Create workflow directory name
    workflow_name = f"{rule_name}+{file_name}+{evaluation_count}"
    workflow_dir = RAW_JUDGE_RESPONSE_DIR / workflow_name

    # Create flat directory structure (same for single and multi-rule)
    workflow_dir.mkdir(exist_ok=True)
    (workflow_dir / "judge").mkdir(exist_ok=True)
    (workflow_dir / "review").mkdir(exist_ok=True)

    # Write order.txt
    (workflow_dir / "order.txt").write_text(order_text, encoding="utf-8")

    # Write prompt.txt
    (workflow_dir / "prompt.txt").write_text(prompt_text, encoding="utf-8")

    return workflow_dir


# ==================== Enums ====================

class EvaluationType(Enum):
    """评估规则类型"""
    VIOLATION = "violation"  # 违规检测型
    QUALITY = "quality"      # 质量分析型
    HYBRID = "hybrid"        # 混合型（同时包含违规检测和质量分析）


class EvaluationMode(Enum):
    SINGLE_SUB_ITEM = "single_sub_item"  # 单个子项评估
    SINGLE_CONVERSATION = "single_conversation"  # 单个订单评估


# ==================== Prompt Registry ====================

# Import prompts - lazy loading to avoid circular imports
def _load_prompt_registry() -> dict[str, str]:
    """Load prompt registry from prompt modules."""
    from prompts.rules import (
        context_fit,
        detail_description,
        empathy_evaluate,
        explore_question,
        give_suggestion,
        go_procedure,
        name_hallucination,
        perspective_confusion,
        reading_no_dob,
        repeat_question,
        rush_order,
        star_sign,
        time_frame,
        user_blame,
        visual_image,
    )

    return {
        "context_fit": context_fit.prompt,
        "detail_description": detail_description.prompt,
        "empathy_evaluate": empathy_evaluate.prompt,
        "explore_question": explore_question.prompt,
        "give_suggestion": give_suggestion.prompt,
        "go_procedure": go_procedure.prompt,
        "name_hallucination": name_hallucination.prompt,
        "perspective_confusion": perspective_confusion.prompt,
        "reading_no_dob": reading_no_dob.prompt,
        "repeat_question": repeat_question.prompt,
        "rush_order": rush_order.prompt,
        "star_sign": star_sign.prompt,
        "time_frame": time_frame.prompt,
        "user_blame": user_blame.prompt,
        "visual_image": visual_image.prompt,
    }


def _load_evaluation_type_map() -> dict[str, EvaluationType]:
    """Load evaluation type mapping."""
    return {
        "context_fit": EvaluationType.QUALITY,
        "detail_description": EvaluationType.VIOLATION,
        "empathy_evaluate": EvaluationType.QUALITY,
        "explore_question": EvaluationType.QUALITY,
        "give_suggestion": EvaluationType.QUALITY,
        "go_procedure": EvaluationType.VIOLATION,
        "name_hallucination": EvaluationType.VIOLATION,
        "perspective_confusion": EvaluationType.VIOLATION,
        "reading_no_dob": EvaluationType.VIOLATION,
        "repeat_question": EvaluationType.VIOLATION,
        "rush_order": EvaluationType.HYBRID,
        "star_sign": EvaluationType.VIOLATION,
        "time_frame": EvaluationType.QUALITY,
        "user_blame": EvaluationType.VIOLATION,
        "visual_image": EvaluationType.QUALITY,
    }


# Rule name mapping (English key -> Chinese name)
RULE_NAME_MAP = {
    "context_fit": "上下文匹配",
    "detail_description": "细节描写",
    "empathy_evaluate": "共情评估",
    "explore_question": "探索性问题",
    "give_suggestion": "行动建议",
    "go_procedure": "流程检查",
    "name_hallucination": "姓名幻觉",
    "perspective_confusion": "视角混淆",
    "reading_no_dob": "未获取dob就解读",
    "repeat_question": "重复提问",
    "rush_order": "催单",
    "star_sign": "星座",
    "time_frame": "时间框架",
    "user_blame": "用户指责",
    "visual_image": "画面感",
}


# Lazy-loaded registry (initialized on first access)
_prompt_registry: dict[str, str] | None = None
_evaluation_type_map: dict[str, EvaluationType] | None = None


def PROMPT_REGISTRY() -> dict[str, str]:
    """Get prompt registry (lazy loaded)."""
    global _prompt_registry
    if _prompt_registry is None:
        _prompt_registry = _load_prompt_registry()
    return _prompt_registry


def EVALUATION_TYPE_MAP() -> dict[str, EvaluationType]:
    """Get evaluation type map (lazy loaded)."""
    global _evaluation_type_map
    if _evaluation_type_map is None:
        _evaluation_type_map = _load_evaluation_type_map()
    return _evaluation_type_map


def get_evaluation_type(prompt_key: str) -> EvaluationType:
    """获取规则类型"""
    return EVALUATION_TYPE_MAP().get(prompt_key, EvaluationType.VIOLATION)


# ==================== Rule Model Configuration ====================

# Per-rule model and temperature settings (optional)
# If a rule is not listed here, it will use the default judge model and temperature
RULE_MODEL_CONFIG: dict[str, dict[str, Any]] = {
    "explore_question": {
        "model": "openai/gpt-5.2",
        "temperature": 0.5
    },
    "reading_no_dob": {
        "model": "openai/gpt-5.2",
        "temperature": 0.3
    },
    "repeat_question": {
        "model": "openai/gpt-5.2",
        "temperature": 0.4
    },
    "user_blame": {
        "model": "openai/gpt-5.2",
        "temperature": 0.3
    }

    
    # Example:
    # "rush_order": {
    #     "model": "openai/gpt-4",
    #     "temperature": 0.7
    # },
}


def get_rule_model_config(prompt_key: str) -> dict[str, Any]:
    """
    Get model configuration for a specific rule.

    Args:
        prompt_key: Rule name

    Returns:
        Dict with 'model' and 'temperature' keys, or empty dict if using defaults
    """
    return RULE_MODEL_CONFIG.get(prompt_key, {})


# ==================== Config Model ====================

class Config(BaseModel):
    """Application configuration with environment variable support."""

    # LLM settings
    api_base: str = Field(default_factory=lambda: os.getenv("API_BASE", ""))
    api_key: str = Field(default_factory=lambda: os.getenv("API_KEY", ""))
    judge_model: str = Field(default_factory=lambda: os.getenv("JUDGE_MODEL", "openai/gpt-5.2"))
    review_model: str = Field(default_factory=lambda: os.getenv("REVIEW_MODEL", "openai/gpt-5.2"))
    temperature: float = Field(
        default_factory=lambda: float(os.getenv("TEMPERATURE", str(DEFAULT_TEMPERATURE)))
    )

    # Concurrency settings
    concurrency_limit: int = Field(
        default_factory=lambda: int(os.getenv("CONCURRENCY_LIMIT", str(DEFAULT_CONCURRENCY)))
    )
    max_evaluation_count: int = Field(
        default_factory=lambda: int(os.getenv("MAX_EVAL_COUNT", "20"))
    )

    # Paths (computed, not stored)
    @property
    def test_results_dir(self) -> Path:
        return TEST_RESULTS_DIR

    @property
    def eval_runs_dir(self) -> Path:
        return EVAL_RUNS_DIR

    @property
    def eval_index_file(self) -> Path:
        return EVAL_INDEX_FILE

    @property
    def log_dir(self) -> Path:
        return LOG_DIR

    def validate(self) -> None:
        """Validate configuration."""
        if not self.api_base:
            raise ValueError("API_BASE environment variable is required")
        if not self.api_key:
            raise ValueError("API_KEY environment variable is required")


# Singleton config instance
_config: Config | None = None


def get_config(**overrides: Any) -> Config:
    """
    Get application configuration.

    Args:
        **overrides: Optional overrides for config values

    Returns:
        Config instance
    """
    global _config
    if _config is None:
        _config = Config()
    # Apply any overrides
    if overrides:
        _config = _config.model_copy(update=overrides)
    return _config


def reset_config() -> None:
    """Reset config singleton (for testing)."""
    global _config
    _config = None
