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
MAX_MODEL_LEN=8192

# Source data files
FILE_WS101="../../prod_json/sft.f2k.chai_api.s50w_nischay.70w.v1.4.2.s12.6.ask.03.e.25.violence.r1.bsl_chosen.lr1e-6.e1.wr0.1.dpo.jsonl.ws101"
FILE_WS11="../../prod_json/sft.f2k.chai_api.s50w_nischay.70w.v1.4.2.s12.6.ask.03.e.25.violence.r1.bsl_chosen.lr1e-6.e1.wr0.1.dpo.jsonl.ws11"

# Format: "label:ws11_parts:ws101_parts"
declare -a MIX_RATIOS=(
    "ratio_10to1:10:1"
    "ratio_6to1:6:1"
    "ratio_2to1:2:1"
)

# Temp dir for mixed files
MIXED_DIR="/tmp/vllm_bench_mixed"
mkdir -p "$MIXED_DIR"

# Function: generate mixed JSONL by interleaving lines at given ratio
# Usage: make_mixed_file <output_file> <ws11_parts> <ws101_parts>
make_mixed_file() {
    local out="$1"
    local n11="$2"
    local n101="$3"
    echo "  Mixing ws11:ws101 = ${n11}:${n101} -> $out"
    python3 - "$FILE_WS11" "$FILE_WS101" "$n11" "$n101" "$out" <<'PYEOF'
import sys, random
random.seed(42)
f11, f101, n11, n101, out = sys.argv[1], sys.argv[2], int(sys.argv[3]), int(sys.argv[4]), sys.argv[5]
# Reservoir sampling: keep at most MAX_LINES lines total to cap memory/disk
MAX_LINES = 70000
total_parts = n11 + n101
# Target counts proportional to ratio, capped at MAX_LINES total
target11  = MAX_LINES * n11  // total_parts
target101 = MAX_LINES * n101 // total_parts

def sample_file(path, k):
    """Reservoir sample k lines from file without loading all into memory."""
    reservoir = []
    with open(path) as f:
        for i, line in enumerate(f):
            if not line.strip():
                continue
            if len(reservoir) < k:
                reservoir.append(line)
            else:
                j = random.randint(0, i)
                if j < k:
                    reservoir[j] = line
    return reservoir

lines11  = sample_file(f11,  target11)
lines101 = sample_file(f101, target101)
mixed = lines11 + lines101
random.shuffle(mixed)
with open(out, 'w') as f:
    f.writelines(mixed)
print(f"  Written {len(mixed)} lines (ws11={len(lines11)}, ws101={len(lines101)}) to {out}")
PYEOF
}

PROMPTS_DIR=""  # will be set per ratio loop

