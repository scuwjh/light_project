#!/bin/bash
# ================================================
# Qwen3-8B + 2x3090 小规模 benchmark 一键脚本
# 脚本存放位置：./scripts/ 目录
# 自动适配项目根目录，无论在哪里执行都正确
# ================================================

set -e  # 遇到错误立即退出

# ==================== 自动计算项目根目录 ====================
SCRIPT_DIR=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
PROJECT_ROOT=$(cd "$SCRIPT_DIR/.." && pwd)

echo "项目根目录: $PROJECT_ROOT"
echo "脚本目录: $SCRIPT_DIR"
echo "数据集路径: $PROJECT_ROOT/datasets/ShareGPT_V3_unfiltered_cleaned_split.json"

WORK_DIR="$PROJECT_ROOT/qwen3-8b-small-bench"
# ==================== 执行 sweep ====================
echo "开始执行小规模 benchmark（共 12 组）..."

vllm bench sweep serve \
  --serve-cmd "vllm serve /data/public/models/Qwen3-8B \
    --tensor-parallel-size 1 \
    --max-model-len 8192 \
    --gpu-memory-utilization 0.8" \
  --bench-cmd "vllm bench serve \
    --backend vllm \
    --host 127.0.0.1 \
    --port 8000 \
    --dataset-name random \
    --num-prompts 500 \
    --num-warmups 10" \
  --serve-params "$WORK_DIR/params/serve_params.json" \
  --bench-params "$WORK_DIR/params/bench_params.json" \
  --output-dir "$WORK_DIR/results" \
  --experiment-name qwen3-8b-small \
  --num-runs 1

echo "✅ Sweep 全部完成！结果目录：$WORK_DIR/results/sweep"
echo "📊 现在可以直接生成图表了（见下方命令）"