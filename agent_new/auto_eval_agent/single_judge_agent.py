"""
Main CLI entry point for the evaluation agent.

This file has been refactored to be a thin wrapper around the modular agent.
All core logic has been moved to src/agent/.
"""

from __future__ import annotations

import sys
from pathlib import Path

# Ensure project root is in path
PROJECT_ROOT = Path(__file__).resolve().parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from dotenv import load_dotenv

from src.agent.config import get_config
from src.agent.logging_utils import setup_logging, configure_stdio
from src.agent.graph import build_graph


def parse_cli_args(argv: list[str]) -> tuple[str, list[str]]:
    """Parse command line arguments."""
    compare_targets = []
    query_parts = []
    i = 0
    while i < len(argv):
        token = argv[i]
        if token == "--compare":
            if i + 1 < len(argv):
                compare_targets = [v for v in argv[i + 1].split(",") if v]
                i += 2
                continue
            i += 1
            continue
        query_parts.append(token)
        i += 1
    return " ".join(query_parts).strip(), compare_targets


def safe_input(prompt: str) -> str:
    """Safe input with UTF-8 encoding."""
    try:
        return input(prompt)
    except UnicodeDecodeError:
        data = sys.stdin.buffer.readline()
        return data.decode("utf-8", errors="ignore").strip()


def main() -> None:
    """Main entry point."""
    # Configure encoding
    configure_stdio()

    # Load environment
    load_dotenv(dotenv_path=Path(__file__).resolve().parent / ".env")

    # Setup logging
    logger = setup_logging()

    # Parse arguments
    query, compare_targets = parse_cli_args(sys.argv[1:])
    if not query:
        query = safe_input("请输入你的评估需求: ").strip()
    if not query:
        raise ValueError("评估需求不能为空")

    # Get configuration
    config = get_config()
    config.validate()

    # Create LLM clients
    from langchain_openai import ChatOpenAI
    from pydantic import SecretStr

    judge_model = ChatOpenAI(
        model=config.judge_model,
        api_key=SecretStr(config.api_key),
        base_url=config.api_base,
        temperature=config.temperature,
    )
    review_model = ChatOpenAI(
        model=config.review_model,
        api_key=SecretStr(config.api_key),
        base_url=config.api_base,
        temperature=config.temperature,
    )

    # Build and run graph
    app = build_graph(
        judge_model=judge_model,
        review_model=review_model,
        concurrency_limit=config.concurrency_limit,
    )

    result = app.invoke({"query": query})

    # Output result info
    print("\n" + "=" * 60)
    print("📄 评估完成")
    print("=" * 60)

    final_conclusion = result.get("final_conclusion", {})
    selected_file = result.get("selected_file", "unknown")

    print(f"评估文件: {selected_file}")
    print(f"评估模式: {final_conclusion.get('evaluation_mode', 'unknown')}")
    print("=" * 60 + "\n")


if __name__ == "__main__":
    main()
