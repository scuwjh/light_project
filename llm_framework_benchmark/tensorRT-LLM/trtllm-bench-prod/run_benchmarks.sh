#!/bin/bash
# TensorRT-LLM Benchmark Runner
# This script automates running benchmarks with different server configurations

# Don't exit on error - we want to continue testing even if one configuration fails
set +e

# Get the directory where this script is located
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

# Use the Python from the current environment
PYTHON_CMD="${PYTHON_CMD:-/data/$(whoami)/miniconda3/envs/llm_framework_benchmark/bin/python3}"

# Models to test
declare -a MODELS=(
    "lakeAGI/fsft.f2k.chaiapi_pref_v1.3.1.e1.dpo.pref.s180.v1.3.1.e1.pk32_175.s12.8.r3.r32.e1"
    # "Qwen/Qwen2.5-7B-Instruct"
    # "Qwen/Qwen2.5-1.5B-Instruct"
    # "Qwen/Qwen2.5-14B-Instruct"
    # "deepseek-ai/deepseek-llm-7b-chat"
)

# Default values
HOST="0.0.0.0"
PORT=8000
DOCKER_IMAGE="nvcr.io/nvidia/tensorrt-llm/release:1.1.0"
HF_CACHE="/data/$(whoami)/hf_cache"
OUTPUT_DIR="./results"
PROMPTS_DIR="../../prod_json/sft.f2k.chai_api.s50w_nischay.70w.v1.4.2.s12.6.ask.03.e.25.violence.r1.bsl_chosen.lr1e-6.e1.wr0.1.dpo.jsonl.ws101"
CONCURRENCY="1,4,8,16,32,64"
NUM_ITERS=1280
MAX_MODEL_LEN=8196

# Parse arguments
while [[ $# -gt 0 ]]; do
    case $1 in
        --output-dir)
            OUTPUT_DIR="$2"
            shift 2
            ;;
        --prompts-dir)
            PROMPTS_DIR="$2"
            shift 2
            ;;
        --concurrency)
            CONCURRENCY="$2"
            shift 2
            ;;
        --num-iters)
            NUM_ITERS="$2"
            shift 2
            ;;
        --max-model-len|-m)
            MAX_MODEL_LEN="$2"
            shift 2
            ;;
        *)
            echo "Unknown option: $1"
            exit 1
            ;;
    esac
done

if [[ -z "$PROMPTS_DIR" ]]; then
    echo "ERROR: --prompts-dir is required (path to JSONL prompts file)"
    exit 1
fi

echo "=========================================="
echo "TensorRT-LLM Benchmark Suite"
echo "=========================================="
echo "Models: ${MODELS[@]}"
echo "Output Directory: $OUTPUT_DIR"
echo "Prompts: $PROMPTS_DIR"
echo "Concurrency Levels: $CONCURRENCY"
echo "Iterations: $NUM_ITERS"
echo "Max model len: ${MAX_MODEL_LEN:-<not set, using model default>}"
echo ""

# Function to stop any running TensorRT-LLM containers
stop_containers() {
    echo "Stopping any running TensorRT-LLM containers..."

    # Stop container by name if it exists
    if docker ps -a --format '{{.Names}}' | grep -q '^trtllm-bench-server$'; then
        echo "Stopping and removing container: trtllm-bench-server"
        docker stop trtllm-bench-server 2>/dev/null || true
        docker rm trtllm-bench-server 2>/dev/null || true
    fi

    # Also stop any containers using the same image (backup cleanup)
    docker ps -q --filter ancestor=$DOCKER_IMAGE | xargs -r docker stop 2>/dev/null || true

    sleep 5
}

