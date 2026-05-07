# Memory Eval Platform Implementation Plan

> **For agentic workers:** REQUIRED: Use superpowers:subagent-driven-development (if subagents available) or superpowers:executing-plans to implement this plan. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 构建一套统一的记忆系统实验平台，支持 turn 切分、8 个实验单元、3 个 retrieval strategy、标准化结果导出，以及前端对照页。

**Architecture:** 以共享协议为中心，拆成三条实现线：数据切分与实验清单、写入与检索执行器、前端对照页。保留现有已验证的框架调用逻辑，但抽离切分、strategy、adapter 和 view model 生成边界，避免继续把实验语义堆进单个脚本。

**Tech Stack:** Python 3.12、JSON/JSONL、requests、mem0、EverMemOS、本地文件协议、前端单页应用（待实现时选定具体框架）。

---

## File Structure

### Existing files to reuse or refactor
- Modify: `run_chat_jsonl_framework_tests.py`
- Modify: `run_chat_jsonl_parallel_matrix.py`
- Reference: `test_mem0_retrieval.py`
- Reference: `outputs/`
- Reference: `chat_len_gt_1000_10_users.jsonl`

### New protocol and runner files
- Create: `docs/superpowers/specs/2026-03-10-memory-eval-platform-design.md`
- Create: `docs/superpowers/plans/2026-03-10-memory-eval-platform.md`
- Create: `schemas/dataset_manifest.schema.json`
- Create: `schemas/conversation_splits.schema.json`
- Create: `schemas/write_run.schema.json`
- Create: `schemas/retrieval_run.schema.json`
- Create: `schemas/ui_view_model.schema.json`
- Create: `src/experiment_protocol/__init__.py`
- Create: `src/experiment_protocol/ids.py`
- Create: `src/experiment_protocol/io.py`
- Create: `src/experiment_protocol/models.py`
- Create: `src/data_prep/__init__.py`
- Create: `src/data_prep/turns.py`
- Create: `src/data_prep/splitter.py`
- Create: `src/data_prep/query_sampler.py`
- Create: `src/data_prep/build_dataset.py`
- Create: `src/framework_adapters/__init__.py`
- Create: `src/framework_adapters/base.py`
- Create: `src/framework_adapters/mem0_adapter.py`
- Create: `src/framework_adapters/evermemos_adapter.py`
- Create: `src/retrieval_strategies/__init__.py`
- Create: `src/retrieval_strategies/base.py`
- Create: `src/retrieval_strategies/s1_raw_user_turn.py`
- Create: `src/retrieval_strategies/s2_ctx_plus_query.py`
- Create: `src/retrieval_strategies/s3_assistant_turn_probe.py`
- Create: `src/runners/__init__.py`
- Create: `src/runners/write_runner.py`
- Create: `src/runners/retrieval_runner.py`
- Create: `src/runners/view_model_builder.py`
- Create: `scripts/build_conversation_splits.py`
- Create: `scripts/run_write_matrix.py`
- Create: `scripts/run_retrieval_matrix.py`
- Create: `scripts/build_ui_view_model.py`
- Create: `web/package.json`
- Create: `web/src/main.(ts|tsx)`
- Create: `web/src/App.(ts|tsx)`
- Create: `web/src/components/ControlBar.(ts|tsx)`
- Create: `web/src/components/ContextPanel.(ts|tsx)`
- Create: `web/src/components/ResultGrid.(ts|tsx)`
- Create: `web/src/components/ExperimentCard.(ts|tsx)`
- Create: `web/src/components/DebugDrawer.(ts|tsx)`
- Create: `web/src/types/ui-view-model.(ts|tsx)`
- Create: `web/src/data/loadViewModel.(ts|tsx)`

### Tests
- Create: `tests/experiment_protocol/test_ids.py`
- Create: `tests/experiment_protocol/test_models.py`
- Create: `tests/data_prep/test_turns.py`
- Create: `tests/data_prep/test_splitter.py`
- Create: `tests/data_prep/test_query_sampler.py`
- Create: `tests/framework_adapters/test_mem0_adapter.py`
- Create: `tests/framework_adapters/test_evermemos_adapter.py`
- Create: `tests/retrieval_strategies/test_s1_raw_user_turn.py`
- Create: `tests/retrieval_strategies/test_s2_ctx_plus_query.py`
- Create: `tests/retrieval_strategies/test_s3_assistant_turn_probe.py`
- Create: `tests/runners/test_write_runner.py`
- Create: `tests/runners/test_retrieval_runner.py`
- Create: `tests/runners/test_view_model_builder.py`

