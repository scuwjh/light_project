# HOW TO RUN

这份文档只讲一件事：现在这套基准测试框架，实际应该按什么顺序跑。

当前设计已经改成三层解耦：

- `dataset`
- `plan`
- `vllm serve config`

真正实验维度是：

```text
dataset x plan x vllm config
```

也就是说：

- `dataset` 只负责数据内容
- `plan` 只负责调度方式和采样参数
- `serve config` 只负责 vLLM 启动参数

## 1. 目录分工

### 1.1 dataset

在：

```text
inputs/datasets/
```

例如：

```text
inputs/datasets/ws11_ws101_r8_2_n5000/
inputs/datasets/ws11_ws101_r7_3_n5000/
inputs/datasets/ws11_ws101_r5_5_n5000/
```

每个 dataset 目录里有：

- `source_mix.jsonl`
- `manifest.json`

### 1.2 plan

在：

```text
inputs/plans/
```

例如：

```text
inputs/plans/fixed_concurrency_c8/
inputs/plans/fixed_concurrency_c16/
inputs/plans/fixed_concurrency_c32/
inputs/plans/fixed_concurrency_c64/
```

这些 plan 是轻量的，不再复制 `requests.jsonl`。
plan 只保存：

- `mode`
- `schedule_config`
- `request_profiles`

### 1.3 serve config

在：

```text
configs/serve/
```

例如：

- `configs/serve/fsft_tp2.args`
- `configs/serve/fsft_pp2.args`
- `configs/serve/fsft_tp2_fp8.args`
- `configs/serve/fsft_pp2_fp8.args`
- `configs/serve/sft24b_tp2.args`
- `configs/serve/sft24b_pp2.args`
- `configs/serve/sft24b_tp2_fp8.args`
- `configs/serve/sft24b_pp2_fp8.args`

## 2. 安装依赖

### 2.1 Python 依赖

```bash
poetry install
```

### 2.2 创建 vLLM conda 环境

```bash
bash "scripts/vllm/create_vllm_env.sh"
```

默认会创建：

```bash
vllm_latest
```

## 3. 生成 dataset

### 3.1 一次性生成三种比例的 dataset

直接跑：

```bash
bash "scripts/prepare/generate_mixed_ws11_ws101.sh"
```

这个脚本固定生成：

- `ws11:ws101 = 8:2`
- `ws11:ws101 = 7:3`
- `ws11:ws101 = 5:5`

固定输出：

- `inputs/datasets/ws11_ws101_r8_2_n5000`
- `inputs/datasets/ws11_ws101_r7_3_n5000`
- `inputs/datasets/ws11_ws101_r5_5_n5000`

### 3.2 手动生成某一个比例

例如只生成 `8:2`：

```bash
poetry run python -m benchmark_core.prepare.mix_window_sources \
  --source-a "prod_json/sft.f2k.chai_api.s50w_nischay.70w.v1.4.2.s12.6.ask.03.e.25.violence.r1.bsl_chosen.lr1e-6.e1.wr0.1.dpo.jsonl.ws11" \
  --source-b "prod_json/sft.f2k.chai_api.s50w_nischay.70w.v1.4.2.s12.6.ask.03.e.25.violence.r1.bsl_chosen.lr1e-6.e1.wr0.1.dpo.jsonl.ws101" \
  --source-a-name "ws11" \
  --source-b-name "ws101" \
  --output-dir "inputs" \
  --request-count 5000 \
  --mix 8:2
```

## 4. 生成 plan

### 4.1 一次性生成固定并发 8 / 16 / 32 / 64 四套 plan

直接跑：

```bash
bash "scripts/prepare/generate_fixed_concurrency_plans.sh"
```

会生成：

- `inputs/plans/fixed_concurrency_c8`
- `inputs/plans/fixed_concurrency_c16`
- `inputs/plans/fixed_concurrency_c32`
- `inputs/plans/fixed_concurrency_c64`

这些 plan 不绑定 dataset，可以复用在所有 dataset 上。

### 4.2 手动生成某一个 plan

例如手动生成 `c16`：

```bash
poetry run python -m benchmark_core.prepare.plan_templates \
  --output-dir "inputs" \
  --plan-id "fixed_concurrency_c16" \
  --mode fixed_concurrency \
  --fixed-concurrency 16
```

