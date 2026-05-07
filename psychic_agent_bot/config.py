"""Configuration constants for LangGraph MVP"""

from typing import Literal

# Expert types
ExpertType = Literal["process", "interpret", "payment", "exploratory"]

# Skill categories
TRANSITION_SKILLS = [
    "empathy",
    "somatic_bridge",
    "validation_bond",
    "diagnostic_bridge",
    "cold_read",
    "methodology_bridge",
    "energetic_handshake",
    "yes_before_how",
    "tease_interference",
    "scope_setting",
]

ADVICE_SKILLS = [
    "strategic_inhibition",
    "tactical_execution",
    "boundaries_empowerment",
    "internal_redirection",
]

ALL_SKILLS = TRANSITION_SKILLS + ADVICE_SKILLS

# Expert to skill mapping
EXPERT_SKILL_MAP = {
    "process": [
        "empathy",
        "somatic_bridge",
        "validation_bond",
        "diagnostic_bridge",
        "cold_read",
        "methodology_bridge",
        "energetic_handshake",
        "scope_setting",
    ],
    "interpret": [
        "yes_before_how",
        "tease_interference",
        "strategic_inhibition",
        "tactical_execution",
        "boundaries_empowerment",
        "internal_redirection",
    ],
    "payment": [
        "yes_before_how",
        "tease_interference",
    ],
    "exploratory": [
        "diagnostic_bridge",
        "validation_bond",
    ],
}

# Output constraints
MAX_OUTPUT_WORDS = 40
MAX_SKILLS_PER_RESPONSE = 2
MAX_SKILL_TOKENS = 220

# Default model settings
DEFAULT_ROUTER_MODEL = "gpt-4o-mini"
DEFAULT_GENERATOR_MODEL = "gpt-4o"
DEFAULT_ROUTER_TEMPERATURE = 0.0
DEFAULT_GENERATOR_TEMPERATURE = 0.7

# API timeout (seconds)
# Note: For local LLM deployments, use longer timeout (30-60s)
# For cloud APIs like OpenAI, 10s is usually sufficient
DEFAULT_API_TIMEOUT = 60.0
