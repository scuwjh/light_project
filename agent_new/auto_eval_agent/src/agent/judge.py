"""
Judge evaluation runner with unified output format.

Provides JudgeRunner class for consistent judge execution.
"""

from __future__ import annotations

import json
import logging
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import Any

from langchain_openai import ChatOpenAI
from pydantic import BaseModel

from .config import (
    PROMPT_REGISTRY,
    get_config,
    RAW_JUDGE_RESPONSE_DIR,
)
from .interfaces import JudgeOutput
from .parsing import stringify_output


def _save_raw_judge_response(
    run_idx: int,
    file_name: str,
    prompt_key: str,
    messages: list[tuple[str, str]],
    content: str,
    workflow_dir: Path | None = None,
    model_name: str | None = None,
    temperature: float | None = None,
) -> None:
    """
    Save raw judge response to file immediately after API call.

    For multi-rule scenarios, each rule gets its own file.
    For single-rule scenarios, maintains backward compatibility.

    Args:
        run_idx: Evaluation run index
        file_name: Name of the file being evaluated
        prompt_key: The prompt key being used
        messages: Input messages sent to the model
        content: Raw content from the judge output
        workflow_dir: Optional workflow directory (new structure)
        model_name: Model name used for this evaluation
        temperature: Temperature parameter used
    """
    from pathlib import Path

    # Save only the model's output (content) to .md file
    if workflow_dir:
        # Always use simple naming without rule suffix
        output_path = workflow_dir / "judge" / f"{run_idx}.md"
        output_path.write_text(content, encoding="utf-8")

        # Log with model info
        model_info = ""
        if model_name:
            model_info += f" model={model_name}"
        if temperature is not None:
            model_info += f" temperature={temperature}"

        logger.info(f"[Judge] Raw output saved:{model_info} {output_path}")
    else:
        # Legacy: Save to flat structure
        from .config import RULE_NAME_MAP, RAW_JUDGE_RESPONSE_DIR
        rule_name_cn = RULE_NAME_MAP.get(prompt_key, prompt_key)
        clean_file_name = file_name.replace('.txt', '').replace('batch_', '').replace('1.6.9B_', '')
        run_id = f"{rule_name_cn}+{clean_file_name}+{run_idx}"
        output_path = RAW_JUDGE_RESPONSE_DIR / f"{run_id}.md"
        output_path.write_text(content, encoding="utf-8")

        # Log with model info
        model_info = ""
        if model_name:
            model_info += f" model={model_name}"
        if temperature is not None:
            model_info += f" temperature={temperature}"

        logger.info(f"[Judge] Raw output saved (legacy):{model_info} {output_path}")


logger = logging.getLogger(__name__)


