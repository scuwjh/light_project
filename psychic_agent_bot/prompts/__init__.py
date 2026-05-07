"""Prompt templates for LangGraph MVP"""

from .core_shell import CORE_SHELL_PROMPT
from .router_prompt import ROUTER_SYSTEM_PROMPT
from .router_prompt_zh import ROUTER_SYSTEM_PROMPT_ZH

__all__ = ["ROUTER_SYSTEM_PROMPT", "CORE_SHELL_PROMPT", "ROUTER_SYSTEM_PROMPT_ZH"]
