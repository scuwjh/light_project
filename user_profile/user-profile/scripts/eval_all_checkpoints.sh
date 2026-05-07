#!/bin/bash
# 对指定训练目录下的所有 checkpoint 依次评估，结果写入 all_checkpoint_res/

set -e

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
PROJECT_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"

TRAIN_DIR="${1:-$PROJECT_ROOT/reports/output_qwen3_user_profile_less_token/v0-20260310-195103}"
OUTPUT_DIR="$TRAIN_DIR/all_checkpoint_res"

mkdir -p "$OUTPUT_DIR"

# 清空旧的 metric.txt
> "$OUTPUT_DIR/metric.txt"

echo "训练目录: $TRAIN_DIR"
echo "结果目录: $OUTPUT_DIR"
echo ""

# 按 checkpoint 编号排序
CHECKPOINTS=$(ls -d "$TRAIN_DIR"/checkpoint-* 2>/dev/null | sort -t'-' -k2 -n)

if [ -z "$CHECKPOINTS" ]; then
    echo "未找到任何 checkpoint，退出"
    exit 1
fi

TOTAL=$(echo "$CHECKPOINTS" | wc -l)
IDX=0

for CKPT in $CHECKPOINTS; do
    IDX=$((IDX + 1))
    CKPT_NAME=$(basename "$CKPT")
    echo "[$IDX/$TOTAL] 评估 $CKPT_NAME ..."

    python "$SCRIPT_DIR/evaluate_model.py" \
        --ckpt "$CKPT" \
        --output-dir "$OUTPUT_DIR" \
        --batch-size 8

    echo ""
done

echo "全部完成！metric 汇总: $OUTPUT_DIR/metric.txt"