class JudgeRunner:
    """
    Unified judge evaluation runner.

    Handles single and batch judge executions with consistent output format.
    Supports per-rule model configuration.
    """

    def __init__(
        self,
        model: ChatOpenAI | dict[str, ChatOpenAI],
        prompt_keys: list[str],
        config: dict[str, Any] | None = None,
        workflow_dirs: dict[str, Path] | None = None,
    ):
        """
        Initialize judge runner.

        Args:
            model: LLM model for judge (single model or dict mapping prompt_key -> model)
            prompt_keys: List of prompt keys to evaluate
            config: Optional configuration overrides
            workflow_dirs: Optional dict mapping prompt_key -> workflow directory
        """
        # Support both single model and per-rule models
        if isinstance(model, dict):
            self._models = model
            self._single_model = None
        else:
            self._models = {}
            self._single_model = model

        self._prompt_keys = prompt_keys
        self._config = config or {}
        self._registry = PROMPT_REGISTRY()
        self._workflow_dirs = workflow_dirs or {}

    def _get_model_for_rule(self, prompt_key: str) -> ChatOpenAI:
        """Get the appropriate model for a specific rule."""
        if self._single_model:
            return self._single_model
        return self._models.get(prompt_key, self._single_model)

    def run_single(
        self,
        prompt_key: str,
        text: str,
        file_name: str,
        run_idx: int = 0,
        save_raw: bool = True,
    ) -> JudgeOutput:
        """
        Run judge for a single prompt key.

        Args:
            prompt_key: Prompt key to use
            text: Text to evaluate
            file_name: Name of the file being evaluated
            run_idx: Index of this evaluation run (for raw output naming)
            save_raw: Whether to save raw judge output to file

        Returns:
            JudgeOutput with unified format
        """
        prompt_template = self._registry[prompt_key]

        messages = [
            ("system", prompt_template),
            ("user", f"{file_name}\n\n{text}")
        ]

        # Get the appropriate model for this rule
        model = self._get_model_for_rule(prompt_key)

        # Extract model info for logging
        model_name = getattr(model, 'model_name', None)
        temperature = getattr(model, 'temperature', None)

        # Standard text output for all prompts
        response = model.invoke(messages)
        if hasattr(response, "content"):
            content = response.content
            if not isinstance(content, str):
                content = json.dumps(content, ensure_ascii=False)
        else:
            content = str(response)

        # Save raw output with model info
        if save_raw:
            workflow_dir = self._workflow_dirs.get(prompt_key)
            _save_raw_judge_response(
                run_idx,
                file_name,
                prompt_key,
                messages,
                content,
                workflow_dir,
                model_name=model_name,
                temperature=temperature
            )

        logger.info(f"[Judge] {prompt_key} output length: {len(content)} chars")

        return JudgeOutput(
            prompt_key=prompt_key,
            content_type="text",
            content=content,
        )

    def run_batch(
        self,
        text: str,
        file_name: str,
        run_idx: int,
        concurrency_limit: int | None = None,
    ) -> tuple[int, dict[str, JudgeOutput]]:
        """
        Run judge for all prompt keys (single evaluation pass).

        Args:
            text: Text to evaluate
            file_name: Name of the file
            run_idx: Index of this evaluation run
            concurrency_limit: Max concurrent workers (default from config)

        Returns:
            Tuple of (run_idx, dict of prompt_key -> JudgeOutput)
        """
        cfg = get_config()
        max_workers = concurrency_limit or cfg.concurrency_limit

        outputs: dict[str, JudgeOutput] = {}

        with ThreadPoolExecutor(max_workers=max_workers) as executor:
            futures = {
                executor.submit(self.run_single, pk, text, file_name, run_idx): pk
                for pk in self._prompt_keys
            }

            for future in as_completed(futures):
                prompt_key = futures[future]
                try:
                    result = future.result()
                    outputs[prompt_key] = result
                except Exception as e:
                    logger.error(f"Judge failed for {prompt_key}: {e}")
                    # Record failure as empty output
                    outputs[prompt_key] = JudgeOutput(
                        prompt_key=prompt_key,
                        content_type="text",
                        content=f"ERROR: {str(e)}",
                    )

        return run_idx, outputs


def run_judge_loop(
    model: ChatOpenAI | dict[str, ChatOpenAI],
    prompt_keys: list[str],
    text: str,
    file_name: str,
    evaluation_count: int,
    concurrency_limit: int | None = None,
    workflow_dirs: dict[str, Path] | None = None,
) -> list[dict[str, JudgeOutput]]:
    """
    Run the complete judge loop with multiple evaluations.

    Args:
        model: LLM model (single model or dict mapping prompt_key -> model)
        prompt_keys: List of prompt keys
        text: Text to evaluate
        file_name: File name
        evaluation_count: Number of evaluation runs
        concurrency_limit: Max concurrent workers
        workflow_dirs: Optional dict mapping prompt_key -> workflow directory

    Returns:
        List of run outputs (one per evaluation)
    """
    cfg = get_config()
    max_workers = min(evaluation_count, concurrency_limit or cfg.concurrency_limit)

    runner = JudgeRunner(model, prompt_keys, workflow_dirs=workflow_dirs)
    all_outputs: list[dict[str, JudgeOutput]] = []

    print(f"开始执行 {evaluation_count} 次评估（并发，max_workers={max_workers}）...")

    with ThreadPoolExecutor(max_workers=max_workers) as executor:
        futures = {
            executor.submit(runner.run_batch, text, file_name, idx, max_workers): idx
            for idx in range(evaluation_count)
        }

        results_dict: dict[int, dict[str, JudgeOutput]] = {}

        for future in as_completed(futures):
            run_idx = futures[future]
            try:
                idx, outputs = future.result()
                results_dict[run_idx] = outputs
                completed = len(results_dict)
                print(f"  评估 {completed}/{evaluation_count} 完成")
            except Exception as e:
                logger.error(f"评估 {run_idx} 失败: {e}")
                results_dict[run_idx] = {}

    # Return in order
    return [results_dict[i] for i in range(evaluation_count)]
