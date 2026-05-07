#!/bin/bash
# Master script to run all server-based vLLM benchmarks
# Usage: ./run_all_server_benchmarks.sh
#
# Each benchmark script independently manages its own vLLM server lifecycle.
# No external server setup required.

# Continue on errors (don't exit immediately)
set +e

# Use Hugging Face mirror for model downloads
export HF_ENDPOINT=https://hf-mirror.com

# Default values
PORT=8000

# Models to benchmark
declare -a MODELS=(
    "Qwen/Qwen2.5-7B-Instruct"
    # "Qwen/Qwen2.5-1.5B-Instruct"
    # "Qwen/Qwen2.5-14B-Instruct"
    # "deepseek-ai/deepseek-llm-7b-chat"
)

# Parse command line arguments
while [[ $# -gt 0 ]]; do
    case $1 in
        --port|-p)
            PORT="$2"
            shift 2
            ;;
        *)
            echo "Unknown option: $1"
            exit 1
            ;;
    esac
done

echo "=========================================="
echo "vLLM Server Benchmark Suite"
echo "=========================================="
echo "Models to test: ${#MODELS[@]}"
for model in "${MODELS[@]}"; do
    echo "  - $model"
done
echo "Port: $PORT"
echo ""

# Common arguments
NUM_ITERS=10
NUM_WARMUP=3

echo "Configuration:"
echo "  Iterations: $NUM_ITERS"
echo "  Warmup: $NUM_WARMUP"
echo ""

# Array of benchmarks to run
declare -a BENCHMARKS=(
    "max_num_seqs_server.py:Max Num Seqs"
    "tensor_parallel_size_server.py:Tensor Parallel Size"
    "gpu_memory_utilization_server.py:GPU Memory Utilization"
    "max_num_batched_tokens_server.py:Max Num Batched Tokens"
    "block_size_server.py:Block Size"
    "dtype_server.py:Data Type"
    "chunked_prefill_server.py:Chunked Prefill"
    "prefix_caching_length_server.py:Prefix Caching Length"
    "prefix_caching_server.py:Prefix Caching"
    "cpu_offload_gb_server.py:CPU Offload with GB"
    "load_format_server.py:Model Load Format"
    "max_model_len_server.py:Max Model Length"
    "pipeline_parallel_size_server.py:Pipeline Parallel Size"
    "swap_space_server.py:Swap Space Size"
    "stream_interval_server.py:Stream Interval"
    "scheduling_policy_server.py:Schedule Policy"
    "enforce_eager_server.py:Enforce Eager Execution"
    # "default_server.py:Default Configuration"
)

TOTAL_BENCHMARKS=${#BENCHMARKS[@]}
TOTAL_MODELS=${#MODELS[@]}
TOTAL_RUNS=$((TOTAL_MODELS * TOTAL_BENCHMARKS))
CURRENT=0

# Create logs directory
LOGS_DIR="./logs"
mkdir -p "$LOGS_DIR"
ERROR_LOG="$LOGS_DIR/errors_$(date +%Y%m%d_%H%M%S).log"
FAILED_BENCHMARKS="$LOGS_DIR/failed_benchmarks_$(date +%Y%m%d_%H%M%S).txt"

echo "Error log: $ERROR_LOG"
echo "Failed benchmarks list: $FAILED_BENCHMARKS"
echo ""

echo "=========================================="
echo "Benchmark Summary"
echo "=========================================="
echo "Total combinations to run: $TOTAL_RUNS"
echo "  Models: $TOTAL_MODELS"
echo "  Benchmarks: $TOTAL_BENCHMARKS"
echo "  Input lengths & concurrency levels: handled internally by each benchmark"
echo ""

# Loop through each model first
for MODEL in "${MODELS[@]}"; do
    MODEL_NAME=${MODEL##*/}  # Extract model name after the last /

    echo ""
    echo "=========================================="
    echo "Starting benchmarks for model: $MODEL"
    echo "=========================================="
    echo ""

    for benchmark in "${BENCHMARKS[@]}"; do
        IFS=':' read -r script name <<< "$benchmark"
        CURRENT=$((CURRENT + 1))

        echo ""
        echo "=========================================="
        echo "[$CURRENT/$TOTAL_RUNS] Running: $name"
        echo "Model: $MODEL"
        echo "=========================================="
        echo ""

        # Create output directory for this model
        OUTPUT_DIR="./results/${MODEL_NAME}"
        mkdir -p "$OUTPUT_DIR"

        # Create log file for this benchmark
        BENCHMARK_LOG="$LOGS_DIR/${MODEL_NAME}_${name// /_}_$(date +%Y%m%d_%H%M%S).log"

        # Run benchmark (INPUT_LEN and CONCURRENCY loops handled internally)
        if python3 -m "scripts.$(basename "$script" .py)" \
            --model "$MODEL" \
            --port "$PORT" \
            --num-iters "$NUM_ITERS" \
            --num-warmup "$NUM_WARMUP" \
            --output-dir "$OUTPUT_DIR" \
            2>&1 | tee "$BENCHMARK_LOG"; then
            echo "✓ Success"
        else
            EXIT_CODE=$?
            echo "✗ FAILED with exit code: $EXIT_CODE"
            echo "Continuing with next benchmark..."

            # Log to error file
            {
                echo "=========================================="
                echo "FAILED: $name"
                echo "Time: $(date '+%Y-%m-%d %H:%M:%S')"
                echo "Model: $MODEL"
                echo "Exit Code: $EXIT_CODE"
                echo "Log file: $BENCHMARK_LOG"
                echo "=========================================="
                echo ""
            } >> "$ERROR_LOG"

            # Add to failed benchmarks list
            echo "$name | $MODEL | Exit:$EXIT_CODE" >> "$FAILED_BENCHMARKS"
        fi

        echo ""
        echo "Completed: $name (Model: $MODEL)"
        echo ""

        # Add a delay between benchmarks to ensure cleanup
        sleep 10
    done

    echo ""
    echo "=========================================="
    echo "Completed all benchmarks for model: $MODEL"
    echo "=========================================="
    echo ""
done

echo ""
echo "=========================================="
echo "All benchmarks completed for all models!"
echo "=========================================="
echo ""

# Show summary of failures
if [ -f "$FAILED_BENCHMARKS" ] && [ -s "$FAILED_BENCHMARKS" ]; then
    FAILED_COUNT=$(wc -l < "$FAILED_BENCHMARKS")
    echo "⚠️  WARNING: $FAILED_COUNT benchmark(s) failed"
    echo ""
    echo "Failed benchmarks:"
    cat "$FAILED_BENCHMARKS"
    echo ""
    echo "Detailed error log: $ERROR_LOG"
    echo ""
else
    echo "✓ All benchmarks completed successfully!"
    echo ""
fi

echo "To analyze results for a specific model, run:"
echo "  python3 ./analyze_benchmark_results.py --output-dir ./analysis_results/MODEL_NAME_O{INPUT_LEN}_I{INPUT_LEN}_C{CONCURRENCY}"
echo ""
