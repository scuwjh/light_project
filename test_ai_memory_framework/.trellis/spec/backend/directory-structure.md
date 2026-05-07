# Directory Structure

> How backend code is organized in this project.

---

## Overview

This is a **Poetry-managed Python 3.12+ project** for multi-framework AI memory system benchmarking. The core library lives in `src/`, CLI entry points are `run_*.py` files in the root, and interactive visualizations are `streamlit_*.py` files. Each memory framework (Mem0, EverMemOS, MemU, MemOS, Zep) has its own adapter under `src/framework_adapters/`.

---

## Directory Layout

```
test_ai_memory_framework/
├── src/                              # Core library (Python package)
│   ├── experiment_protocol/          # Data models, ID generation, IO
│   │   ├── models.py                 # Pydantic models (TurnRecord, ConversationSplit, etc.)
│   │   ├── ids.py                    # Deterministic SHA1 ID generation
│   │   └── io.py                     # JSON read/write utilities
│   ├── data_prep/                    # Dataset preparation and splitting
│   │   ├── build_dataset.py          # Main pipeline: normalize → merge → split → sample
│   │   ├── turns.py                  # Message normalization and merging
│   │   ├── splitter.py               # Train/retrieval pool splitting logic
│   │   └── query_sampler.py          # Deterministic query turn sampling
│   ├── framework_adapters/           # Memory system adapters (adapter pattern)
│   │   ├── base.py                   # BaseBenchmarkAdapter (ABC)
│   │   ├── mem0_adapter.py           # Mem0 REST API adapter
│   │   ├── evermemos_adapter.py      # EverMemOS adapter
│   │   ├── memos_adapter.py          # MemOS adapter
│   │   ├── memu_adapter.py           # MemU adapter
│   │   └── zep_adapter.py            # Zep adapter
│   ├── retrieval_strategies/         # Query construction strategies
│   │   ├── base.py                   # BaseRetrievalStrategy (ABC)
│   │   ├── s1_raw_user_turn.py       # Raw user turn text
│   │   ├── s2_ctx_plus_query.py      # Context window + query
│   │   └── s3_assistant_turn_probe.py# Assistant turn probing
│   ├── runners/                      # Execution engines
│   │   ├── write_runner.py           # Concurrent write pass (ThreadPoolExecutor)
│   │   └── retrieval_runner.py       # Retrieval pass executor
│   ├── memory_simulator/             # Multi-turn memory formation simulation
│   │   ├── runner.py                 # Simulation orchestrator
│   │   └── schema.py                 # SimulationCase, SimulationRound models
│   ├── fact_prompt_lab/              # Fact extraction prompt experiments
│   │   ├── runner.py                 # Prompt comparison runner
│   │   ├── schema.py                 # FactCase, FactCaseResult models
│   │   └── renderer.py              # Conversation-to-model-input formatting
│   ├── embedding_bench/              # Embedding server benchmark tool
│   │   ├── schema.py                 # BenchConfig, GroupConfig, ConcurrencyResult, GroupResult
│   │   └── runner.py                 # asyncio+aiohttp benchmark core, vLLM process lifecycle
│   └── shared_env.py                 # .env loading and environment resolution
│
├── tests/                            # Test suite (mirrors src/ structure)
│   ├── conftest.py                   # Shared fixtures (DummyAdapter, FakeResponse, etc.)
│   ├── experiment_protocol/
│   ├── data_prep/
│   ├── framework_adapters/
│   ├── retrieval_strategies/
│   ├── runners/
│   ├── memory_simulator/
│   ├── fact_prompt_lab/
│   └── benchmark/                    # End-to-end CLI integration tests
│
├── run_*.py                          # CLI entry points (Click framework)
│   ├── run_chat_jsonl_benchmark.py   # Main benchmark pipeline
│   ├── run_fact_prompt_lab.py        # Fact extraction experiments
│   ├── run_memory_simulator.py       # Memory simulation
│   ├── run_memory_simulator_v2.py    # Simulator v2
│   ├── run_timeline_memory_simulator.py
│   ├── run_compare_memory_servers.py # Server comparison tool
│   └── ...                           # Other tool-specific scripts
│
├── streamlit_*.py                    # Streamlit interactive demos
│   ├── streamlit_all_pages.py        # Unified entry (auto-discovers all pages)
│   ├── streamlit_compare_memory_servers.py
│   ├── streamlit_memory_simulator.py
│   └── ...
│
├── scripts/                          # Infrastructure scripts
│   └── services/                     # Service startup scripts
│       ├── start_mem0_server.sh
│       ├── start_evermemos.sh
│       ├── start_memos_server.sh
│       ├── start_memu_server.sh
│       └── start_zep_ce.sh
│
├── prompts/                          # Prompt templates (versioned)
│   ├── fact_lab/                     # Fact extraction prompts (v2.2, v3.3, etc.)
│   ├── update_lab/                   # Memory update prompts
│   ├── timeline_prompt/              # Timeline-related prompts
│   └── anchor_summary/               # Anchor summary prompts
│
├── data/                             # Input datasets (JSONL format)
├── outputs/                          # Experiment results and reports
│   └── debug/                        # Debug artifacts (enforced location)
├── logs/                             # Service logs
│   └── services/
├── docs/                             # Documentation and reports
├── report/                           # Investigation reports
│
├── EverMemOS/                        # EverMemOS server (git subtree)
├── mem0_server/                      # Mem0 REST wrapper + Docker config
├── memU_server/                      # MemU server implementation
│
├── mock_full_chat/                   # Full-chain memory demo (FastAPI + vanilla JS SPA)
│   ├── server.py                     # FastAPI backend: retrieve, chat/fetch, raw-list endpoints
│   ├── static/index.html             # Single-file SPA frontend (no framework)
│   ├── config1.py                    # LLM config (model, api_base, api_key env name)
│   ├── prompt_config.json            # Per-user profile variables for prompt templates
│   ├── ingest.py                     # Data ingestion script (gitignored: ingest_state.json)
│   └── logs/                         # Runtime debug logs (gitignored)
│       └── llm_debug.jsonl           # LLM request/response log (format mirrors light_memory)
│
├── web/                              # React + Vite + TypeScript frontend
├── pytools/                          # Symlink → /data/shi/repos/pytools (shared utilities)
│
├── pyproject.toml                    # Poetry project config
├── poetry.lock                       # Dependency lockfile
├── HOW_TO_RUN.md                     # Detailed setup and run instructions
├── AGENTS.md                         # AI collaboration constraints
└── README.md                         # Project overview
```