# Function to start TensorRT-LLM server
start_server() {
    local model="$1"
    local extra_args="$2"
    local config_name="$3"

    echo ""
    echo "=========================================="
    echo "Starting server: $config_name"
    echo "Model: $model"
    echo "Extra args: $extra_args"
    echo "=========================================="

    stop_containers

    # Start server in background
    MAX_MODEL_LEN_ARG=""
    if [ -n "$MAX_MODEL_LEN" ]; then
        MAX_MODEL_LEN_ARG="--max_seq_len $MAX_MODEL_LEN"
    fi
    if [[ "$extra_args" != *"--max_batch_size"* ]]; then
        MAX_BATCH_SIZE_ARG="--max_batch_size 32"
    fi
    if ! docker run -d \
        --name trtllm-bench-server \
        --ipc host \
        --gpus all \
        --ulimit memlock=-1 \
        --ulimit stack=67108864 \
        -p $PORT:$PORT \
        -v $HF_CACHE:/root/.cache \
        -e HF_ENDPOINT=https://hf-mirror.com \
        $DOCKER_IMAGE \
        trtllm-serve "$model" --host $HOST --port $PORT $MAX_MODEL_LEN_ARG $MAX_BATCH_SIZE_ARG $extra_args; then
        echo "ERROR: Failed to start Docker container"
        return 1
    fi

    # Wait for server to be ready
    echo "Waiting for server to be ready..."
    max_wait=100
    elapsed=0
    while [ $elapsed -lt $max_wait ]; do
        if curl -s http://localhost:$PORT/health > /dev/null 2>&1; then
            echo "Server is ready!"
            sleep 5  # Extra wait for stability
            return 0
        fi
        sleep 5
        elapsed=$((elapsed + 5))
        echo "Waiting... ($elapsed/$max_wait seconds)"
    done

    echo "ERROR: Server failed to start within $max_wait seconds"
    docker logs trtllm-bench-server
    return 1
}

# Function to run benchmark
run_benchmark() {
    local model="$1"
    local script="$2"
    local extra_args="$3"
    local output_dir="$4"

    echo ""
    echo "Running benchmark: $script"
    # Remove .py extension and convert path to module notation
    local module_name=$(echo "$script" | sed 's/\.py$//' | sed 's/\//./g')
    if ! $PYTHON_CMD -m "scripts.$module_name" \
        --host localhost \
        --port $PORT \
        --model "$model" \
        --prompts-dir "$PROMPTS_DIR" \
        --concurrency "$CONCURRENCY" \
        --num-iters $NUM_ITERS \
        --output-dir "$output_dir" \
        $extra_args; then
        echo "ERROR: Benchmark failed for $script"
        return 1
    fi
    return 0
}

# Function to run a test configuration with error handling
run_test_config() {
    local model="$1"
    local extra_args="$2"
    local config_name="$3"
    local script="$4"
    local benchmark_args="$5"
    local output_dir="$6"

    echo ""
    echo "Testing configuration: $config_name"

    if start_server "$model" "$extra_args" "$config_name"; then
        if run_benchmark "$model" "$script" "$benchmark_args" "$output_dir"; then
            echo "✓ Configuration $config_name completed successfully"
        else
            echo "✗ Benchmark failed for configuration: $config_name"
            echo "Continuing with next test..."
        fi
    else
        echo "✗ Server failed to start for configuration: $config_name"
        echo "Continuing with next test..."
    fi

    stop_containers
}

# Create output directory
mkdir -p "$OUTPUT_DIR"

echo ""
echo "=========================================="
echo "Test Plan"
echo "=========================================="
echo "Models: ${MODELS[@]}"
echo "1. Default configuration"
echo "2. Tensor Parallel Size: 1, 2"
echo "3. Pipeline Parallel Size: 1, 2"
echo "4. Max Batch Size: 8, 16, 32, 64"
echo "5. Max Beam Width: 1, 4"
echo "6. Max Num Tokens: 1024, 2048, 4096"
echo "7. Max Seq Len: 2048, 4096, 8192"
echo "8. KV Cache Fraction: 0.8, 0.9, 0.95"
echo ""
read -p "Press Enter to start, or Ctrl+C to cancel..."