---

## Chunk 1: Protocol and Dataset Preparation

### Task 1: Add protocol schema fixtures

**Files:**
- Create: `schemas/dataset_manifest.schema.json`
- Create: `schemas/conversation_splits.schema.json`
- Create: `schemas/write_run.schema.json`
- Create: `schemas/retrieval_run.schema.json`
- Create: `schemas/ui_view_model.schema.json`
- Test: `tests/experiment_protocol/test_models.py`

- [ ] **Step 1: Write the failing schema presence test**

```python
from pathlib import Path


def test_protocol_schema_files_exist():
    names = [
        "dataset_manifest.schema.json",
        "conversation_splits.schema.json",
        "write_run.schema.json",
        "retrieval_run.schema.json",
        "ui_view_model.schema.json",
    ]
    for name in names:
        assert (Path("schemas") / name).exists()
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/experiment_protocol/test_models.py::test_protocol_schema_files_exist -v`
Expected: FAIL because `schemas/` files do not exist.

- [ ] **Step 3: Write minimal schema files**

Each schema file should contain at least:

```json
{
  "$schema": "https://json-schema.org/draft/2020-12/schema",
  "title": "DatasetManifest",
  "type": "object"
}
```

Use the correct `title` for each schema and add top-level `required` keys later in Task 2.

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest tests/experiment_protocol/test_models.py::test_protocol_schema_files_exist -v`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add schemas tests/experiment_protocol/test_models.py
git commit -m "docs: add protocol schema placeholders"
```

### Task 2: Define protocol dataclasses and stable IDs

**Files:**
- Create: `src/experiment_protocol/models.py`
- Create: `src/experiment_protocol/ids.py`
- Create: `src/experiment_protocol/__init__.py`
- Test: `tests/experiment_protocol/test_ids.py`
- Test: `tests/experiment_protocol/test_models.py`

- [ ] **Step 1: Write the failing ID stability test**

```python
from src.experiment_protocol.ids import build_query_id


def test_build_query_id_is_stable():
    first = build_query_id("conv-1", "s1_raw_user_turn", 42, "user")
    second = build_query_id("conv-1", "s1_raw_user_turn", 42, "user")
    assert first == second
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/experiment_protocol/test_ids.py::test_build_query_id_is_stable -v`
Expected: FAIL with import error.

- [ ] **Step 3: Write minimal implementation**

```python
import hashlib


def build_query_id(conversation_id: str, strategy_id: str, turn_index: int, role: str) -> str:
    raw = f"{conversation_id}|{strategy_id}|{turn_index}|{role}"
    return hashlib.sha1(raw.encode("utf-8")).hexdigest()[:16]
```

Also define dataclasses or pydantic models for:
- `TurnRecord`
- `ConversationSplit`
- `WriteRunRecord`
- `RetrievalRunRecord`
- `UIViewModel`

- [ ] **Step 4: Run tests to verify they pass**

Run: `pytest tests/experiment_protocol/test_ids.py tests/experiment_protocol/test_models.py -v`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add src/experiment_protocol tests/experiment_protocol
git commit -m "feat: add experiment protocol models and ids"
```

### Task 3: Implement turn merge logic

**Files:**
- Create: `src/data_prep/turns.py`
- Create: `src/data_prep/__init__.py`
- Test: `tests/data_prep/test_turns.py`

- [ ] **Step 1: Write the failing turn merge test**

```python
from src.data_prep.turns import merge_consecutive_messages