---

## Debug Artifacts

All debug artifacts must follow these rules:

- **Do NOT** scatter debug outputs under `outputs/` with ad-hoc names like `debug_*` or `*_debug` subdirectories.
- All debug artifacts go into **`outputs/debug/`**, using filenames to distinguish frameworks, rounds, and stages (e.g., `outputs/debug/mem0_write_xxx.json`).
- Clean up old debug directories and files generated during the current session before finishing the task — keep `outputs/` from becoming a graveyard of historical debug artifacts.

---

## Module Organization

### Core Package (`src/`)

Each sub-module follows a consistent pattern:

1. **`schema.py` or `models.py`** — Pydantic data models (always `extra="forbid"`)
2. **`runner.py` or main module** — Business logic / orchestration
3. **Helper modules** — Specific utilities (turns, splitter, sampler, etc.)

### Entry Points (`run_*.py`)

- Use **Click** CLI framework with `@click.command()` or `@click.group()`
- Follow the naming pattern: `run_<feature>.py`
- Responsibilities: parse CLI args → resolve env vars → call `src/` functions
- **No business logic** in entry points — delegate to `src/`

Real example from `run_llm_log_replay_compare.py:319-344`:
```python
@click.group()
def cli() -> None:
    return None

@cli.command("run")
@click.option("--llm-log-file", default=DEFAULT_LLM_LOG_FILE, show_default=True,
               type=click.Path(exists=True, dir_okay=False, path_type=Path))
@click.option("--tail-size", type=int, required=True)
@click.option("--sample-size", type=int, required=True)
@click.option("--max-workers", default=16, show_default=True, type=int)
def run(llm_log_file: Path, tail_size: int, sample_size: int, max_workers: int) -> None:
    ...
```

### Streamlit Demos (`streamlit_*.py`)

- Each file is a standalone Streamlit page
- `streamlit_all_pages.py` auto-discovers all pages and renders sidebar navigation
- Use `@st.cache_data()` with snapshot version for data loading
- Use `streamlit-local-storage` for UI state persistence

