# Debug Replay Contract (Fact + Anchor)

## Scope

This contract defines the executable behavior for debug replay in `light_memory` when `debug_replay.enabled=true`.

## Config Contract

### Config Key
- Path: `debug_replay.enabled`
- Type: `bool`
- Default: `false`

### Runtime Behavior
- `false`: use existing mem0/qdrant retrieval and raw-list behavior.
- `true` and request has `max_extract_msg_cursor`: use debug replay version snapshots for fact memory in `/memory/retrieve` and `/memory/raw-list`.

## Data Contract

### Table: `debug_fact_versions`
- `id` INTEGER PRIMARY KEY AUTOINCREMENT
- `logical_memory_id` TEXT NOT NULL
- `event` TEXT NOT NULL (`ADD`/`UPDATE`/`DELETE`)
- `content` TEXT NULL
- `embedding_json` TEXT NULL
- `user_id` TEXT NOT NULL
- `assistant_id` TEXT NOT NULL
- `group_id` TEXT NOT NULL
- `product` TEXT NOT NULL
- `memory_layer` TEXT NOT NULL
- `memory_type` TEXT NOT NULL
- `fact_extract_seq` INTEGER NOT NULL
- `extract_msg_cursor` INTEGER NOT NULL
- `source_log_id` TEXT NULL
- `created_at` TEXT NOT NULL

### Table: `debug_anchor_versions`
- `id` INTEGER PRIMARY KEY AUTOINCREMENT
- `user_id` TEXT NOT NULL
- `assistant_id` TEXT NOT NULL
- `group_id` TEXT NOT NULL
- `product` TEXT NOT NULL
- `anchor_content` TEXT NOT NULL
- `word_count` INTEGER NOT NULL
- `fact_extract_seq` INTEGER NOT NULL
- `extract_msg_cursor` INTEGER NOT NULL
- `source_log_id` TEXT NULL
- `created_at` TEXT NOT NULL

## Write Path Contract

### API
- `POST /memory/write`

### Runtime Hooks
- `Mem0Runtime.write()` calls `_record_debug_replay_after_write()` after `self.memory.add()`.
- Fact events are captured from `response["results"]` and appended into `debug_fact_versions`.
- Anchor version is appended into `debug_anchor_versions` only when anchor state changed.

### Event Rules
- `ADD` and `UPDATE`: `content` may exist; `embedding_json` is written when content is non-empty.
- `DELETE`: `content` and `embedding_json` may be NULL.

## Retrieve/Raw-List Contract

### API
- `POST /memory/retrieve`
- `POST /memory/raw-list`

### Trigger Condition
- `debug_replay.enabled=true`
- and `max_extract_msg_cursor` is present
- and `retrieve_type` includes fact (`fact` or `all`)

### Snapshot Selection
- Select rows with session filters (`user_id`, optional `assistant_id`, optional `group_id`) and `extract_msg_cursor <= max_extract_msg_cursor`.
- Optional seq filter: `fact_extract_seq <= max_fact_extract_seq`.
- For each `logical_memory_id`, keep latest row by `(extract_msg_cursor DESC, fact_extract_seq DESC, id DESC)`.
- Remove snapshots where latest event is `DELETE`.

### Product Semantics
- Replay selection does **not** force `product` filtering by default, to keep consistency with legacy qdrant path.
- Optional `product` filtering remains available in storage API as an explicit parameter only.

### Score Semantics for `/memory/retrieve`
- If query embedding available and candidate has valid `embedding_json`: cosine score.
- If query embedding unavailable: fallback score `0.0` for all candidates (non-semantic ordering).
- If query embedding available but candidate embedding missing/invalid: fallback score `-1.0`.
- Candidate rows are still kept in result set; they are not silently dropped.

## Anchor Compatibility Contract

### Source Table
- `memory_anchor_state` from mem0 history manager.

### Query Rule
- If `group_id is None`, lookup accepts `(run_id = '' OR run_id IS NULL)`.
- Purpose: compatibility with potential legacy NULL rows.

## Validation Matrix

### Good Cases
- `debug_replay=false`: existing retrieve/raw-list behavior unchanged.
- `debug_replay=true` + `max_extract_msg_cursor`: historical snapshot excludes late UPDATE/DELETE correctly.
- Missing candidate embedding: retrieve still returns candidate (lower score), raw-list and retrieve candidate sets are consistent.

### Base Cases
- No rows before cursor: return empty list.
- `max_fact_extract_seq` provided: both retrieve and raw-list obey seq upper bound.

### Bad Cases
- `debug_replay=true` with non-sqlite history store: startup raises config error.
- invalid `embedding_json`: candidate kept, score fallback applied; no crash.

## Required Tests and Assertions

### Command-Level
- `python -m py_compile config.py mem0_runtime.py debug_replay_store.py schema.py test_debug_replay_store.py`
- `python test_debug_replay_store.py`
- `poetry run python test_qdrant_filter.py`

### Assertion Points
- Snapshot latest-version collapse works (ADD/UPDATE/DELETE timeline).
- Optional product filter behavior is explicit and not forced.
- Anchor lookup supports legacy `run_id IS NULL` when `group_id=None`.