def test_merge_consecutive_messages_merges_same_role_messages():
    raw = [
        {"idx": 1, "role": "user", "content": "a"},
        {"idx": 2, "role": "user", "content": "b"},
        {"idx": 3, "role": "assistant", "content": "c"},
    ]
    turns = merge_consecutive_messages(raw)
    assert len(turns) == 2
    assert turns[0]["content"] == "a\n\nb"
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/data_prep/test_turns.py::test_merge_consecutive_messages_merges_same_role_messages -v`
Expected: FAIL with import error.

- [ ] **Step 3: Write minimal implementation**

Port the already validated merge logic from `run_chat_jsonl_framework_tests.py` into `src/data_prep/turns.py` without changing behavior.

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest tests/data_prep/test_turns.py -v`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add src/data_prep/turns.py tests/data_prep/test_turns.py
git commit -m "feat: extract turn merge logic"
```

### Task 4: Implement split rules for fixed and adaptive modes

**Files:**
- Create: `src/data_prep/splitter.py`
- Test: `tests/data_prep/test_splitter.py`

- [ ] **Step 1: Write the failing split mode tests**

```python
from src.data_prep.splitter import split_turns


def test_split_turns_uses_fixed_900_100_when_turns_ge_1000():
    turns = [{"turn_index": i} for i in range(1000)]
    result = split_turns(turns)
    assert result.split_mode == "fixed_900_100"
    assert len(result.train_turns) == 900
    assert len(result.retrieval_pool_turns) == 100


def test_split_turns_uses_adaptive_ratio_when_turns_lt_1000():
    turns = [{"turn_index": i} for i in range(500)]
    result = split_turns(turns)
    assert result.split_mode == "adaptive_ratio"
    assert len(result.train_turns) == 400
    assert len(result.retrieval_pool_turns) == 100
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/data_prep/test_splitter.py -v`
Expected: FAIL with import error.

- [ ] **Step 3: Write minimal implementation**

Implement `split_turns(turns, fixed_train=900, fixed_eval=100, adaptive_ratio=0.8)` returning a model that includes:
- `split_mode`
- `train_turns`
- `retrieval_pool_turns`

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest tests/data_prep/test_splitter.py -v`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add src/data_prep/splitter.py tests/data_prep/test_splitter.py
git commit -m "feat: implement conversation split rules"
```

### Task 5: Implement fixed-seed query sampler

**Files:**
- Create: `src/data_prep/query_sampler.py`
- Test: `tests/data_prep/test_query_sampler.py`

- [ ] **Step 1: Write the failing sampler stability test**

```python
from src.data_prep.query_sampler import sample_query_turns


def test_sample_query_turns_is_seed_stable():
    turns = [{"turn_index": i, "role": "user"} for i in range(10)]
    first = sample_query_turns(turns, ratio=0.3, seed=7)
    second = sample_query_turns(turns, ratio=0.3, seed=7)
    assert first == second
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/data_prep/test_query_sampler.py::test_sample_query_turns_is_seed_stable -v`
Expected: FAIL with import error.

- [ ] **Step 3: Write minimal implementation**

Implement:
- user-turn main sampling
- assistant-turn probe sampling
- fixed-seed deterministic ordering
- ratio-based sample count with minimum 1 when pool non-empty

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest tests/data_prep/test_query_sampler.py -v`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add src/data_prep/query_sampler.py tests/data_prep/test_query_sampler.py
git commit -m "feat: add deterministic query sampler"
```

### Task 6: Build dataset manifest and conversation split export command

**Files:**
- Create: `src/data_prep/build_dataset.py`
- Create: `scripts/build_conversation_splits.py`
- Create: `src/experiment_protocol/io.py`
- Test: `tests/data_prep/test_splitter.py`
- Test: `tests/experiment_protocol/test_models.py`

- [ ] **Step 1: Write the failing dataset build test**

```python
from src.data_prep.build_dataset import build_dataset_bundle


def test_build_dataset_bundle_returns_manifest_and_splits(tmp_path):
    bundle = build_dataset_bundle([], source_file="sample.jsonl", seed=7)
    assert "manifest" in bundle
    assert "conversation_splits" in bundle
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/data_prep/test_splitter.py::test_build_dataset_bundle_returns_manifest_and_splits -v`
Expected: FAIL with import error.

- [ ] **Step 3: Write minimal implementation**

Implement `build_dataset_bundle(...)` and CLI script:

```bash
python3 scripts/build_conversation_splits.py chat_len_gt_1000_10_users.jsonl --output-dir outputs/protocol_dataset
```

Expected output files:
- `dataset_manifest.json`
- `conversation_splits.json`

- [ ] **Step 4: Run tests to verify they pass**

Run: `pytest tests/data_prep tests/experiment_protocol -v`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add src/data_prep/build_dataset.py src/experiment_protocol/io.py scripts/build_conversation_splits.py tests/data_prep tests/experiment_protocol
git commit -m "feat: export standardized conversation split bundle"
```

