# llm_framework_benchmark

用于对 vLLM 服务做可复现的基准测试、流量回放和结果分析。当前主流程已经整理成三层解耦：

- `dataset`
- `plan`
- `vllm serve config`

实际实验维度为：

```text
dataset x plan x vllm config
```

## 当前目录结构

```text
llm_framework_benchmark/
├── benchmark_core/          # 核心实现
│   ├── prepare/             # 数据构造与轻量 plan 生成
│   ├── plan/                # plan schema 与读写
│   ├── executor/            # 请求执行、结果落盘、GPU 监控
│   └── analysis/            # 最小分析脚本
├── configs/
│   ├── datasets/            # 默认 dataset 列表
│   ├── plans/               # 默认 plan 列表
│   └── serve/               # vLLM 启动参数模板
├── scripts/
│   ├── prepare/             # prepare / plan 生成 shell
│   └── vllm/                # vLLM 环境、端口、矩阵实验 shell
├── inputs/
│   ├── datasets/            # prepare 产出的 dataset
│   └── plans/               # 可复用的轻量 plan；旧式 plan 仍兼容读取
├── outputs/                 # 运行结果目录
├── tests/                   # pytest 测试
├── docs/plans/              # 设计与实现计划
├── prod_json/               # 原始业务数据（git ignore）
├── pyproject.toml
└── README.md
```

## 核心数据流

### 1. Dataset

`benchmark_core/prepare/mix_window_sources.py`

- 用于把 `ws11` 和 `ws101` 按比例混合成新的 dataset
- 支持任意比例，例如 `8:2`、`7:3`、`5:5`
- 去重口径：
  - `sha256(prompt + chosen + rejected)`
  - 只去掉真正完全相同的请求
  - 保留同一业务样本在不同窗口下的 prompt 差异
- 输出目录形如：
  - `inputs/datasets/ws11_ws101_r8_2_n5000/`

### 2. Plan

`benchmark_core/prepare/plan_templates.py`

- 用于生成可复用的轻量 plan
- plan 只保存：
  - `mode`
  - `schedule_config`
  - `request_profiles`
- 新生成的轻量 plan：
  - 不再复制 `requests.jsonl`
  - 不再写空的 `dataset_id` / `request_file`
- 输出目录形如：
  - `inputs/plans/fixed_concurrency_c16/`

`benchmark_core/prepare/ws101_minimal.py`

- 保留为旧链路兼容入口
- 仍可直接从单一数据源生成带 `requests.jsonl` 的 plan

### 3. Executor

当前支持两种模式：

- `fixed_concurrency`
- `timeline`

执行入口：

- `benchmark_core.executor.run_fixed_concurrency`
- `benchmark_core.executor.run_timeline`

运行时显式传入：

- `--plan-dir`
- `--dataset-jsonl`

这样 plan 与 dataset 可以自由交叉复用。

### 4. Artifacts

每次 run 默认输出到：

- `outputs/run_id_<run_id>/`

其中包括：

- `run.json`
- `results.jsonl`
- `errors.jsonl`
- `responses/<request_id>.json`
- `gpu_metrics.jsonl`
- `summary.json`
- `analysis/summary.json`
- `analysis/summary.csv`

### 5. Analysis

`benchmark_core.analysis.minimal_summary`

- 基于 `results.jsonl` 生成最小汇总
- 如果传入 `gpu_metrics.jsonl`，会把 GPU 指标一并汇总进 `gpu_summary`

### 6. Dashboard

- 快照聚合：
  - `benchmark_core.analysis.dashboard_snapshot`
- 本地 API：
  - `dashboard_api.main`
- 前端：
  - `bench_viz/`

默认工作流：

```text
outputs/* -> dashboard snapshot -> local API -> bench_viz
```

其中：

- `/api/snapshot` 默认读取 `outputs/dashboard_data/latest_snapshot.json`
- `/api/rescan` 手动触发重新扫描并覆盖快照
- 前端默认从本地 API 读取：
  - 结论首页
  - 完整 case 对比页
  - 矩阵页
  - run 详情页

对比页当前支持：

- 按 `dataset / 请求方式 / 并发 / plan / serve / parallel_mode / quant_scheme / vllm 参数` 筛选
- 按完整 case 粒度自动生成多张柱状图
- 可选指标：
  - 吞吐量
  - 推理 Avg
  - 推理 P50
  - 推理 P90
  - 推理 P99
  - 成功率
- 默认显示短标签，hover 与详情面板展示全标签

## GPU 监控

执行器会在实验期间每 `1s` 采样一次 `nvidia-smi`，原始样本写入：

