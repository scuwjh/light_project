#!/bin/bash
# ================================================
# Qwen3-8B + 单卡 3090 最终稳定版 benchmark
# 已彻底解决 "unrecognized arguments: false false"
# ================================================

set -e

SCRIPT_DIR=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
PROJECT_ROOT=$(cd "$SCRIPT_DIR/.." && pwd)

WORK_DIR="$PROJECT_ROOT/qwen3-8b-small-bench"
mkdir -p "$WORK_DIR/results" "$WORK_DIR/figures"

echo "📍 项目根目录: $PROJECT_ROOT"
echo "📍 只使用 GPU 0"

# 3 组 serve 配置（已改为 vLLM 能识别的 --enable-xxx / --no-enable-xxx 形式）
SERVE_CONFIGS=(
  "baseline:--no-enable-prefix-caching --no-enable-chunked-prefill --max-num-seqs 64 --gpu-memory-utilization 0.8 --enforce-eager"
  "prefix_only:--enable-prefix-caching --no-enable-chunked-prefill --max-num-seqs 64 --gpu-memory-utilization 0.8 --enforce-eager"
  "prefix+chunked:--enable-prefix-caching --enable-chunked-prefill --max-num-seqs 128 --gpu-memory-utilization 0.8 --enforce-eager"
)

# 4 组 bench 配置
BENCH_CONFIGS=(
  "short_low:--random-input-len 256 --random-output-len 64 --max-concurrency 32"
  "short_high:--random-input-len 256 --random-output-len 64 --max-concurrency 128"
  "medium:--random-input-len 512 --random-output-len 128 --max-concurrency 64"
  "long:--random-input-len 1024 --random-output-len 256 --max-concurrency 64"
)

echo "🚀 开始执行最终稳定版 benchmark（共 12 组）..."

for serve_item in "${SERVE_CONFIGS[@]}"; do
  serve_name="${serve_item%%:*}"
  serve_args="${serve_item#*:}"

  echo "========================================"
  echo "📌 测试 serve 配置: $serve_name"
  echo "========================================"

  # 启动服务（仅 GPU 0）
  CUDA_VISIBLE_DEVICES=0 vllm serve /data/public/models/Qwen3-8B \
    --tensor-parallel-size 1 \
    --max-model-len 8192 \
    $serve_args \
    --port 8000 > "$WORK_DIR/results/${serve_name}_server.log" 2>&1 &

  SERVER_PID=$!
  echo "vLLM 服务启动（PID: $SERVER_PID），等待服务就绪..."

  # 智能等待（最多 180 秒）
  for i in {1..180}; do
    if curl -s -o /dev/null -w "%{http_code}" http://127.0.0.1:8000/v1/models | grep -q "200"; then
      echo "✅ 服务已就绪！"
      sleep 10
      break
    fi
    sleep 1
    [ $((i % 15)) -eq 0 ] && echo "  等待中... ($i 秒)"
  done

  # 执行 bench 测试
  for bench_item in "${BENCH_CONFIGS[@]}"; do
    bench_name="${bench_item%%:*}"
    bench_args="${bench_item#*:}"
    result_name="${serve_name}_${bench_name}"

    echo "  → 执行 bench: $bench_name"

    CUDA_VISIBLE_DEVICES=0 vllm bench serve \
      --backend vllm \
      --host 127.0.0.1 \
      --port 8000 \
      --dataset-name random \
      --num-prompts 500 \
      --num-warmups 10 \
      $bench_args > "$WORK_DIR/results/${result_name}.log" 2>&1

    echo "  ✅ $result_name 测试完成"
  done

  kill $SERVER_PID 2>/dev/null || true
  sleep 5
done

echo "✅ 全部 12 组测试完成！"
echo "结果保存在: $WORK_DIR/results/"