---

## Chunk 2: Framework Adapters and Execution Runners

### Task 7: Define adapter interface

**Files:**
- Create: `src/framework_adapters/base.py`
- Create: `src/framework_adapters/__init__.py`
- Test: `tests/framework_adapters/test_mem0_adapter.py`

- [ ] **Step 1: Write the failing adapter contract test**

```python
from src.framework_adapters.base import BaseMemoryAdapter


def test_base_memory_adapter_defines_required_methods():
    assert hasattr(BaseMemoryAdapter, "write_conversation")
    assert hasattr(BaseMemoryAdapter, "retrieve_memories")
    assert hasattr(BaseMemoryAdapter, "export_raw_storage")
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/framework_adapters/test_mem0_adapter.py::test_base_memory_adapter_defines_required_methods -v`
Expected: FAIL with import error.

- [ ] **Step 3: Write minimal implementation**

Define abstract methods:
- `write_conversation(...)`
- `retrieve_memories(...)`
- `export_raw_storage(...)`

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest tests/framework_adapters/test_mem0_adapter.py::test_base_memory_adapter_defines_required_methods -v`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add src/framework_adapters/base.py src/framework_adapters/__init__.py tests/framework_adapters/test_mem0_adapter.py
git commit -m "feat: define memory adapter interface"
```

### Task 8: Extract mem0 adapter from existing script

**Files:**
- Create: `src/framework_adapters/mem0_adapter.py`
- Modify: `run_chat_jsonl_framework_tests.py`
- Test: `tests/framework_adapters/test_mem0_adapter.py`

- [ ] **Step 1: Write the failing mem0 adapter test**

```python
from src.framework_adapters.mem0_adapter import Mem0Adapter


def test_mem0_adapter_builds_experiment_unit_name():
    adapter = Mem0Adapter(model_name="gpt-4o-mini", ingest_mode="user_only")
    assert adapter.experiment_unit == "mem0__gpt-4o-mini__user_only"
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/framework_adapters/test_mem0_adapter.py::test_mem0_adapter_builds_experiment_unit_name -v`
Expected: FAIL with import error.

- [ ] **Step 3: Write minimal implementation**

Move only the already validated mem0 configuration and raw export logic into `Mem0Adapter`.
Do not add retrieval strategy logic in this step.

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest tests/framework_adapters/test_mem0_adapter.py -v`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add src/framework_adapters/mem0_adapter.py run_chat_jsonl_framework_tests.py tests/framework_adapters/test_mem0_adapter.py
git commit -m "refactor: extract mem0 adapter"
```

### Task 9: Extract EverMemOS adapter from existing script

**Files:**
- Create: `src/framework_adapters/evermemos_adapter.py`
- Modify: `run_chat_jsonl_framework_tests.py`
- Test: `tests/framework_adapters/test_evermemos_adapter.py`

- [ ] **Step 1: Write the failing EverMemOS adapter test**

```python
from src.framework_adapters.evermemos_adapter import EverMemOSAdapter


def test_evermemos_adapter_builds_experiment_unit_name():
    adapter = EverMemOSAdapter(model_name="gpt-5-mini", ingest_mode="pair_slice", api_port=1996)
    assert adapter.experiment_unit == "evermemos__gpt-5-mini__pair_slice"
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/framework_adapters/test_evermemos_adapter.py::test_evermemos_adapter_builds_experiment_unit_name -v`
Expected: FAIL with import error.

- [ ] **Step 3: Write minimal implementation**

Move only the already validated EverMemOS lifecycle, health check, write, and raw export logic into `EverMemOSAdapter`.
Keep port injection and `limit <= 500` fetch behavior intact.

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest tests/framework_adapters/test_evermemos_adapter.py -v`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add src/framework_adapters/evermemos_adapter.py run_chat_jsonl_framework_tests.py tests/framework_adapters/test_evermemos_adapter.py
git commit -m "refactor: extract evermemos adapter"
```

