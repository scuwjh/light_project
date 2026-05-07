#!/bin/bash

# ================== Qwen3-8B vLLM Benchmark Sweep（GPU1，前缀缓存，ShareGPT）==================
export CUDA_VISIBLE_DEVICES=1

MODEL_PATH="/data/public/models/Qwen3-8B"
DATASET_PATH=~/wjh_project/vllm/benchmark/datasets/ShareGPT_V3_unfiltered_cleaned_split.json
PARAMS_DIR=~/wjh_project/vllm/benchmark/params
OUTPUT_DIR=~/wjh_project/vllm/benchmark/results
EXPERIMENT_NAME="Qwen3-8B__prefix-cache__sharegpt"
PORT=8003

# ================== serve_params.json ==================
cat > ${PARAMS_DIR}/serve_params.json <<'EOF'
[
  {
    "enable_prefix_caching": true,
    "enable_chunked_prefill": false,
    "enforce_eager": false,
    "max_num_seqs": 64,
    "tensor_parallel_size": 1,
    "gpu_memory_utilization": 0.90,
    "quantization": null,
    "kv_cache_dtype": "auto"
  },
  {
    "enable_prefix_caching": true,
    "enable_chunked_prefill": false,
    "enforce_eager": false,
    "max_num_seqs": 128,
    "tensor_parallel_size": 1,
    "gpu_memory_utilization": 0.90,
    "quantization": null,
    "kv_cache_dtype": "auto"
  },
  {
    "enable_prefix_caching": true,
    "enable_chunked_prefill": false,
    "enforce_eager": false,
    "max_num_seqs": 256,
    "tensor_parallel_size": 1,
    "gpu_memory_utilization": 0.90,
    "quantization": null,
    "kv_cache_dtype": "auto"
  }
]
EOF

# ================== bench_params.json ==================
cat > ${PARAMS_DIR}/bench_params.json <<EOF
[
  {
    "num_prompts": 500,
    "num_warmups": 10,
    "burstiness": 1.0,
    "_benchmark_name": "sharegpt_单并发-64",
    "dataset_name": "sharegpt",
    "max_concurrency": 64,
    "request_rate": "inf",
    "dataset_path": "${DATASET_PATH}"
  },
  {
    "num_prompts": 500,
    "num_warmups": 10,
    "burstiness": 1.0,
    "_benchmark_name": "sharegpt_单并发-128",
    "dataset_name": "sharegpt",
    "max_concurrency": 128,
    "request_rate": "inf",
    "dataset_path": "${DATASET_PATH}"
  },
  {
    "num_prompts": 500,
    "num_warmups": 10,
    "burstiness": 1.0,
    "_benchmark_name": "sharegpt_单并发-256",
    "dataset_name": "sharegpt",
    "max_concurrency": 256,
    "request_rate": "inf",
    "dataset_path": "${DATASET_PATH}"
  }
]
EOF

# ================== 运行 sweep ==================
SERVE_CMD="vllm serve ${MODEL_PATH} \
  --port ${PORT} \
  --max-model-len 8192 \
  --max-num-batched-tokens 16384 \
  --block-size 16 \
  --kv-cache-dtype auto \
  --disable-log-stats"

BENCH_CMD="vllm bench serve \
  --backend vllm \
  --host 127.0.0.1 \
  --port ${PORT} \
  --num-prompts 500 \
  --num-warmups 10"

vllm bench sweep serve \
  --serve-cmd "${SERVE_CMD}" \
  --bench-cmd "${BENCH_CMD}" \
  --serve-params ${PARAMS_DIR}/serve_params.json \
  --bench-params ${PARAMS_DIR}/bench_params.json \
  --output-dir ${OUTPUT_DIR} \
  --experiment-name ${EXPERIMENT_NAME} \
  --num-runs 1
