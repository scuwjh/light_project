#!/usr/bin/env bash
set -e

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
PROJECT_ROOT="$(dirname "$SCRIPT_DIR")"
INPUT="$PROJECT_ROOT/data/init_data_fd.jsonl"
OUT_DIR="$PROJECT_ROOT/data/dataset_more/train_set"

mkdir -p "$OUT_DIR"

for THRESHOLD in 50 100 300 500 1000 2000; do
    FINAL="$OUT_DIR/init_data_fd_pd_${THRESHOLD}.jsonl"
    echo "===== threshold=$THRESHOLD ====="

    # 1. 模式降重
    python "$SCRIPT_DIR/pattern_deduplication.py" \
        --input "$INPUT" \
        --threshold "$THRESHOLD" \
        --output "$FINAL"

    # 2. 模板降重，原地覆盖
    python "$SCRIPT_DIR/template_deduplication.py" \
        --input "$FINAL" \
        --output "$FINAL"

    echo "-> $FINAL"
done

echo ""
echo "全部完成！"
