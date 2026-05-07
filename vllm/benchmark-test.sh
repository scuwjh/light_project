#!/bin/bash

# ================== Qwen3-8B vLLM 多卡启动脚本 ==================
export NCCL_P2P_DISABLE=1          # 3090 多卡常用，避免通信问题

MODEL_PATH="/data/public/models/Qwen3-8B"

vllm bench serve ${MODEL_PATH} \
  --port 8000 \
  --tensor-parallel-size 2 \
  --enable-reasoning \
  --reasoning-parser deepseek_r1 \
  --max-model-len 8192 \
  --gpu-memory-utilization 0.88 \
  --max-num-seqs 64 \
  --served-model-name Qwen/Qwen3-8B \
  --kv-cache-dtype auto
echo "✅ vLLM 服务启动完成！访问 http://localhost:8000"
