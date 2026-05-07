"""Main entry point for LangGraph MVP - Psychic Advisor AI"""

import logging
import os
import sys
from pathlib import Path

from dotenv import load_dotenv

from graph import get_compiled_graph
from state import GraphState
from utils.logging_config import set_request_id


def load_env():
    """Load environment variables from .env file"""
    env_path = Path(__file__).parent / ".env"
    if env_path.exists():
        load_dotenv(env_path)
    else:
        # Try parent directory
        load_dotenv()


def create_initial_state(
    order_id: str = "",
    star_name: str = "Advisor",
    product: str = "genescope",
    order_duration_ts_ms: int = 0,
    last_rush_ts_ms: int = 0,
    summary: str = "",
    history: list[dict] | None = None,
) -> GraphState:
    """Create initial state for the graph"""
    return GraphState(
        order_id=order_id,
        star_name=star_name,
        product=product,
        order_duration_ts_ms=order_duration_ts_ms,
        last_rush_ts_ms=last_rush_ts_ms,
        summary=summary,
        history=history or [],
        messages=[],
    )


def validate_env():
    """Validate required environment variables"""
    if not os.getenv("API_KEY"):
        raise RuntimeError("API_KEY environment variable is required")
    if not os.getenv("API_BASE"):
        raise RuntimeError("API_BASE environment variable is required")


async def run_advisor(
    order_id: str = "",
    star_name: str = "Advisor",
    product: str = "genescope",
    order_duration_ts_ms: int = 0,
    last_rush_ts_ms: int = 0,
    summary: str = "",
    history: list[dict] | None = None,
    request_id: str = None,
) -> dict:
    """
    Run the psychic advisor workflow.

    Args:
        order_id: Order ID for state caching
        star_name: Name of the advisor
        product: Product type (genescope/healux/zendiac)
        order_duration_ts_ms: Order duration in milliseconds
        last_rush_ts_ms: Last rush time in milliseconds
        summary: Conversation summary
        history: List of message dicts with "from_user", "text", "is_easy"
        request_id: Optional request ID for tracking (auto-generated if None)

    Returns:
        dict with final_response and metadata
    """
    # 设置请求 ID (用于追踪整个请求的日志)
    req_id = set_request_id(request_id)

    logging.info("Advisor request started", extra={
        "request_id": req_id,
        "order_id": order_id,
        "star_name": star_name,
        "product": product,
        "history_length": len(history) if history else 0
    })

    # Create initial state
    initial_state = create_initial_state(
        order_id=order_id,
        star_name=star_name,
        product=product,
        order_duration_ts_ms=order_duration_ts_ms,
        last_rush_ts_ms=last_rush_ts_ms,
        summary=summary,
        history=history,
    )

    # Get compiled graph
    graph = get_compiled_graph()

    # Run the graph
    result = await graph.ainvoke(initial_state)

    logging.info("Advisor request completed", extra={
        "request_id": req_id,
        "selected_expert": result.get("selected_expert", ""),
        "check_passed": result.get("check_passed", True),
        "response_length": len(result.get("final_response", ""))
    })

    # Extract relevant outputs
    return {
        "final_response": result.get("final_response", ""),
        "draft_response": result.get("draft_response", ""),
        "selected_expert": result.get("selected_expert", ""),
        "selected_skills": result.get("selected_skills", []),
        "force_expert": result.get("force_expert", ""),
        "check_passed": result.get("check_passed", True),
        "check_errors": result.get("check_errors", []),
        "router_output": result.get("router_output"),
        "request_id": req_id,  # 返回 request_id
    }


async def main():
    """CLI entry point for testing"""
    load_env()
    validate_env()

    # Example conversation for testing
    test_conversation = [
        {"from_user": True, "text": "Hi, I need help with my relationship", "is_easy": False},
    ]

    print("=" * 60)
    print("LangGraph MVP - Psychic Advisor AI")
    print("=" * 60)

    try:
        result = await run_advisor(
            star_name="Luna",
            product="genescope",
            order_duration_ts_ms=160000,  # 2:40 (160 seconds)
            last_rush_ts_ms=0,  # No rush yet
            summary="",
            history=test_conversation,
        )

        print("\n--- Result ---")
        print(f"Expert: {result['selected_expert']}")
        print(f"Skills: {result['selected_skills']}")
        print(f"Force Expert: {result['force_expert']}")
        print(f"Check Passed: {result['check_passed']}")
        if result['check_errors']:
            print(f"Check Errors: {result['check_errors']}")
        print(f"\nResponse:\n{result['final_response']}")

    except Exception as e:
        print(f"Error: {e}")
        sys.exit(1)


if __name__ == "__main__":
    import asyncio
    import logging

    # 初始化 JSON 结构化日志系统
    from utils.logging_config import setup_json_logging
    setup_json_logging(level=logging.INFO)

    asyncio.run(main())
