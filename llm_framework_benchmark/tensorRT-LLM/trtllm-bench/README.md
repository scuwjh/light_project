# TensorRT-LLM Quick Start Guide

This guide helps you quickly get started with TensorRT-LLM for deploying and running large language models.

## Prerequisites

- NVIDIA GPU with appropriate drivers
- Docker installed
- NVIDIA Container Toolkit installed

## 1. Launch Docker Container

Start the TensorRT-LLM container with all required dependencies:

```bash
docker run --rm -it --ipc host --gpus all --ulimit memlock=-1 --ulimit stack=67108864 -p 8000:8000 nvcr.io/nvidia/tensorrt-llm/release:x.y.z
```

Replace `x.y.z` with the desired version (e.g., `1.1.0`).

## 2. Deploy Online Serving with trtllm-serve

### Basic Deployment

Start an OpenAI-compatible server with a model:

```bash
trtllm-serve "Qwen/Qwen2.5-7B-Instruct"
```

### Deploy Pre-Quantized Models

For better performance with FP8 quantization (ensure your GPU supports it):

```bash
trtllm-serve "nvidia/Qwen3-8B-FP8"
```

Browse more [optimized models on HuggingFace](https://huggingface.co/collections/nvidia/inference-optimized-checkpoints-with-model-optimizer).

### Accessing the Server

If running inside Docker:
1. **Option 1**: Expose port 8000 (already done with `-p 8000:8000`)
2. **Option 2**: Attach to the running container:
   ```bash
   docker exec -it <container_id> bash
   ```

## 3. Send API Requests

Once the server is running, test it with curl:

```bash
curl -X POST http://localhost:8000/v1/completions \
    -H "Content-Type: application/json" \
    -H "Accept: application/json" \
    -d '{
        "model": "Qwen/Qwen2.5-7B-Instruct",
        "messages":[{"role": "system", "content": "You are a helpful assistant."},
                    {"role": "user", "content": "Where is New York? Tell me in a single sentence."}],
        "max_tokens": 32,
        "temperature": 1.0
    }'
```

Expected output:
```json
{
  "id": "chatcmpl-ef648e7489c040679d87ed12db5d3214",
  "object": "chat.completion",
  "created": 1741966075,
  "model": "Qwen/Qwen2.5-7B-Instruct",
  "choices": [
    {
      "index": 0,
      "message": {
        "role": "assistant",
        "content": "New York is a city in the northeastern United States, located on the eastern coast of the state of New York.",
        "tool_calls": []
      },
      "logprobs": null,
      "finish_reason": "stop",
      "stop_reason": null
    }
  ],
  "usage": {
    "prompt_tokens": 43,
    "total_tokens": 69,
    "completion_tokens": 26
  }
}
```

## 4. Run Offline Inference with LLM API

Use the Python LLM API for direct inference without a server. See [llm_api_example.py](llm_api_example.py) for a complete example.

---

# TensorRT-LLM Benchmarking Suite

A comprehensive benchmarking framework for TensorRT-LLM server, inspired by vLLM's server_benchmarks architecture.

## Overview

This benchmarking suite provides tools to test and measure the performance of TensorRT-LLM servers under various configurations and workloads.

## Features

- **Multiple Benchmark Types**: Test different parameters (max_tokens, concurrency, temperature)
- **Concurrent Request Testing**: Simulate real-world concurrent user scenarios
- **Comprehensive Metrics**: Latency (avg, p50, p90, p99), throughput, time-to-first-token (TTFT)
- **Automated Testing**: Master script to run all benchmarks sequentially
- **JSON Output**: Structured results for easy analysis and visualization

## Quick Start

### Option 1: Automated Full Benchmark Suite

Run all benchmarks automatically (server will be restarted for each configuration):

```bash
# This will test multiple configurations automatically
./run_benchmarks.sh --model "Qwen/Qwen2.5-7B-Instruct" --output-dir ./results
```

### Option 2: Manual Single Configuration Testing

For testing individual configurations, you need to:
1. Start the TensorRT-LLM server with specific parameters
2. Run the corresponding benchmark script

**Important**: Most parameters (tp-size, max-batch-size, kv-cache-fraction) require **restarting the server** with new configuration.

#### Example: Testing Default Configuration

```bash
# 1. Start server
sudo docker run --rm -d \
    --name trtllm-server \
    --ipc host \
    --gpus all \
    --ulimit memlock=-1 \
    --ulimit stack=67108864 \
    -p 8000:8000 \
    -v /data/$(whoami)/hf_cache:/root/.cache \
    -e HF_ENDPOINT=https://hf-mirror.com \
    nvcr.io/nvidia/tensorrt-llm/release:1.1.0 \
    trtllm-serve "Qwen/Qwen2.5-7B-Instruct" --host 0.0.0.0

# 2. Wait for server to be ready (check health endpoint)
curl http://localhost:8000/health

# 3. Run benchmark
python3 scripts/default_server.py \
    --host localhost \
    --port 8000 \
    --model "Qwen/Qwen2.5-7B-Instruct" \
    --output-dir ./results

# 4. Stop server
docker stop trtllm-server
```

#### Example: Testing Different Tensor Parallel Sizes

```bash
# Test TP=1
docker run --rm -d --name trtllm-server ... \
    trtllm-serve "Qwen/Qwen2.5-7B-Instruct" --host 0.0.0.0 --tp-size 1
python3 scripts/tensor_parallel_size_server.py \
    --host localhost --port 8000 --model "Qwen/Qwen2.5-7B-Instruct" --tp-size 1
docker stop trtllm-server

# Test TP=2 (requires restarting server)
docker run --rm -d --name trtllm-server ... \
    trtllm-serve "Qwen/Qwen2.5-7B-Instruct" --host 0.0.0.0 --tp-size 2
python3 scripts/tensor_parallel_size_server.py \
    --host localhost --port 8000 --model "Qwen/Qwen2.5-7B-Instruct" --tp-size 2
docker stop trtllm-server
```

## Available Benchmarks

**⚠️ Important**: All benchmarks require **restarting the server** with the corresponding configuration parameters before running each test.

### 1. Default Server Benchmark (`default_server.py`)
Establishes baseline performance metrics with default TensorRT-LLM settings.

**Server command:**
```bash
trtllm-serve "Qwen/Qwen2.5-7B-Instruct" --host 0.0.0.0 --port 8000
```

**Benchmark command:**
```bash
python scripts/default_server.py \
  --host localhost \
  --port 8000 \
  --model "Qwen/Qwen2.5-7B-Instruct" \
  --output-dir ./results
```

### 2. Tensor Parallel Size Benchmark (`tensor_parallel_size_server.py`)
Tests different tensor parallelism configurations (model splitting across GPUs).

**⚠️ Requires server restart for each TP size**

**Server command:**
```bash
# For TP=1
trtllm-serve "Qwen/Qwen2.5-7B-Instruct" --host 0.0.0.0 --tp_size 1

# For TP=2 (restart required)
trtllm-serve "Qwen/Qwen2.5-7B-Instruct" --host 0.0.0.0 --tp_size 2
```

**Benchmark command:**
```bash
python scripts/tensor_parallel_size_server.py \
  --host localhost \
  --port 8000 \
  --model "Qwen/Qwen2.5-7B-Instruct" \
  --tp-size 1 \
  --output-dir ./results
```

### 3. Pipeline Parallel Size Benchmark (`pipeline_parallel_size_server.py`)
Tests different pipeline parallelism configurations.

**⚠️ Requires server restart for each PP size**

**Server command:**
```bash
# For PP=1
trtllm-serve "Qwen/Qwen2.5-7B-Instruct" --host 0.0.0.0 --pp_size 1

# For PP=2 (restart required)
trtllm-serve "Qwen/Qwen2.5-7B-Instruct" --host 0.0.0.0 --pp_size 2
```

**Benchmark command:**
```bash
python scripts/pipeline_parallel_size_server.py \
  --host localhost \
  --port 8000 \
  --model "Qwen/Qwen2.5-7B-Instruct" \
  --pp-size 2 \
  --output-dir ./results
```

### 4. Max Batch Size Benchmark (`max_batch_size_server.py`)
Tests different maximum batch sizes to find optimal throughput/latency trade-off.

**⚠️ Requires server restart for each batch size**

**Server command:**
```bash
# For batch size 32
trtllm-serve "Qwen/Qwen2.5-7B-Instruct" --host 0.0.0.0 --max_batch_size 32

# For batch size 64 (restart required)
trtllm-serve "Qwen/Qwen2.5-7B-Instruct" --host 0.0.0.0 --max_batch_size 64
```

**Benchmark command:**
```bash
python scripts/max_batch_size_server.py \
  --host localhost \
  --port 8000 \
  --model "Qwen/Qwen2.5-7B-Instruct" \
  --max-batch-size 32 \
  --output-dir ./results
```

### 5. Max Beam Width Benchmark (`max_beam_width_server.py`)
Tests different beam search widths.

**⚠️ Requires server restart for each beam width**

**Server command:**
```bash
# For beam width 1
trtllm-serve "Qwen/Qwen2.5-7B-Instruct" --host 0.0.0.0 --max_beam_width 1

# For beam width 4 (restart required)
trtllm-serve "Qwen/Qwen2.5-7B-Instruct" --host 0.0.0.0 --max_beam_width 4
```

**Benchmark command:**
```bash
python scripts/max_beam_width_server.py \
  --host localhost \
  --port 8000 \
  --model "Qwen/Qwen2.5-7B-Instruct" \
  --max-beam-width 4 \
  --output-dir ./results
```

### 6. Max Num Tokens Benchmark (`max_num_tokens_server.py`)
Tests different maximum token limits.

**⚠️ Requires server restart for each token limit**

**Server command:**
```bash
# For max tokens 2048
trtllm-serve "Qwen/Qwen2.5-7B-Instruct" --host 0.0.0.0 --max_num_tokens 2048

# For max tokens 4096 (restart required)
trtllm-serve "Qwen/Qwen2.5-7B-Instruct" --host 0.0.0.0 --max_num_tokens 4096
```

**Benchmark command:**
```bash
python scripts/max_num_tokens_server.py \
  --host localhost \
  --port 8000 \
  --model "Qwen/Qwen2.5-7B-Instruct" \
  --max-num-tokens 2048 \
  --output-dir ./results
```

### 7. Max Seq Len Benchmark (`max_seq_len_server.py`)
Tests different maximum sequence lengths.

**⚠️ Requires server restart for each sequence length**

**Server command:**
```bash
# For max seq len 4096
trtllm-serve "Qwen/Qwen2.5-7B-Instruct" --host 0.0.0.0 --max_seq_len 4096

# For max seq len 8192 (restart required)
trtllm-serve "Qwen/Qwen2.5-7B-Instruct" --host 0.0.0.0 --max_seq_len 8192
```

**Benchmark command:**
```bash
python scripts/max_seq_len_server.py \
  --host localhost \
  --port 8000 \
  --model "Qwen/Qwen2.5-7B-Instruct" \
  --max-seq-len 4096 \
  --output-dir ./results
```

### 8. KV Cache Configuration Benchmark (`kv_cache_config_server.py`)
Tests different KV cache memory allocation strategies.

**⚠️ Requires server restart for each KV cache configuration**

**Server command:**
```bash
# For KV cache fraction 0.9
trtllm-serve "Qwen/Qwen2.5-7B-Instruct" \
  --host 0.0.0.0 \
  --kv_cache_free_gpu_memory_fraction 0.9
```

**Benchmark command:**
```bash
python scripts/kv_cache_config_server.py \
  --host localhost \
  --port 8000 \
  --model "Qwen/Qwen2.5-7B-Instruct" \
  --kv-cache-fraction 0.9 \
  --output-dir ./results
```

## Helper Scripts

### `run_benchmarks.sh` - Automated Full Suite

Automatically runs all benchmarks with different server configurations. The script will:
- Start/stop the server for each configuration
- Run all benchmark types
- Save results to the specified output directory

```bash
./run_benchmarks.sh \
  --model "Qwen/Qwen2.5-7B-Instruct" \
  --output-dir ./results \
  --content-length "32,64,128,256" \
  --concurrency "1,4,8,16" \
  --num-iters 10
```

## Common Parameters

All scripts support these common parameters:

- `--host`: Server hostname (default: localhost)
- `--port`: Server port (default: 8000)
- `--model`: Model name to use in API requests
- `--content-length`: Comma-separated token lengths (default: "32,64,128,256,512,1024")
- `--concurrency`: Comma-separated concurrency levels (default: "1,4,8,16,32,64")
- `--num-iters`: Number of benchmark iterations (default: 10)
- `--num-warmup`: Number of warmup iterations (default: 3)
- `--vocab-size`: Vocabulary size for random prompts (default: 10000)
- `--output-dir`: Directory to save results (default: ./results)

## Output Format

Results are saved in JSON format under subdirectories named by configuration:
```
results/
  I32_M32_C1/
    default_server.json
    tensor_parallel_size_server.json
    ...
  I64_M64_C4/
    ...
```

Each JSON file contains:
- `metadata`: Test configuration details
- `results`: Array of benchmark results with metrics

## Metrics Explained

- **avg_latency**: Average latency in seconds
- **p50_latency**, **p90_latency**, **p99_latency**: Percentile latencies
- **throughput**: Tokens generated per second
- **time_to_first_token (TTFT)**: Average time to first token (important for streaming)
- **error_count**: Number of failed requests

## TensorRT-LLM Server Parameters Reference

Key parameters from [trtllm-serve documentation](https://nvidia.github.io/TensorRT-LLM/1.1.0rc5/commands/trtllm-serve/trtllm-serve.html):

- `--tp_size`: Tensor parallel size (number of GPUs for model parallelism)
- `--pp_size`: Pipeline parallel size
- `--max_batch_size`: Maximum batch size for inference
- `--max_beam_width`: Maximum beam width for beam search
- `--max_num_tokens`: Maximum number of tokens in a batch
- `--max_seq_len`: Maximum sequence length
- `--kv_cache_free_gpu_memory_fraction`: Fraction of free GPU memory for KV cache (0.0-1.0)

## Comparison with vLLM

These scripts mirror the vLLM benchmark structure in `vllm/server_benchmarks/scripts/` for easy comparison:

| TensorRT-LLM Script | vLLM Equivalent | Parameter Tested |
|---------------------|-----------------|------------------|
| `default_server.py` | `default_server.py` | Baseline |
| `tensor_parallel_size_server.py` | `tensor_parallel_size_server.py` | `--tp_size` vs `--tensor-parallel-size` |
| `pipeline_parallel_size_server.py` | N/A | `--pp_size` |
| `max_batch_size_server.py` | `max_num_seqs_server.py` | `--max_batch_size` vs `--max-num-seqs` |
| `max_beam_width_server.py` | N/A | `--max_beam_width` |
| `max_num_tokens_server.py` | N/A | `--max_num_tokens` |
| `max_seq_len_server.py` | N/A | `--max_seq_len` |
| `kv_cache_config_server.py` | `gpu_memory_utilization_server.py` | `--kv_cache_free_gpu_memory_fraction` vs `--gpu-memory-utilization` |

## Requirements

```bash
pip install aiohttp numpy
```

## Files

- `scripts/`: Benchmark scripts directory
  - `base_server_benchmark.py`: Core benchmarking utilities
  - `default_server.py`: Default configuration benchmark
  - `tensor_parallel_size_server.py`: Tensor parallel size benchmark
  - `pipeline_parallel_size_server.py`: Pipeline parallel size benchmark
  - `max_batch_size_server.py`: Max batch size benchmark
  - `max_beam_width_server.py`: Max beam width benchmark
  - `max_num_tokens_server.py`: Max num tokens benchmark
  - `max_seq_len_server.py`: Max sequence length benchmark
  - `kv_cache_config_server.py`: KV cache configuration benchmark
- `run_benchmarks.sh`: Automated full benchmark suite

## Resources

- [TensorRT-LLM Documentation](https://nvidia.github.io/TensorRT-LLM/)
- [NGC Container Catalog](https://catalog.ngc.nvidia.com/orgs/nvidia/teams/tensorrt-llm/containers/release)
- [Optimized Models Collection](https://huggingface.co/collections/nvidia/inference-optimized-checkpoints-with-model-optimizer)