### Task 10: Implement write runner for 8 experiment units

**Files:**
- Create: `src/runners/write_runner.py`
- Create: `src/runners/__init__.py`
- Create: `scripts/run_write_matrix.py`
- Modify: `run_chat_jsonl_parallel_matrix.py`
- Test: `tests/runners/test_write_runner.py`

- [ ] **Step 1: Write the failing write runner test**

```python
from src.runners.write_runner import list_experiment_units


def test_list_experiment_units_returns_eight_units():
    units = list_experiment_units(["gpt-4o-mini", "gpt-5-mini"])
    assert len(units) == 8
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/runners/test_write_runner.py::test_list_experiment_units_returns_eight_units -v`
Expected: FAIL with import error.

- [ ] **Step 3: Write minimal implementation**

Implement:
- experiment unit enumeration
- write run orchestration
- `write_runs/<experiment_unit>.json` export
- keep current parallel matrix launcher working by delegating to the new runner

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest tests/runners/test_write_runner.py -v`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add src/runners/write_runner.py scripts/run_write_matrix.py run_chat_jsonl_parallel_matrix.py tests/runners/test_write_runner.py
git commit -m "feat: add standardized write runner"
```

---

## Chunk 3: Retrieval Strategies, View Model, and Frontend

### Task 11: Implement retrieval strategy base contract

**Files:**
- Create: `src/retrieval_strategies/base.py`
- Create: `src/retrieval_strategies/__init__.py`
- Test: `tests/retrieval_strategies/test_s1_raw_user_turn.py`

- [ ] **Step 1: Write the failing strategy contract test**

```python
from src.retrieval_strategies.base import BaseRetrievalStrategy


def test_base_retrieval_strategy_defines_build_query_payload():
    assert hasattr(BaseRetrievalStrategy, "build_query_payload")
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/retrieval_strategies/test_s1_raw_user_turn.py::test_base_retrieval_strategy_defines_build_query_payload -v`
Expected: FAIL with import error.

- [ ] **Step 3: Write minimal implementation**

Define abstract properties/methods:
- `strategy_id`
- `strategy_version`
- `build_query_payload(...)`
- `supports_role(...)`

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest tests/retrieval_strategies/test_s1_raw_user_turn.py::test_base_retrieval_strategy_defines_build_query_payload -v`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add src/retrieval_strategies/base.py src/retrieval_strategies/__init__.py tests/retrieval_strategies/test_s1_raw_user_turn.py
git commit -m "feat: define retrieval strategy contract"
```

### Task 12: Implement `s1_raw_user_turn`

**Files:**
- Create: `src/retrieval_strategies/s1_raw_user_turn.py`
- Test: `tests/retrieval_strategies/test_s1_raw_user_turn.py`

- [ ] **Step 1: Write the failing strategy test**

```python
from src.retrieval_strategies.s1_raw_user_turn import RawUserTurnStrategy


def test_raw_user_turn_strategy_uses_query_text_only():
    strategy = RawUserTurnStrategy()
    payload = strategy.build_query_payload(query_text="hello", ctx_window=[])
    assert payload["query_text"] == "hello"
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/retrieval_strategies/test_s1_raw_user_turn.py -v`
Expected: FAIL with import error.

- [ ] **Step 3: Write minimal implementation**

Implement payload builder that only includes current query text and metadata.

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest tests/retrieval_strategies/test_s1_raw_user_turn.py -v`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add src/retrieval_strategies/s1_raw_user_turn.py tests/retrieval_strategies/test_s1_raw_user_turn.py
git commit -m "feat: add raw user turn retrieval strategy"
```

### Task 13: Implement `s2_ctx_plus_query`

**Files:**
- Create: `src/retrieval_strategies/s2_ctx_plus_query.py`
- Test: `tests/retrieval_strategies/test_s2_ctx_plus_query.py`

- [ ] **Step 1: Write the failing context strategy test**

```python
from src.retrieval_strategies.s2_ctx_plus_query import ContextPlusQueryStrategy


def test_context_plus_query_strategy_includes_ctx_lines():
    strategy = ContextPlusQueryStrategy()
    payload = strategy.build_query_payload(query_text="hello", ctx_window=["a", "b"])
    assert "a" in payload["query_text"]
    assert "hello" in payload["query_text"]
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/retrieval_strategies/test_s2_ctx_plus_query.py -v`
Expected: FAIL with import error.

