# Refactoring Notes

This document describes the refactored architecture of the evaluation agent system.

## New Module Structure

```
src/agent/
├── __init__.py          # Module exports
├── config.py            # Configuration and constants
├── logging_utils.py     # Logging setup
├── io_utils.py          # File I/O utilities
├── parsing.py           # Text parsing utilities
├── intent.py            # Intent resolution
├── judge.py             # LLM evaluation runner
├── aggregate.py         # Voting/anchor aggregation
├── enhanced_review.py   # Enhanced review logic
├── finalize.py          # Report generation
├── legacy.py            # Legacy compatibility code
├── graph.py             # Workflow graph builder
└── interfaces.py        # Abstract interfaces for testing
```

## Key Changes

### 1. Single File → Modular Architecture

**Before:** `single_judge_agent.py` (1919 lines, monolithic)
**After:** Thin CLI wrapper + `src/agent/` modules

### 2. Configuration Centralization

All constants and configuration are now in `config.py`:

```python
from src.agent.config import get_config, PROMPT_REGISTRY, EvaluationType

config = get_config()
config.validate()
```

Environment variable support:
- `API_BASE`, `API_KEY` - LLM credentials
- `JUDGE_MODEL`, `REVIEW_MODEL` - Model names
- `TEMPERATURE` - LLM temperature
- `CONCURRENCY_LIMIT` - Max concurrent workers
- `LOG_LEVEL` - Logging level

### 3. Unified Judge Output

All judge calls now return `JudgeOutput`:

```python
from src.agent.interfaces import JudgeOutput

output: JudgeOutput = runner.run_single(prompt_key, text, file_name)
# output.prompt_key
# output.content_type ("json" | "text")
# output.content (str | dict)
```

### 4. Improved Concurrency

Thread pool with configurable limits:

```python
max_workers = min(evaluation_count, concurrency_limit)
with ThreadPoolExecutor(max_workers=max_workers) as executor:
    ...
```

### 5. Logging

Centralized logging setup:

```python
from src.agent.logging_utils import setup_logging

logger = setup_logging(log_level="DEBUG")
```

### 6. Legacy Compatibility

Legacy code is isolated in `legacy.py` and only used for fallback:

```python
from src.agent.legacy import generate_legacy_conclusion
```

## Adding a New Rule

1. **Add to Prompt Registry** (in `config.py`):
   Import the new prompt module and add to `PROMPT_REGISTRY()`

2. **Add Evaluation Type** (in `config.py`):
   Add to `EVALUATION_TYPE_MAP()`

3. **Test**:
   Run the smoke tests to verify integration.

## Running Tests

```bash
# Run all tests
pytest tests/ -v

# Run smoke tests only
pytest tests/unit/test_smoke.py -v

# Run with coverage
pytest tests/ --cov=src/agent
```

## Mocking LLM for Tests

Use the `LLMClient` interface for testing:

```python
from src.agent.interfaces import LLMClient

class MockLLMClient(LLMClient):
    def invoke(self, messages):
        return MagicMock(content="mock response")

    def with_structured_output(self, schema, method):
        return MagicMock()
```

## Migration Checklist

When migrating code from the old `single_judge_agent.py`:

1. Move helper functions to appropriate modules
2. Update imports to use `src.agent.*`
3. Update type hints to use new TypedDict definitions
4. Add tests for migrated functions
5. Run smoke tests to verify functionality
