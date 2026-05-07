"""Agent evaluation system - modularized architecture.

Modules:
- config: Configuration and constants
- logging_utils: Logging setup
- io_utils: File I/O utilities
- parsing: Text parsing utilities
- intent: Intent resolution
- judge: LLM evaluation runner
- finalize: Report generation
- legacy: Legacy compatibility code
- graph: Workflow graph builder
"""

from .config import (
    get_config,
    Config,
    EvaluationType,
    EvaluationMode,
    PROMPT_REGISTRY,
    EVALUATION_TYPE_MAP,
)

from .interfaces import LLMClient, JudgeOutput

__version__ = "2.0.0"
__all__ = [
    "get_config",
    "Config",
    "EvaluationType",
    "EvaluationMode",
    "PROMPT_REGISTRY",
    "EVALUATION_TYPE_MAP",
    "LLMClient",
    "JudgeOutput",
]