- [ ] **Step 3: Write minimal implementation**

Implement strategy that concatenates the selected CTX window with the current query using a stable prompt format.

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest tests/retrieval_strategies/test_s2_ctx_plus_query.py -v`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add src/retrieval_strategies/s2_ctx_plus_query.py tests/retrieval_strategies/test_s2_ctx_plus_query.py
git commit -m "feat: add context plus query retrieval strategy"
```

### Task 14: Implement `s3_assistant_turn_probe`

**Files:**
- Create: `src/retrieval_strategies/s3_assistant_turn_probe.py`
- Test: `tests/retrieval_strategies/test_s3_assistant_turn_probe.py`

- [ ] **Step 1: Write the failing assistant strategy test**

```python
from src.retrieval_strategies.s3_assistant_turn_probe import AssistantTurnProbeStrategy


def test_assistant_turn_probe_strategy_only_supports_assistant_role():
    strategy = AssistantTurnProbeStrategy()
    assert strategy.supports_role("assistant") is True
    assert strategy.supports_role("user") is False
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/retrieval_strategies/test_s3_assistant_turn_probe.py -v`
Expected: FAIL with import error.

- [ ] **Step 3: Write minimal implementation**

Implement assistant-only query builder and explicit role gating.

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest tests/retrieval_strategies/test_s3_assistant_turn_probe.py -v`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add src/retrieval_strategies/s3_assistant_turn_probe.py tests/retrieval_strategies/test_s3_assistant_turn_probe.py
git commit -m "feat: add assistant turn probe strategy"
```

### Task 15: Implement retrieval runner and result normalization

**Files:**
- Create: `src/runners/retrieval_runner.py`
- Create: `scripts/run_retrieval_matrix.py`
- Test: `tests/runners/test_retrieval_runner.py`

- [ ] **Step 1: Write the failing retrieval runner test**

```python
from src.runners.retrieval_runner import normalize_response_item


def test_normalize_response_item_keeps_rank_title_content():
    item = normalize_response_item({"title": "t", "content": "c", "score": 0.8}, rank=1)
    assert item["rank"] == 1
    assert item["title"] == "t"
    assert item["content"] == "c"
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/runners/test_retrieval_runner.py::test_normalize_response_item_keeps_rank_title_content -v`
Expected: FAIL with import error.

- [ ] **Step 3: Write minimal implementation**

Implement:
- strategy loop
- adapter retrieval invocation
- normalized result export to `retrieval_runs/<strategy>/<experiment_unit>.json`
- preserve raw request / raw response / error / timing

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest tests/runners/test_retrieval_runner.py -v`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add src/runners/retrieval_runner.py scripts/run_retrieval_matrix.py tests/runners/test_retrieval_runner.py
git commit -m "feat: add retrieval runner and normalization"
```

### Task 16: Build UI view model generator

**Files:**
- Create: `src/runners/view_model_builder.py`
- Create: `scripts/build_ui_view_model.py`
- Test: `tests/runners/test_view_model_builder.py`

- [ ] **Step 1: Write the failing view model test**

```python
from src.runners.view_model_builder import build_ui_card


def test_build_ui_card_maps_query_and_experiment_results():
    card = build_ui_card(
        query_record={"query_id": "q1", "query_text": "hello", "query_role": "user", "ctx_window": []},
        experiment_results=[],
    )
    assert card["query_id"] == "q1"
    assert card["query_text"] == "hello"
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/runners/test_view_model_builder.py::test_build_ui_card_maps_query_and_experiment_results -v`
Expected: FAIL with import error.

- [ ] **Step 3: Write minimal implementation**

Build `ui_view_model.json` from:
- `dataset_manifest.json`
- `conversation_splits.json`
- `retrieval_runs/...`

Ensure every card includes:
- left-panel CTX
- query role
- strategy label
- eight experiment result slots

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest tests/runners/test_view_model_builder.py -v`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add src/runners/view_model_builder.py scripts/build_ui_view_model.py tests/runners/test_view_model_builder.py
git commit -m "feat: add ui view model builder"
```

### Task 17: Scaffold frontend with mock view model