- `outputs/run_id_<run_id>/gpu_metrics.jsonl`

当前汇总指标包括：

- GPU 利用率均值 / 峰值
- 显存利用率均值 / 峰值
- 显存占用率均值 / 峰值
- 显存占用 MB 均值 / 峰值

如果机器缺少 `nvidia-smi`，不会中断主实验，但会在汇总里记录错误信息。

## vLLM Shell 工作流

主要脚本：

- `scripts/vllm/create_vllm_env.sh`
- `scripts/vllm/find_available_port.sh`
- `scripts/vllm/run_experiment_matrix.sh`
- `scripts/vllm/run_experiment_matrix_compressor_models.sh`

矩阵脚本会读取：

- `configs/serve/default_matrix.txt`
- `configs/datasets/default_matrix.txt`
- `configs/plans/default_matrix.txt`

然后做三维笛卡尔积：

```text
serve x dataset x plan
```

每个 case 之间会自动重启 vLLM；端口冲突时会自动选择空闲端口；单个 case 失败不会中断整个矩阵。
如果服务启动失败，矩阵结果里会记录日志诊断摘要，例如 `OOM`。

当前默认 serve 配置为 8 套：

- `configs/serve/fsft_tp2.args`
- `configs/serve/fsft_pp2.args`
- `configs/serve/fsft_tp2_fp8.args`
- `configs/serve/fsft_pp2_fp8.args`
- `configs/serve/sft24b_tp2.args`
- `configs/serve/sft24b_pp2.args`
- `configs/serve/sft24b_tp2_fp8.args`
- `configs/serve/sft24b_pp2_fp8.args`

压缩模型矩阵入口单独维护，不覆盖默认矩阵：

- 脚本：`scripts/vllm/run_experiment_matrix_compressor_models.sh`
- serve 列表：`configs/serve/compressor_models_matrix.txt`

这套矩阵会复用：

- `configs/datasets/default_matrix.txt`
- `configs/plans/default_matrix.txt`

并额外跑 `/data3/public/compressor_models` 下 6 个模型的 `tp2` / `pp2`
两种拓扑，以及 12B 压缩模型的 3 套单卡 `single` 配置和 3 套双副本
`dp2` 配置，共 18 套 serve 配置。这里不显式传 `--quantization`，交给
vLLM 从模型配置自动识别。

## 常用命令

### 安装 Python 依赖

```bash
poetry install
```

### 创建最新 vLLM conda 环境

```bash
bash "scripts/vllm/create_vllm_env.sh"
```

### 一次性生成三套混合 dataset

```bash
bash "scripts/prepare/generate_mixed_ws11_ws101.sh"
```

### 一次性生成四套轻量 fixed plan

```bash
bash "scripts/prepare/generate_fixed_concurrency_plans.sh"
```

### 手动执行单个 fixed case

```bash
poetry run python -m benchmark_core.executor.run_fixed_concurrency \
  --server-base-url "http://127.0.0.1:9090/v1" \
  --plan-dir "inputs/plans/fixed_concurrency_c16" \
  --dataset-jsonl "inputs/datasets/ws11_ws101_r8_2_n5000/source_mix.jsonl" \
  --output-dir "outputs"
```

### 跑矩阵实验

```bash
bash "scripts/vllm/run_experiment_matrix.sh"
```

### 跑 compressor models 矩阵

```bash
bash "scripts/vllm/run_experiment_matrix_compressor_models.sh"
```

### 生成 dashboard 快照

```bash
poetry run python -m benchmark_core.analysis.dashboard_snapshot \
  --outputs-dir "outputs"
```

### 启动 dashboard API

```bash
poetry run python -m dashboard_api.main \
  --outputs-dir "outputs" \
  --host "127.0.0.1" \
  --port 18080
```

### 启动 dashboard 前端

```bash
cd "bench_viz"
npm install
npm run dev -- --host 0.0.0.0 --port 4173
```

前端菜单当前包含：

- `结论`
- `对比`
- `矩阵`
- `单次 Run`

## 当前默认实验输入

- `inputs/datasets/ws11_ws101_r8_2_n5000`
- `inputs/datasets/ws11_ws101_r7_3_n5000`
- `inputs/datasets/ws11_ws101_r5_5_n5000`
- `inputs/plans/fixed_concurrency_c8`
- `inputs/plans/fixed_concurrency_c16`
- `inputs/plans/fixed_concurrency_c32`
- `inputs/plans/fixed_concurrency_c64`

## 测试

```bash
poetry run pytest tests -q
poetry run ruff check benchmark_core dashboard_api tests
```
