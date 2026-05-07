# Multi-Framework Support

This visualization tool now supports multiple LLM inference frameworks.

## Directory Structure

```
bench_viz/public/data/
├── vllm/
│   └── Qwen2.5-7B-Instruct/
│       ├── I32_M32_C1/
│       │   ├── default_server.json
│       │   └── max_num_seqs_server.json
│       └── ...
└── tensorrt-llm/
    └── Qwen2.5-7B-Instruct/
        ├── I32_M32_C1/
        │   ├── default_server.json
        │   ├── max_batch_size_server.json
        │   ├── tensor_parallel_size_server.json
        │   └── ...
        └── ...
```

## Supported Frameworks

### vLLM
Benchmark types:
- Concurrency
- Max Num Seqs
- Max Num Batched Tokens
- GPU Memory Utilization
- Block Size
- Data Type
- Tensor Parallel Size
- Chunked Prefill
- Prefix Caching Length
- Prefix Caching
- CPU Offload (GB)
- Model Load Format
- Max Model Length
- Pipeline Parallel Size
- Swap Space Size
- Stream Interval
- Scheduling Policy
- Enforce Eager Execution

### TensorRT-LLM
Benchmark types:
- Max Batch Size
- Max Num Tokens
- Max Sequence Length
- KV Cache Config
- Tensor Parallel Size
- Pipeline Parallel Size

## Configuration

The `models.json` file structure:

```json
{
  "vllm": {
    "ModelName": ["experiment1", "experiment2", ...]
  },
  "tensorrt-llm": {
    "ModelName": ["experiment1", "experiment2", ...]
  }
}
```

## Key Changes

1. **Data Organization**: Data is now organized by framework first, then by model
2. **Framework Selector**: Added dropdown in header to switch between frameworks
3. **Dynamic Benchmark Types**: Benchmark types are framework-specific
4. **Updated Utils**: All data loading functions now accept framework parameter
5. **Type Safety**: Added framework field to ExperimentInfo interface