# Models to benchmark
declare -a MODELS=(
    "lakeAGI/fsft.f2k.chaiapi_pref_v1.3.1.e1.dpo.pref.s180.v1.3.1.e1.pk32_175.s12.8.r3.r32.e1"
    # "Qwen/Qwen2.5-7B-Instruct"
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

echo "=========================================="
echo "vLLM Server Benchmark Suite"
echo "=========================================="
echo "Models to test: ${#MODELS[@]}"
for model in "${MODELS[@]}"; do
    echo "  - $model"
done
echo "Port: $PORT"
echo "Max model len: ${MAX_MODEL_LEN:-<not set, using model default>}"
echo "Mix ratios (ws11:ws101): 10:1, 6:1, 2:1"
echo ""

# Common arguments
NUM_ITERS=3600

echo "Configuration:"
echo "  Iterations: $NUM_ITERS"
echo ""

# Array of benchmarks to run
declare -a BENCHMARKS=(
    "prod_test_new_server.py:Prod Test New Server"
    "prod_test_old_server.py:Prod Test Old Server"
    "prefix_caching_server.py:Prefix Caching"
    "tensor_parallel_size_server.py:Tensor Parallel Size"
    "pipeline_parallel_size_server.py:Pipeline Parallel Size"
    "chunked_prefill_server.py:Chunked Prefill"
    # "default_server.py:Default Configuration"
    # "gpu_memory_utilization_server.py:GPU Memory Utilization"
    # "max_num_batched_tokens_server.py:Max Num Batched Tokens"
    # "block_size_server.py:Block Size"
    # "dtype_server.py:Data Type"
    # "max_num_seqs_server.py:Max Num Seqs"
    # "load_format_server.py:Model Load Format"
    # "max_model_len_server.py:Max Model Length"
    # "swap_space_server.py:Swap Space Size"
    # "stream_interval_server.py:Stream Interval"
    # "scheduling_policy_server.py:Schedule Policy"
    # "enforce_eager_server.py:Enforce Eager Execution"
    # "cpu_offload_gb_server.py:CPU Offload with GB"
    # flash_attention_version_server.py:"Flash Attention Version"
)

TOTAL_BENCHMARKS=${#BENCHMARKS[@]}
TOTAL_MODELS=${#MODELS[@]}
TOTAL_RATIOS=${#MIX_RATIOS[@]}
TOTAL_RUNS=$((TOTAL_MODELS * TOTAL_BENCHMARKS * TOTAL_RATIOS))
CURRENT=0

# Create logs directory
LOGS_DIR="./logs"
mkdir -p "$LOGS_DIR"
ERROR_LOG="$LOGS_DIR/errors_$(date +%Y%m%d_%H%M%S).log"
FAILED_BENCHMARKS="$LOGS_DIR/failed_benchmarks_$(date +%Y%m%d_%H%M%S).txt"

echo "Error log: $ERROR_LOG"
echo "Failed benchmarks list: $FAILED_BENCHMARKS"
echo ""

# Validate source files exist
if [ ! -f "$FILE_WS101" ]; then
    echo "ERROR: ws101 file not found: $FILE_WS101"
    exit 1
fi
if [ ! -f "$FILE_WS11" ]; then
    echo "ERROR: ws11 file not found: $FILE_WS11"
    exit 1
fi

echo "=========================================="
echo "Benchmark Summary"
echo "=========================================="
echo "Total combinations to run: $TOTAL_RUNS"
echo "  Models: $TOTAL_MODELS"
echo "  Benchmarks: $TOTAL_BENCHMARKS"
echo "  Mix ratios: $TOTAL_RATIOS (ws11:ws101 = 10:1, 6:1, 2:1)"
echo "  Input lengths & concurrency levels: handled internally by each benchmark"
echo ""

# Loop through each mix ratio
for ratio_entry in "${MIX_RATIOS[@]}"; do
    IFS=':' read -r ratio_label n11 n101 <<< "$ratio_entry"
    MIXED_FILE="$MIXED_DIR/${ratio_label}.jsonl"

    echo ""
    echo "=========================================="
    echo "Preparing mixed data: ws11:ws101 = ${n11}:${n101} ($ratio_label)"
    echo "=========================================="
    make_mixed_file "$MIXED_FILE" "$n11" "$n101"
    PROMPTS_DIR="$MIXED_FILE"

    # Loop through each model
    for MODEL in "${MODELS[@]}"; do
        MODEL_NAME=${MODEL##*/}

        echo ""
        echo "=========================================="
        echo "Starting benchmarks for model: $MODEL  [$ratio_label]"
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

            # Create output directory for this model + ratio
            OUTPUT_DIR="./results/${MODEL_NAME}/${ratio_label}"
            mkdir -p "$OUTPUT_DIR"

            # Create log file for this benchmark
            BENCHMARK_LOG="$LOGS_DIR/${MODEL_NAME}_${ratio_label}_${name// /_}_$(date +%Y%m%d_%H%M%S).log"

            # Run benchmark (INPUT_LEN and CONCURRENCY loops handled internally)
            MAX_MODEL_LEN_ARG=""
            if [ -n "$MAX_MODEL_LEN" ]; then
                MAX_MODEL_LEN_ARG="--max-model-len $MAX_MODEL_LEN"
            fi
            if python3 -m "scripts.$(basename "$script" .py)" \
                --model "$MODEL" \
                --port "$PORT" \
                --prompts-dir "$PROMPTS_DIR" \
                --num-iters "$NUM_ITERS" \
                --output-dir "$OUTPUT_DIR" \
                $MAX_MODEL_LEN_ARG \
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
            echo "Completed: $name (Model: $MODEL, Ratio: $ratio_label)"
            echo ""

            # Add a delay between benchmarks to ensure cleanup
            sleep 10
        done

        echo ""
        echo "=========================================="
        echo "Completed all benchmarks for model: $MODEL [$ratio_label]"
        echo "=========================================="
        echo ""
    done  # end model loop

    # Clean up mixed file for this ratio
    rm -f "$MIXED_FILE"
    echo "Cleaned up: $MIXED_FILE"

done  # end ratio loop

echo ""
echo "=========================================="
echo "All benchmarks completed for all models and ratios!"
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
