# Database Guidelines

> Database patterns and conventions for this project.

---

## Overview

This project is a **benchmarking framework** — it does **not** own a primary database. Instead, it interacts with external memory systems that each manage their own storage:

- **Mem0**: PostgreSQL with pgvector extension for vector storage
- **EverMemOS**: MongoDB + Milvus vector DB + Elasticsearch
- **MemU**: PostgreSQL + Temporal workflow engine
- **Zep**: Internal storage (community edition)

The framework itself uses **JSON/JSONL files** as its primary data format for experiment inputs, outputs, and checkpoints. No ORM is used within this project.

---

## Database Reset Policy

- Only reset databases when absolutely necessary.
- If intermediate issues require re-running data, create a **new collection** to isolate different experiment data rather than resetting existing data.
- This ensures previous experiment results remain intact and reproducible.

---

## Data Storage Patterns

### JSON/JSONL as Primary Format

Experiment data flows through JSON/JSONL files:

```
Input:    data/*.jsonl                           → Raw conversation data
Bundle:   outputs/<exp>/prepared_bundle.json     → Preprocessed dataset
Results:  outputs/<exp>/write_runs/*.json        → Write pass results
          outputs/<exp>/retrieval_runs/*.json    → Retrieval pass results
```

### Writing JSON

From `src/experiment_protocol/io.py:8-10`:

```python
def write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
```

### Writing JSONL (Append)

From `run_llm_log_replay_compare.py:39-43`:

```python
def append_jsonl(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as fp:
        fp.write(json.dumps(payload, ensure_ascii=False))
        fp.write("\n")
```

### Reading JSONL

From `run_llm_log_replay_compare.py:72-85`:

```python
def read_last_jsonl_rows(path: Path, tail_size: int) -> list[dict[str, Any]]:
    rows: deque[dict[str, Any]] = deque(maxlen=tail_size)
    with path.open("r", encoding="utf-8") as fp:
        for raw_line in fp:
            line = raw_line.strip()
            if not line:
                continue
            try:
                payload = json.loads(line)
            except json.JSONDecodeError:
                continue
            if isinstance(payload, dict):
                rows.append(payload)
    return list(rows)
```

---

## Checkpoint / Resume Pattern

The write runner uses checkpoint files for resume capability. This is critical for long-running write passes.

From `src/runners/write_runner.py:23-42` — error collection during writes:

```python
def _collect_errors(conversation_results: list[dict[str, Any]]) -> list[dict[str, Any]]:
    errors: list[dict[str, Any]] = []
    for item in conversation_results:
        if item.get("error_count"):
            errors.append({
                "conversation_id": item.get("conversation_id"),
                "row_index": item.get("row_index"),
                "errors": item.get("errors", []),
            })
    return errors
```

---

## Collection Naming Conventions

When creating collections or namespaces in external memory systems:

- Use the pattern: `{framework}__{model}__{ingest_mode}` as `experiment_unit`
- Include a timestamp-based identifier for isolation
- Example: `mem0__gpt-4o-mini__user_only__20260415`

### Experiment Unit Builder

From `src/experiment_protocol/ids.py:22-23`:

```python
def build_experiment_unit(framework: str, model_name: str, ingest_mode: str) -> str:
    return f"{framework}__{model_name}__{ingest_mode}"
```

### Adapter-Level User ID

Adapters construct runtime user IDs containing experiment context for data isolation.

### ID Generation (Deterministic SHA1)

From `src/experiment_protocol/ids.py:6-11`:

```python
def _short_sha1(raw: str) -> str:
    return hashlib.sha1(raw.encode("utf-8")).hexdigest()[:16]

def build_conversation_id(dataset_user_id: str, dataset_pair_id: str) -> str:
    return f"conv_{_short_sha1(f'{dataset_user_id}|{dataset_pair_id}')}"
```

---

## Vector Database Configuration

### DashScope Embedding (Default)

From `src/framework_adapters/mem0_adapter.py:99-108`:

```python
"embedder": {
    "provider": "dashscope",
    "config": {
        "model": self.args.mem0_embedding_model,
        "api_key": emb_key,
        "base_url": emb_base,
        "request_timeout": getattr(self.args, "mem0_embedding_timeout_sec", 30),
        "embedding_dims": getattr(self.args, "mem0_embedding_dims", 1024),
    },
},
```

- **Provider**: DashScope (Alibaba Cloud)
- **Model**: `text-embedding-v4`
- **Dimensions**: 1024

---

## Common Mistakes

### 1. Forgetting to create new collections for new experiments

```python
# BAD: Reusing an existing collection pollutes results
adapter.write_conversation(conv)  # writes to old data

# GOOD: Use unique experiment_unit per run
experiment_unit = f"{framework}__{model}__{mode}__{timestamp}"
```

### 2. Not checking service readiness before writes

```python
# BAD: Assuming the service is up
adapter.write_conversation(conv)

# GOOD: Always check readiness first
adapter.check_ready()  # raises if service unavailable
```

### 3. Writing large payloads without pagination

For conversations with many turns, chunk the write operations and track errors per-chunk rather than failing the entire conversation.
