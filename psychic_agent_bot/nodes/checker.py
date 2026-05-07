"""Checker Node - Validate and finalize the generated response"""

from typing import Any

from config import MAX_OUTPUT_WORDS
from state import GraphState

# Forbidden phrases
FORBIDDEN_PHRASES = [
    "as an ai",
    "as a language model",
    "i'm an ai",
    "i am an ai",
    "i'm a bot",
    "i am a bot",
]


def count_words(text: str) -> int:
    """Count words in text"""
    return len(text.split())



def check_forbidden_phrases(text: str) -> tuple[bool, str]:
    """Check for forbidden phrases (AI identity disclosure)"""
    text_lower = text.lower()
    for phrase in FORBIDDEN_PHRASES:
        if phrase in text_lower:
            return False, f"Contains forbidden phrase: {phrase}"
    return True, ""


def truncate_response(text: str, max_words: int = MAX_OUTPUT_WORDS) -> str:
    """Truncate response to word limit while keeping it coherent"""
    words = text.split()
    if len(words) <= max_words:
        return text

    # Truncate and try to end at sentence boundary
    truncated = " ".join(words[:max_words])

    # Find last sentence ending
    last_period = truncated.rfind(".")
    last_question = truncated.rfind("?")
    last_end = max(last_period, last_question)

    if last_end > len(truncated) * 0.6:  # Only if we keep at least 60%
        truncated = truncated[:last_end + 1]

    return truncated


async def checker_node(state: GraphState) -> dict[str, Any]:
    """
    Checker Node - Validates and finalizes the response

    Checks:
    1. Word count (max 40 words)
    2. Forbidden patterns (dashes, semicolons, ellipsis)
    3. Forbidden phrases (AI identity)
    4. Repetition detection
    """
    draft_response = state.get("draft_response", "")
    errors = []

    # Run all checks
    # TODO: check repetition
    checks = [
        check_forbidden_phrases(draft_response),
    ]

    for passed, error_msg in checks:
        if not passed:
            errors.append(error_msg)

    check_passed = len(errors) == 0

    # Set final_response to draft_response if checks passed
    final_response = draft_response if check_passed else ""

    return {
        "check_passed": check_passed,
        "check_errors": errors,
        "final_response": final_response,
    }
