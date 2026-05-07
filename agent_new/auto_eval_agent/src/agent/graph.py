"""
Graph workflow builder.

Constructs the LangGraph workflow with all nodes.
"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any, TypedDict

from langchain_openai import ChatOpenAI
from langgraph.graph import END, StateGraph

from .config import (
    EvaluationMode,
    PROMPT_REGISTRY,
    get_rule_model_config,
    get_config,
)
from .intent import resolve_intent, validate_intent_params
from .judge import run_judge_loop
from .parsing import parse_conversation_blocks, build_case_map, normalize_case_id
from .simplify_finalize import simplify_finalize
from .review import review_judge_outputs, format_review_summary
from .legacy import generate_legacy_conclusion, generate_legacy_conclusion_old
from .reliability_intent import resolve_reliability_intent_node
from .reliability_eval import reliability_eval_node
from .final_report_node import final_report_node
from .parse_judge_output import parse_judge_outputs_node


logger = logging.getLogger(__name__)

# Global model references (injected at build time)
_judge_model: ChatOpenAI | None = None
_review_model: ChatOpenAI | None = None
_parse_model: ChatOpenAI | None = None
_concurrency_limit: int = 5


def set_models(
    judge: ChatOpenAI,
    review: ChatOpenAI | None = None,
    parse: ChatOpenAI | None = None,
    concurrency: int = 5,
) -> None:
    """Set global model references for nodes to use."""
    global _judge_model, _review_model, _parse_model, _concurrency_limit
    _judge_model = judge
    _review_model = review
    _parse_model = parse
    _concurrency_limit = concurrency


def get_judge_model() -> ChatOpenAI:
    """Get the judge model, raising if not set."""
    if _judge_model is None:
        raise RuntimeError("Judge model not set. Call set_models() first.")
    return _judge_model


def get_review_model() -> ChatOpenAI | None:
    """Get the review model (may be None)."""
    return _review_model


def get_parse_model() -> ChatOpenAI | None:
    """Get the parse model (may be None, will use regex fallback)."""
    return _parse_model


# ==================== State Definitions ====================

class AgentState(TypedDict, total=False):
    """LangGraph state definition."""
    # Base fields
    query: str
    task_type: str  # "run_evaluation" or "evaluate_reliability"
    files: list[str]
    file_map: dict[str, str]
    selected_file: str
    test_result_text: str
    cases: list[dict]
    case_map: dict

    # Config fields
    evaluation_mode: EvaluationMode
    prompt_keys: list[str]
    conversation_id: str | None
    evaluation_count: int

    # Workflow directories for saving raw responses (one per rule)
    workflow_dirs: dict[str, Path]

    # Judge results
    all_judge_outputs: list[dict]

    # Parse results (standardized JSON format) - 新增
    parsed_judge_outputs: list[dict[str, Any]]

    # Review results (list aligned with all_judge_outputs)
    reviewed_outputs: list[dict[str, Any]]

    # Final output
    final_conclusion: dict

    # Reliability evaluation fields
    reliability_params: dict[str, Any]
    reliability_result: dict[str, Any]
    output_files: dict[str, str]

    # Validation
    warnings: list[str]
    validation_errors: list[str]
    errors: list[str]


# ==================== Node Functions ====================

def detect_task_type_node(state: AgentState) -> AgentState:
    """
    Detect task type from query.

    Routes to either:
    - "run_evaluation": Normal evaluation workflow
    - "evaluate_reliability": Reliability evaluation (precision/recall)
    """
    query = state.get("query", "").lower()

    # Keywords indicating reliability evaluation
    reliability_keywords = [
        "评价", "比较", "准确", "precision", "recall", "ground truth",
        "人工", "标注", "参考", "检查", "对比", "可靠性"
    ]

    # Check if query contains reliability keywords and file comparison pattern
    is_reliability = any(keyword in query for keyword in reliability_keywords)

    # Additional check: look for "用 X 评价 Y" or "比较 X 和 Y" patterns
    has_comparison_pattern = ("评价" in query or "比较" in query or "对比" in query)

    if is_reliability and has_comparison_pattern:
        task_type = "evaluate_reliability"
        logger.info(f"[TaskType] Detected: {task_type}")
    else:
        task_type = "run_evaluation"
        logger.info(f"[TaskType] Detected: {task_type} (default)")

    return {"task_type": task_type}


def route_by_task_type(state: AgentState) -> str:
    """Route to different workflows based on task type."""
    task_type = state.get("task_type", "run_evaluation")

    if task_type == "evaluate_reliability":
        return "resolve_reliability_intent"
    return "resolve_intent"


def resolve_intent_node(state: AgentState) -> AgentState:
    """Node: Resolve user intent."""
    files = _list_test_result_files()
    file_map = {f.name: str(f) for f in files}
    prompt_keys = list(PROMPT_REGISTRY().keys())

    intent_params = resolve_intent(
        state["query"], list(file_map.keys()), prompt_keys, get_judge_model()
    )

    eval_mode = EvaluationMode.SINGLE_SUB_ITEM if intent_params.evaluation_mode == "single_sub_item" else EvaluationMode.SINGLE_CONVERSATION

    return {
        "files": list(file_map.keys()),
        "file_map": file_map,
        "selected_file": intent_params.file_name,
        "evaluation_mode": eval_mode,
        "prompt_keys": intent_params.prompt_keys,
        "conversation_id": intent_params.conversation_id,
        "evaluation_count": intent_params.evaluation_count,
        "warnings": [],
        "validation_errors": [],
    }


def validate_intent_node(state: AgentState) -> AgentState:
    """Node: Validate intent parameters."""
    from .intent import IntentParams

    intent_params = IntentParams(
        evaluation_mode=state["evaluation_mode"].value,
        file_name=state["selected_file"],
        prompt_keys=state["prompt_keys"],
        conversation_id=state.get("conversation_id"),
        evaluation_count=state["evaluation_count"],
    )

    warnings, errors = validate_intent_params(
        intent_params,
        state["file_map"],
        list(PROMPT_REGISTRY().keys())
    )

    if errors:
        error_msg = "\n".join(errors)
        raise ValueError(f"参数验证失败:\n{error_msg}")

    if warnings:
        for warning in warnings:
            print(warning)

    return {"warnings": warnings, "validation_errors": errors}


def judge_loop_node(state: AgentState) -> AgentState:
    """Node: Execute judge loop."""
    from .config import init_workflow_directory, RULE_NAME_MAP

    file_path = state["file_map"][state["selected_file"]]
    test_result_text = Path(file_path).read_text(encoding="utf-8")
    cases = parse_conversation_blocks(test_result_text)
    case_map = build_case_map(cases)

    # Single conversation mode filter
    if state["evaluation_mode"] == EvaluationMode.SINGLE_CONVERSATION:
        conv_id = normalize_case_id(state["conversation_id"])
        if conv_id not in case_map:
            raise ValueError(f"Conversation 不存在: {state['conversation_id']}")

        target_case = case_map[conv_id]
        test_result_text = target_case["content"]
        cases = [target_case]
        case_map = {conv_id: target_case}

    # Initialize workflow directories - one for each rule
    prompt_keys = state["prompt_keys"]

    # Get file name (keep batch_ prefix to match report naming)
    file_name = state["selected_file"]
    clean_file_name = file_name.replace('.txt', '')

    # Create separate workflow directory for each rule
    workflow_dirs = {}
    for prompt_key in prompt_keys:
        prompt_text = PROMPT_REGISTRY().get(prompt_key, "")
        workflow_dir = init_workflow_directory(
            rule_name=prompt_key,  # Use individual rule name
            file_name=clean_file_name,
            evaluation_count=state["evaluation_count"],
            order_text=test_result_text,
            prompt_text=prompt_text,
            prompt_keys=[prompt_key],  # Single rule
        )
        workflow_dirs[prompt_key] = workflow_dir

    # Create models for each rule (per-rule config or default)
    cfg = get_config()
    default_model = get_judge_model()

    rule_models = {}
    for prompt_key in prompt_keys:
        rule_config = get_rule_model_config(prompt_key)

        if rule_config:
            # Rule has custom model/temperature settings
            model_name = rule_config.get("model", cfg.judge_model)
            temperature = rule_config.get("temperature", cfg.temperature)

            # Create a new model instance with custom settings
            rule_models[prompt_key] = ChatOpenAI(
                model=model_name,
                temperature=temperature,
                api_key=cfg.api_key,
                base_url=cfg.api_base,
            )
            logger.info(f"[Judge] Rule '{prompt_key}' using custom model: {model_name}, temperature: {temperature}")
        else:
            # Use default model
            rule_models[prompt_key] = default_model

    # Run judge loop
    all_judge_outputs = run_judge_loop(
        model=rule_models,  # Pass dict of models instead of single model
        prompt_keys=state["prompt_keys"],
        text=test_result_text,
        file_name=state["selected_file"],
        evaluation_count=state["evaluation_count"],
        concurrency_limit=_concurrency_limit,
        workflow_dirs=workflow_dirs,
    )

    return {
        "test_result_text": test_result_text,
        "cases": cases,
        "case_map": case_map,
        "all_judge_outputs": all_judge_outputs,
        "workflow_dirs": workflow_dirs,
    }


def review_node(state: AgentState) -> AgentState:
    """Node: Review judge outputs for quality assurance."""
    review_model = get_review_model()

    if review_model is None:
        print("⚠️ 未配置 review_model，跳过复核步骤")
        return {"reviewed_outputs": {}}

    # Run review on judge outputs - use parsed_judge_outputs if available
    reviewed_outputs = review_judge_outputs(
        model=review_model,
        all_judge_outputs=state["all_judge_outputs"],
        case_map=state["case_map"],
        prompt_keys=state["prompt_keys"],
        concurrency_limit=_concurrency_limit,
        workflow_dirs=state.get("workflow_dirs"),
        parsed_judge_outputs=state.get("parsed_judge_outputs"),
    )

    # Print review summary
    review_summary = format_review_summary(reviewed_outputs)
    if review_summary.strip():
        print("\n" + "=" * 60)
        print("📋 复核结果")
        print("=" * 60)
        print(review_summary)
        print("=" * 60 + "\n")

    return {"reviewed_outputs": reviewed_outputs}


def finalize_node(state: AgentState) -> AgentState:
    """Node: Generate final reports."""
    from .config import EVAL_RUNS_DIR

    finalize_result = simplify_finalize(
        state=state,
        output_dir=EVAL_RUNS_DIR,
    )

    print("=" * 60)
    print("评估报告已生成")
    print("=" * 60)
    print(f"JSON 报告: {finalize_result['final_report_json_path']}")
    print("=" * 60 + "\n")

    final_conclusion = {
        "status": "completed",
        "run_id": finalize_result["run_id"],
        "json_path": finalize_result["final_report_json_path"],
    }

    return {"final_conclusion": final_conclusion}


# ==================== Path Helpers ====================

def _list_test_result_files():
    """List test data files from data/ directory."""
    from .config import DATA_DIR
    if not DATA_DIR.exists():
        raise FileNotFoundError(f"Directory not found: {DATA_DIR}")
    return sorted(DATA_DIR.glob("*.txt"))


# ==================== Graph Builder ====================

def build_graph(
    judge_model: ChatOpenAI,
    review_model: ChatOpenAI | None = None,
    parse_model: ChatOpenAI | None = None,
    concurrency_limit: int = 5,
) -> Any:
    """
    Build the evaluation workflow graph.

    Args:
        judge_model: Model for judge evaluations
        review_model: Model for review/quality assurance (optional)
        parse_model: Model for parsing judge outputs (optional, uses regex fallback)
        concurrency_limit: Max concurrent workers

    Returns:
        Compiled LangGraph workflow
    """
    # Inject models into global state
    set_models(judge_model, review_model, parse_model, concurrency_limit)

    workflow = StateGraph(AgentState)

    # Add nodes
    workflow.add_node("detect_task_type", detect_task_type_node)
    workflow.add_node("resolve_intent", resolve_intent_node)
    workflow.add_node("validate_intent", validate_intent_node)
    workflow.add_node("judge_loop", judge_loop_node)
    workflow.add_node("parse_judges", parse_judge_outputs_node)  # 新增
    workflow.add_node("review", review_node)
    workflow.add_node("finalize", finalize_node)

    # Reliability evaluation nodes
    workflow.add_node("resolve_reliability_intent", resolve_reliability_intent_node)
    workflow.add_node("reliability_eval", reliability_eval_node)
    workflow.add_node("final_report", final_report_node)

    # Set entry point - start with task type detection
    workflow.set_entry_point("detect_task_type")

    # Route based on task type
    workflow.add_conditional_edges(
        "detect_task_type",
        route_by_task_type,
        {
            "resolve_intent": "resolve_intent",
            "resolve_reliability_intent": "resolve_reliability_intent"
        }
    )

    # Normal evaluation workflow
    workflow.add_edge("resolve_intent", "validate_intent")
    workflow.add_edge("validate_intent", "judge_loop")
    workflow.add_edge("judge_loop", "parse_judges")
    workflow.add_edge("parse_judges", "review")
    workflow.add_edge("review", "finalize")
    workflow.add_edge("finalize", "final_report")
    workflow.add_edge("final_report", END)

    # Reliability evaluation workflow
    workflow.add_edge("resolve_reliability_intent", "reliability_eval")
    workflow.add_edge("reliability_eval", END)

    # Compile workflow (without checkpointer for simpler deployment)
    return workflow.compile()