# Loop through each model
for MODEL in "${MODELS[@]}"; do
    echo ""
    echo "######################################"
    echo "# Testing Model: $MODEL"
    echo "######################################"

    # Create model-specific output directory
    MODEL_NAME=$(echo "$MODEL" | sed 's/\//_/g')  # Replace / with _
    MODEL_OUTPUT_DIR="$OUTPUT_DIR/$MODEL_NAME"
    mkdir -p "$MODEL_OUTPUT_DIR"

    echo "Results will be saved to: $MODEL_OUTPUT_DIR"

    # 1. Default configuration
    echo ""
    echo "=========================================="
    echo "Benchmark 1/8: Default Configuration"
    echo "=========================================="
    run_test_config "$MODEL" "" "default" "default_server.py" "" "$MODEL_OUTPUT_DIR"

    # 2. Tensor Parallel Size
    echo ""
    echo "=========================================="
    echo "Benchmark 2/8: Tensor Parallel Size"
    echo "=========================================="
    for tp_size in 1 2; do
        run_test_config "$MODEL" "--tp_size $tp_size" "tp-size-$tp_size" "tensor_parallel_size_server.py" "--tp-size $tp_size" "$MODEL_OUTPUT_DIR"
    done

    # 3. Pipeline Parallel Size
    echo ""
    echo "=========================================="
    echo "Benchmark 3/8: Pipeline Parallel Size"
    echo "=========================================="
    for pp_size in 1 2; do
        run_test_config "$MODEL" "--pp_size $pp_size" "pp-size-$pp_size" "pipeline_parallel_size_server.py" "--pp-size $pp_size" "$MODEL_OUTPUT_DIR"
    done

    # 4. KV Cache Configuration
    echo ""
    echo "=========================================="
    echo "Benchmark 8/8: KV Cache Configuration"
    echo "=========================================="
    for kv_fraction in 0.8 0.9 0.95; do
        run_test_config "$MODEL" "--kv_cache_free_gpu_memory_fraction $kv_fraction" "kv-cache-$kv_fraction" "kv_cache_config_server.py" "--kv-cache-fraction $kv_fraction" "$MODEL_OUTPUT_DIR"
    done

    # 5. Max Beam Width
    echo ""
    echo "=========================================="
    echo "Benchmark 5/8: Max Beam Width"
    echo "=========================================="
    for beam_width in 1 4; do
        run_test_config "$MODEL" "--max_beam_width $beam_width" "max-beam-width-$beam_width" "max_beam_width_server.py" "--max-beam-width $beam_width" "$MODEL_OUTPUT_DIR"
    done

    # 6. Max Num Tokens
    echo ""
    echo "=========================================="
    echo "Benchmark 6/8: Max Num Tokens"
    echo "=========================================="
    for max_tokens in 1024 2048 4096; do
        run_test_config "$MODEL" "--max_num_tokens $max_tokens" "max-num-tokens-$max_tokens" "max_num_tokens_server.py" "--max-num-tokens $max_tokens" "$MODEL_OUTPUT_DIR"
    done

    # 7. Max Seq Len
    echo ""
    echo "=========================================="
    echo "Benchmark 7/8: Max Seq Len"
    echo "=========================================="
    for seq_len in 2048 4096 8192; do
        run_test_config "$MODEL" "--max_seq_len $seq_len" "max-seq-len-$seq_len" "max_seq_len_server.py" "--max-seq-len $seq_len" "$MODEL_OUTPUT_DIR"
    done

    # 8. Max Batch Size
    echo ""
    echo "=========================================="
    echo "Benchmark 4/8: Max Batch Size"
    echo "=========================================="
    for batch_size in 8 16 32; do
        run_test_config "$MODEL" "--max_batch_size $batch_size" "max-batch-size-$batch_size" "max_batch_size_server.py" "--max-batch-size $batch_size" "$MODEL_OUTPUT_DIR"
    done

    echo ""
    echo "######################################"
    echo "# Completed Model: $MODEL"
    echo "######################################"
done

echo ""
echo "=========================================="
echo "All benchmarks completed!"
echo "=========================================="
echo "Results saved to: $OUTPUT_DIR"
echo ""
echo "To analyze results, run:"
echo "  python3 ../compare_trtllm_vllm.py --trtllm-dir $OUTPUT_DIR"