**Files:**
- Create: `web/package.json`
- Create: `web/src/main.(ts|tsx)`
- Create: `web/src/App.(ts|tsx)`
- Create: `web/src/components/ControlBar.(ts|tsx)`
- Create: `web/src/components/ContextPanel.(ts|tsx)`
- Create: `web/src/components/ResultGrid.(ts|tsx)`
- Create: `web/src/components/ExperimentCard.(ts|tsx)`
- Create: `web/src/components/DebugDrawer.(ts|tsx)`
- Create: `web/src/types/ui-view-model.(ts|tsx)`
- Create: `web/src/data/loadViewModel.(ts|tsx)`

- [ ] **Step 1: Create a mock `ui_view_model.json` fixture**

Create a minimal mock file under `web/src/data/mock-ui-view-model.json` matching the agreed schema.

- [ ] **Step 2: Wire the app to render the three main regions**

Render:
- top control bar
- left CTX/query panel
- right result grid

- [ ] **Step 3: Add explicit user/assistant role styles**

Use visible labels or contrasting chips so `user turn` and `assistant turn` are immediately distinguishable.

- [ ] **Step 4: Verify the page loads locally**

Run the chosen frontend dev command.
Expected: page renders with mock data and no runtime errors.

- [ ] **Step 5: Commit**

```bash
git add web
git commit -m "feat: scaffold memory comparison frontend"
```

### Task 18: Replace mock frontend data with generated `ui_view_model.json`

**Files:**
- Modify: `web/src/data/loadViewModel.(ts|tsx)`
- Modify: `web/src/App.(ts|tsx)`
- Modify: `scripts/build_ui_view_model.py`

- [ ] **Step 1: Point frontend loader at generated view model output**

Support loading `ui_view_model.json` from the standardized output directory.

- [ ] **Step 2: Add error and empty-state handling**

Display:
- file missing
- partial experiment matrix
- empty recall
- request failure

- [ ] **Step 3: Verify with real generated data**

Run the full pipeline on a small sample and load the resulting `ui_view_model.json` in the frontend.
Expected: cards render for all available experiment units.

- [ ] **Step 4: Smoke-test role and strategy switching**

Verify:
- `user` vs `assistant` query labels are correct
- `s1/s2/s3` switching updates cards and CTX panel

- [ ] **Step 5: Commit**

```bash
git add web scripts/build_ui_view_model.py
git commit -m "feat: connect frontend to generated experiment outputs"
```

---

## Execution Order and Parallelization

### Must finish first
1. Chunk 1 / Task 1-6
- Protocol
- Turn merge
- Split rules
- Query sampler
- Dataset export

These tasks unblock every downstream subsystem.

### Can start after Chunk 1 is stable
2. Chunk 2 / Task 7-10
- Framework adapters
- Write runner

3. Chunk 3 / Task 17
- Frontend scaffold with mock data

These can run in parallel once protocol shape is fixed.

### Can start after adapters exist
4. Chunk 3 / Task 11-15
- Retrieval strategy contract
- Three retrieval strategies
- Retrieval runner

### Can start after retrieval output is stable
5. Chunk 3 / Task 16 and Task 18
- View model builder
- Frontend real data integration

### Suggested agent split
- Agent A: Chunk 1
- Agent B: Chunk 2 / mem0 adapter + write runner
- Agent C: Chunk 2 / EverMemOS adapter
- Agent D: Chunk 3 / retrieval strategies + retrieval runner
- Agent E: Chunk 3 / frontend scaffold + UI integration
- Reviewer agent: protocol and runner result review only

---

## Review Checklist for Follow-up Reviewer

When other agents submit work, review these items first:

1. IDs and seeds are stable and recorded.
2. `fixed_900_100` and `adaptive_ratio` are implemented exactly as specified.
3. `s1/s2/s3` are explicit strategy objects, not hidden branches in a monolithic script.
4. Adapters isolate framework differences and do not leak UI concerns.
5. `ui_view_model.json` is derived from protocol files, not hand-built from raw runner internals.
6. Empty recall, partial results, and failures are visible in frontend and result files.

---

Plan complete and saved to `docs/superpowers/plans/2026-03-10-memory-eval-platform.md`. Ready to execute?