## 5. matrix 运行前的三个列表文件

### 5.1 serve 列表

当前默认读取：

```text
configs/serve/default_matrix.txt
```

里面每一行是一个 serve 配置文件路径，例如：

```text
configs/serve/fsft_tp2.args
configs/serve/fsft_pp2.args
configs/serve/fsft_tp2_fp8.args
configs/serve/fsft_pp2_fp8.args
configs/serve/sft24b_tp2.args
configs/serve/sft24b_pp2.args
configs/serve/sft24b_tp2_fp8.args
configs/serve/sft24b_pp2_fp8.args
```

### 5.2 dataset 列表

当前默认读取：

```text
configs/datasets/default_matrix.txt
```

里面每一行是一个 dataset 目录名，例如：

```text
ws11_ws101_r8_2_n5000
ws11_ws101_r7_3_n5000
ws11_ws101_r5_5_n5000
```

### 5.3 plan 列表

当前默认读取：

```text
configs/plans/default_matrix.txt
```

里面每一行是一个 plan 目录名，例如：

```text
fixed_concurrency_c8
fixed_concurrency_c16
fixed_concurrency_c32
fixed_concurrency_c64
```

## 6. 跑矩阵实验

主入口是：

```bash
bash "scripts/vllm/run_experiment_matrix.sh"
```

这个脚本现在做的是：

- 读取 `configs/serve/*.args`
- 实际 serve 文件来源于 `configs/serve/default_matrix.txt`
- 读取 `configs/datasets/default_matrix.txt`
- 读取 `configs/plans/default_matrix.txt`
- 对三者做笛卡尔积：
  - `serve x dataset x plan`
- 每个 case 重启一次 vLLM
- 自动找空闲端口
- 服务启动失败时会从日志提取错误摘要写入 matrix 结果
- 调 executor 时显式传：
  - `--plan-dir`
  - `--dataset-jsonl`

## 6.1 跑 compressor models 矩阵

如果你要跑：

- `/data3/public/compressor_models` 下 6 个压缩模型
- 复用现有 dataset 列表
- 复用现有 plan 列表
- 复用 `tp2` / `pp2` 两种拓扑对照

直接跑：

```bash
bash "scripts/vllm/run_experiment_matrix_compressor_models.sh"
```

这个脚本固定读取：

- `configs/serve/compressor_models_matrix.txt`
- `configs/datasets/default_matrix.txt`
- `configs/plans/default_matrix.txt`

其中 compressor serve 配置一共 18 套：

- 6 个压缩模型
- 6 个模型各跑 `tp2` 和 `pp2`
- 另外给 12B 的 3 个压缩模型补了单卡 `single` 配置
- 再给 12B 的 3 个压缩模型补了双副本 `dp2` 配置

这些配置里都不会显式传 `--quantization`，由 vLLM 根据模型目录里的
`quantization_config` 自动推导。

## 7. 如果你想手动跑单个 case

### 7.1 fixed_concurrency

```bash
poetry run python -m benchmark_core.executor.run_fixed_concurrency \
  --server-base-url "http://127.0.0.1:9090/v1" \
  --plan-dir "inputs/plans/fixed_concurrency_c16" \
  --dataset-jsonl "inputs/datasets/ws11_ws101_r8_2_n5000/source_mix.jsonl" \
  --output-dir "outputs"
```

### 7.2 timeline

如果你后面再生成 timeline 轻量 plan，也同理：

```bash
poetry run python -m benchmark_core.executor.run_timeline \
  --server-base-url "http://127.0.0.1:9090/v1" \
  --plan-dir "inputs/plans/timeline_10_per_1000ms" \
  --dataset-jsonl "inputs/datasets/ws11_ws101_r8_2_n5000/source_mix.jsonl" \
  --output-dir "outputs"
```

## 8. 结果在哪看

### 8.1 单次 run

在：

```text
outputs/run_id_<run_id>/
```

重点看：

- `run.json`
- `results.jsonl`
- `errors.jsonl`
- `summary.json`
- `analysis/summary.json`
- `gpu_metrics.jsonl`
- `responses/`

### 8.2 矩阵结果

在：

```text
outputs/matrix_runs/matrix_<timestamp>/
```

重点看：

- `matrix.json`
- `cases.jsonl`
- `summary.json`

