#!/usr/bin/env bash
set -euo pipefail

# 用户决策点：把 hibae 的正式对比命令固化成脚本，避免超长路径在终端换行时被 shell 拆断。
poetry run python run_compare_memory_servers.py \
  --input-file data/hibae_chat_records.jsonl \
  --max-size 5 \
  --seed 42 \
  --left-base-url http://127.0.0.1:8046 \
  --right-base-url http://127.0.0.1:8047 \
  --left-label anchor_off \
  --right-label anchor_on \
  --left-llm-log-file /data/shi/online/release/light_memory/logs/prompt_debug2/prompt_debug2_svr.jsonl \
  --right-llm-log-file /data/shi/online/release/light_memory/logs/prompt_debug_with_anchor/prompt_debug_with_anchor_svr.jsonl \
  --left-history-db-path /data/shi/online/release/light_memory/data/history.prompt_debug2.db \
  --right-history-db-path /data/shi/online/release/light_memory/data/history.prompt_debug3.db \
  --max-rounds 10 \
  --window-size 20 \
  --max-workers 5 \
  --memory-api-timeout-sec 300 \
  --output-dir outputs/debug
