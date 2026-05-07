# prompts_debug.py Enhancement Design

**Date**: 2026-04-22
**File**: `mock_full_chat/prompts_debug.py`
**Data source**: `mock_full_chat/batch_retrieve_results.jsonl`

---

## Overview

Enhance `prompts_debug.py` from a pure template file into a runnable CLI tool with two modes:
- **preview**: randomly sample N records, assemble prompt, write to `/tmp/prompt_debug.txt`
- **batch**: call LLM in groups of 10, save structured results to JSONL

---

## File Structure

```
prompts_debug.py
├── PROMPT_VERSION = "v1"          # top-level, appears in output filename
├── detect_valid_memory_template   # existing
├── group_item_prompt_template     # existing
├── _load_records()                # load + filter batch_retrieve_results.jsonl
├── _format_group_item()           # format one record into group_item_prompt_template
├── _assemble_prompt()             # assemble N items into detect_valid_memory_template
├── cmd_preview(n)                 # mode 1
├── cmd_batch(model, workers, resume)  # mode 2
└── main()                         # argparse entry point
```

---

## Mode 1: Preview

**Command**: `python prompts_debug.py preview [-n 10]`

**Steps**:
1. Load all records from `batch_retrieve_results.jsonl`
2. Filter to `memory_count > 0`
3. Random sample N records (default 10)
4. Format each with `group_item_prompt_template`:
   - **context** → `query` field
   - **summary** → `summary` field (or "(none)" if null)
   - **fact** → `memories` list joined as `- {content} (score={score:.3f})` per line
5. Assemble into `detect_valid_memory_template` as `{group_prompt}`
6. Write to `/tmp/prompt_debug.txt`
7. Print the output path

---

## Mode 2: Batch

**Command**: `python prompts_debug.py batch [--model MODEL] [--workers 4] [--resume]`

**LLM config**: reuse same config file as `server.py` (`config1.py` → reads `model_api_base`, `model_api_key_env_name`, `model_name`). `--model` overrides model name.

**Steps**:
1. Load all records, filter `memory_count > 0`
2. Group into chunks of 10
3. For each group:
   - Assemble prompt using templates
   - Call LLM (same HTTP API pattern as `server.py._call_llm`)
   - Write one output record to results JSONL
4. Output file: `mock_full_chat/batch_eval_{model_name}_{PROMPT_VERSION}.jsonl`

**Output record per group**:
```json
{
  "group_records": [
    {
      "session_key": "...",
      "msg_cursor": 5,
      "query_mode": "single",
      "msg_content": "...",
      "query": "...",
      "memory_count": 3,
      "memories": [{"content": "...", "score": 0.45, "memory_layer": "fact"}],
      "summary": "..."
    }
  ],
  "llm_response": "..."
}
```

**Resume**: skip groups where the first record's `(session_key, msg_cursor, query_mode)` already exists in the output file.

---

## Key Decisions

- Filter `memory_count > 0` in both modes (records with no memories are not evaluable)
- Group size fixed at 10 (matches template design)
- `PROMPT_VERSION` in filename enables side-by-side comparison across prompt iterations
- `--model` CLI override allows testing different models without editing the file