### 8.3 服务日志

在：

```text
outputs/server_logs/
```

### 8.4 dashboard 快照

默认在：

```text
outputs/dashboard_data/latest_snapshot.json
```

生成命令：

```bash
poetry run python -m benchmark_core.analysis.dashboard_snapshot \
  --outputs-dir "outputs"
```

### 8.5 dashboard API

默认建议单独起一个本地 API：

```bash
poetry run python -m dashboard_api.main \
  --outputs-dir "outputs" \
  --host "127.0.0.1" \
  --port 18080
```

接口职责：

- `GET /api/snapshot`
  - 默认读取已有快照
- `POST /api/rescan`
  - 重新扫描 `outputs/` 并更新快照
- `GET /api/matrix/{matrix_id}`
  - 查看矩阵详情
- `GET /api/run/{run_id}`
  - 查看单次 run 详情

### 8.6 dashboard 前端

在 `bench_viz/` 目录启动：

```bash
cd "bench_viz"
npm install
npm run dev -- --host 0.0.0.0 --port 4173
```

建议顺序：

1. 先生成快照
2. 再启动 API
3. 最后启动前端

前端当前默认提供四页：

- 结论首页
- 对比页
- 矩阵页
- run 详情页

其中对比页会直接读取 snapshot 中的 compare 结构，支持：

- 先筛 `dataset / 请求方式 / 并发 / plan / serve / parallel_mode / quant_scheme / vllm 参数`
- 再选择要看的 Y 轴指标
- 自动生成多张完整 case 粒度的柱状图
- 默认显示短标签，hover 或右侧详情展示全标签

## 9. 一套最常用的完整顺序

### 9.1 安装 Python 依赖

```bash
poetry install
```

### 9.2 创建 vLLM 环境

```bash
bash "scripts/vllm/create_vllm_env.sh"
```

### 9.3 生成三种比例的 dataset

```bash
bash "scripts/prepare/generate_mixed_ws11_ws101.sh"
```

### 9.4 生成四套 fixed_concurrency plan

```bash
bash "scripts/prepare/generate_fixed_concurrency_plans.sh"
```

### 9.5 跑矩阵实验

```bash
bash "scripts/vllm/run_experiment_matrix.sh"
```

### 9.6 跑 compressor models 矩阵

```bash
bash "scripts/vllm/run_experiment_matrix_compressor_models.sh"
```

### 9.7 生成 dashboard 快照

```bash
poetry run python -m benchmark_core.analysis.dashboard_snapshot \
  --outputs-dir "outputs"
```

### 9.8 启动 dashboard API

```bash
poetry run python -m dashboard_api.main \
  --outputs-dir "outputs" \
  --host "127.0.0.1" \
  --port 18080
```

### 9.9 启动 dashboard 前端

```bash
cd "bench_viz"
npm install
npm run dev -- --host 0.0.0.0 --port 4173
```

## 10. debug 时建议先用小数据

如果你只是调试链路，建议先手动生成一个小 dataset，例如 `1000` 条：

```bash
poetry run python -m benchmark_core.prepare.mix_window_sources \
  --source-a "prod_json/sft.f2k.chai_api.s50w_nischay.70w.v1.4.2.s12.6.ask.03.e.25.violence.r1.bsl_chosen.lr1e-6.e1.wr0.1.dpo.jsonl.ws11" \
  --source-b "prod_json/sft.f2k.chai_api.s50w_nischay.70w.v1.4.2.s12.6.ask.03.e.25.violence.r1.bsl_chosen.lr1e-6.e1.wr0.1.dpo.jsonl.ws101" \
  --source-a-name "ws11" \
  --source-b-name "ws101" \
  --output-dir "inputs" \
  --request-count 1000 \
  --mix 8:2
```

然后直接复用已有 plan：

```bash
poetry run python -m benchmark_core.executor.run_fixed_concurrency \
  --server-base-url "http://127.0.0.1:9090/v1" \
  --plan-dir "inputs/plans/fixed_concurrency_c16" \
  --dataset-jsonl "inputs/datasets/ws11_ws101_r8_2_n1000/source_mix.jsonl" \
  --output-dir "outputs"
```

## 11. 自检命令

```bash
poetry run pytest tests -q
poetry run ruff check benchmark_core dashboard_api tests
```
