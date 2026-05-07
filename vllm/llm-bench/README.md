# LLM Benchmark Framework

Systematic benchmarking framework for vLLM parameter tuning and TensorRT-LLM comparison.

## Quick Start

```bash
# 1. Install dependencies
pip install -r requirements.txt

# 2. Generate test datasets
python src/dataset_factory.py baseline -o data/datasets/d1_baseline.jsonl
python src/dataset_factory.py sweep -o data/datasets/d2_length_sweep.jsonl
python src/dataset_factory.py roleplay -o data/datasets/d4_roleplay_prefix.jsonl
python src/dataset_factory.py manifest --data-dir data/datasets/

# 3. Edit the benchmark plan
#    Modify configs/benchmark_plan.yaml with your model path, server host, etc.

# 4. Run the full benchmark
python src/orchestrator.py --plan configs/benchmark_plan.yaml

# 5. View results
#    Open dashboard/index.html in a browser
#    Drag & drop results/<plan>/summary.jsonl into the dashboard
```

## Dry Run (preview test matrix without executing)

```bash
python src/orchestrator.py --plan configs/benchmark_plan.yaml --dry-run
```

## Project Structure

```
llm-bench/
├── src/
│   ├── orchestrator.py       # Main control loop
│   ├── server_manager.py     # SSH server lifecycle management
│   ├── gpu_sampler.py        # GPU/system metrics sampler (server-side)
│   ├── dataset_factory.py    # Test dataset generator
│   ├── result_parser.py      # AIPerf + GPU samples → summary
│   └── env_snapshot.py       # Environment info collector
├── dashboard/
│   └── index.html            # Interactive analysis dashboard
├── configs/
│   ├── benchmark_plan.yaml   # Test plan definition
│   └── system_prompts/       # Role-play system prompt files
├── data/datasets/            # Generated test datasets
└── results/                  # Benchmark outputs
```

## Modules

### gpu_sampler.py
Standalone script that runs on the GPU server. Collects nvidia-smi + psutil metrics every second and writes JSONL. Controlled by server_manager via SSH.

```bash
# Manual usage (for testing)
python src/gpu_sampler.py --output /tmp/samples.jsonl --interval 1
# Stop with Ctrl+C or kill -TERM
```

### dataset_factory.py
Generates 5 types of benchmark datasets:
- **D1 baseline**: Fixed ISL/OSL for engine throughput ceiling
- **D2 sweep**: ISL × OSL grid for length-sensitivity analysis
- **D4 roleplay**: Shared system prompts for prefix caching tests
- **D5 edge**: Extreme/mixed lengths for crash boundary detection
- **D3 production** (via log_converter, TBD): Real traffic replay

### server_manager.py
Manages inference server lifecycle over SSH:
- Start/stop vLLM or TRT-LLM
- Health check polling
- Start/stop GPU sampler
- Fetch sample files via scp
- Supports local mode (host=localhost)

### orchestrator.py
Reads benchmark_plan.yaml and drives the full test loop:
```
for each config × workload × concurrency × repeat:
    start_server → warmup → benchmark → stop → parse → cooldown
```
Outputs `summary.jsonl` for the dashboard.

### dashboard/index.html
Zero-dependency interactive analysis tool. Open in any browser.
- Load one or more summary.jsonl files
- Filter by engine / config / workload / concurrency
- Sortable table with best-value highlighting
- Line/bar charts (metric vs concurrency)
- Side-by-side config comparison with delta %
- GPU resource timeseries viewer

## Data Flow

```
benchmark_plan.yaml
    → orchestrator.py
        → server_manager.py (SSH: start server + sampler)
        → aiperf profile (load generation)
        → server_manager.py (SSH: stop + fetch samples)
        → result_parser.py (merge AIPerf + GPU → summary row)
    → summary.jsonl
        → dashboard/index.html (browser)
```