Real example from `streamlit_fact_prompt_lab.py:24-27`:
```python
@st.cache_data(show_spinner=False)
def cached_discover_fact_run_summaries(summary_dir: str, snapshot: str) -> list:
    del snapshot
    return discover_fact_run_summaries(Path(summary_dir))
```

### Service Scripts (`scripts/services/`)

- Each service has a `start_<service>.sh` script
- Common flags: `--daemon`, `--foreground`, `--log-file`, `--pid-file`
- Scripts do **not** manage service dependencies or kill processes
- Environment loaded from root `.env` file

---

## Naming Conventions

| Category | Convention | Example |
|----------|-----------|---------|
| Python files | `snake_case.py` | `mem0_adapter.py`, `build_dataset.py` |
| Classes | `PascalCase` | `Mem0Adapter`, `ConversationSplit`, `BenchmarkModel` |
| Functions | `snake_case` | `build_dataset_bundle()`, `normalize_message()` |
| Constants | `UPPER_SNAKE_CASE` | `DEFAULT_MODELS`, `MEM0_MAIN_LLM_CONFIG` |
| Private methods | `_leading_underscore` | `_ensure_configured()`, `_short_sha1()` |
| CLI entry points | `run_<feature>.py` | `run_chat_jsonl_benchmark.py` |
| Streamlit pages | `streamlit_<feature>.py` | `streamlit_memory_simulator.py` |
| Test files | `test_<module>.py` | `test_mem0_adapter.py` |
| Prompt files | `<name>_v<version>.txt` | `v2.2.txt`, `v3.3.2.txt` |
| Output directories | `outputs/<experiment>/` | `outputs/benchmark/`, `outputs/prompt_lab/` |
| Experiment units | `{framework}__{model}__{ingest_mode}` | `mem0__gpt-4o-mini__user_only` |

Real experiment unit builder from `src/experiment_protocol/ids.py:22-23`:
```python
def build_experiment_unit(framework: str, model_name: str, ingest_mode: str) -> str:
    return f"{framework}__{model_name}__{ingest_mode}"
```

---

## Examples

### Adding a new framework adapter

Follow the pattern from `src/framework_adapters/mem0_adapter.py:35-50`:

```python
# src/framework_adapters/my_adapter.py
from src.framework_adapters.base import BaseBenchmarkAdapter

class MyAdapter(BaseBenchmarkAdapter):
    def __init__(
        self,
        args: Any,
        env_map: dict[str, str],
        model_name: str,
        ingest_mode: str,
        source_file: str | None = None,
        requests_module: Any = requests,
    ) -> None:
        super().__init__(framework="my_framework", model_name=model_name, ingest_mode=ingest_mode)
        self.requests = requests_module  # Injectable for testing
```

The base class (from `src/framework_adapters/base.py:10-37`):

```python
class BaseBenchmarkAdapter(ABC):
    @property
    def experiment_unit(self) -> str:
        return build_experiment_unit(self.framework, self.model_name, self.ingest_mode)

    @abstractmethod
    def check_ready(self) -> None: ...

    def prepare_write(self) -> None: return None

    @abstractmethod
    def write_conversation(self, conversation: dict[str, Any]) -> dict[str, Any]: ...

    @abstractmethod
    def retrieve(self, runtime_record: dict[str, Any], request_payload: dict[str, Any]) -> dict[str, Any]: ...

    @abstractmethod
    def export_raw_storage(self, runtime_records: list[dict[str, Any]], output_dir: Path) -> Path: ...
```

### Adding a new CLI entry point

```python
# run_my_tool.py
import click

@click.command()
@click.argument("input_file", type=click.Path(exists=True))
@click.option("--output", "-o", type=click.Path(), default="output")
def main(input_file, output):
    # Delegate to src/ functions
    pass

if __name__ == "__main__":
    main()
```

---

## Related External Projects

These projects are not in this repo but are frequently used alongside it:

| Project | Path | Purpose |
|---------|------|---------|
| `light_memory` | `/data/shi/online/release/light_memory/` | Memory API server (provides `/memory/retrieve`, `/memory/write` endpoints) |
| `light-mem0` submodule | `light_memory/services/light-mem0/` | Customized mem0 framework; contains `AsyncJsonlLogger` at `mem0/llms/logging.py` |

`mock_full_chat/server.py` calls `light_memory` APIs at the `memory_api_base` URL stored in `ingest_state.json` per session.
