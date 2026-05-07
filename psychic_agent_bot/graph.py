"""LangGraph workflow definition for Psychic Advisor AI"""

from typing import Literal

from langgraph.graph import END, StateGraph

from nodes import (
    checker_node,
    generator_node,
    program_guard_node,
    router_node,
    user_intent_clf_node,
    zodiac_checker_node,
)
from state import GraphState


def should_route_to_expert(state: GraphState) -> Literal["router", "payment_direct"]:
    """
    Conditional edge after Program Guard.
    If payment is forced, we still go through router (which will handle it).
    """
    # Always go to router - it handles forced decisions internally
    return "router"


def should_regenerate(state: GraphState) -> Literal["regenerate", "end"]:
    """
    Conditional edge after Checker.
    If check failed with critical errors, could regenerate.
    For MVP, we just proceed to end.
    """
    # For MVP, always proceed to end
    # In production, could implement regeneration logic
    return "end"


def should_classify_intent(state: GraphState) -> Literal["user_intent_clf", "generator"]:
    """
    Conditional edge after Router.
    If expert is 'process', classify user intent first.
    Otherwise, go directly to generator.
    """
    if state.get("selected_expert") == "process":
        return "user_intent_clf"
    return "generator"


def build_graph() -> StateGraph:
    """
    Build the LangGraph workflow.

    Flow:
    START -> Program Guard -> Router -> [Conditional] -> User Intent Clf (if process) -> Generator
                                                      -> Generator (otherwise)
    Generator -> Zodiac Checker -> Checker -> END

    """
    # Create the graph
    workflow = StateGraph(GraphState)

    # Add nodes
    workflow.add_node("program_guard", program_guard_node)
    workflow.add_node("router", router_node)
    workflow.add_node("user_intent_clf", user_intent_clf_node)
    # workflow.add_node("skill_loader", skill_loader_node)
    workflow.add_node("generator", generator_node)
    workflow.add_node("zodiac_checker", zodiac_checker_node)
    workflow.add_node("checker", checker_node)

    # Set entry point
    workflow.set_entry_point("program_guard")

    # Add edges
    workflow.add_edge("program_guard", "router")

    # Conditional edge: router -> user_intent_clf (if process) or generator (otherwise)
    workflow.add_conditional_edges(
        "router",
        should_classify_intent,
        {
            "user_intent_clf": "user_intent_clf",
            "generator": "generator",
        },
    )

    workflow.add_edge("user_intent_clf", "generator")
    # workflow.add_edge("skill_loader", "generator")
    workflow.add_edge("generator", "zodiac_checker")
    workflow.add_edge("zodiac_checker", "checker")
    workflow.add_edge("checker", END)

    return workflow


def compile_graph():
    """Compile the graph for execution"""
    workflow = build_graph()
    return workflow.compile()


# Pre-compiled graph instance
_compiled_graph = None


def get_compiled_graph():
    """Get or create the compiled graph (singleton pattern)"""
    global _compiled_graph
    if _compiled_graph is None:
        _compiled_graph = compile_graph()
    return _compiled_graph
