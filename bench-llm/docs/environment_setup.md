# 环境配置指南

## 架构概览

```
同一台机器上的进程隔离方案：

  ┌─────────────────────────────────────────────────────┐
  │                    同一台 GPU 机器                    │
  │                                                     │
  │  [conda: bench-client]          [conda: bench-vllm] │
  │  orchestrator.py                vllm serve ...      │
  │  aiperf                         torch + cuda        │
  │  pyyaml / psutil                                    │
  │                                                     │
  │  [auto venv: /tmp/bench_sampler_venv]               │
  │  gpu_sampler.py (psutil only)                       │
  │                                                     │
  │  [Docker: nvcr.io/nvidia/trtllm]                    │
  │  trtllm-serve ...               ← TRT-LLM 专用      │
  └─────────────────────────────────────────────────────┘
```

---

## 一、Client 环境（运行 orchestrator + aiperf）

```bash
conda create -n bench-client python=3.12 -y
conda activate bench-client
pip install -r requirements-client.txt
```

---

## 二、vLLM Server 环境（conda）

vLLM 对 CUDA 版本有要求，建议用独立 conda env。

```bash
# 创建 vLLM 专用环境
conda create -n bench-vllm python=3.12 -y
conda activate bench-vllm

# 安装 PyTorch（按实际 CUDA 版本选择，以 CUDA 12.1 为例）
pip install torch==2.3.0 --index-url https://download.pytorch.org/whl/cu121

# 安装 vLLM
pip install vllm

# 验证
python -c "import vllm; print(vllm.__version__)"
nvidia-smi  # 确认 GPU 可见
```

在 `benchmark_plan.yaml` 中配置：

```yaml
server_configs:
  - id: "vllm-awq-baseline"
    engine: vllm
    host: "localhost"
    server_venv: "/opt/miniconda3/envs/bench-vllm"   # conda env 路径
    port: 8000
    launch_cmd: |
      /opt/miniconda3/envs/bench-vllm/bin/python -m vllm.entrypoints.openai.api_server \
        --model /models/roleplay-model-awq \
        --port 8000 \
        --quantization awq \
        --gpu-memory-utilization 0.90 \
        --max-model-len 8192 \
        --enable-chunked-prefill \
        --enable-prefix-caching \
        --max-num-seqs 64 \
        --tensor-parallel-size 1
```

> `launch_cmd` 中直接用 conda env 的绝对路径调用 python，不依赖 conda activate，
> 这样 orchestrator 通过 subprocess 启动时不需要 shell 初始化。

---

## 三、TRT-LLM Server 环境（Docker）

TRT-LLM 官方只发布 Docker 镜像，手动安装依赖极其复杂，**强烈建议用 Docker**。

### 3.1 拉取官方镜像

```bash
# TRT-LLM 0.17（按需替换版本）
docker pull nvcr.io/nvidia/tritonserver:24.12-trtllm-python-py3

# 或者用 TRT-LLM 独立镜像
docker pull nvcr.io/nvidia/trtllm:0.17.0
```

### 3.2 构建 TRT 引擎（一次性，结果缓存到宿主机）

```bash
docker run --rm --gpus all \
  -v /models:/models \
  -v /engines:/engines \
  nvcr.io/nvidia/trtllm:0.17.0 \
  trtllm-build \
    --checkpoint_dir /models/roleplay-model-awq \
    --output_dir /engines/roleplay-awq-tp1 \
    --qformat awq \
    --max_batch_size 128 \
    --max_input_len 8192 \
    --max_seq_len 8448 \
    --tp_size 1
```

### 3.3 启动 TRT-LLM 服务（通过 Docker）

在 `benchmark_plan.yaml` 中，`launch_cmd` 直接写 docker run 命令：

```yaml
  - id: "trtllm-awq"
    engine: tensorrt-llm
    host: "localhost"
    port: 8001
    model_name: "roleplay-model"
    launch_cmd: |
      docker run --rm --gpus all \
        -v /engines:/engines \
        -p 8001:8001 \
        --name bench-trtllm \
        nvcr.io/nvidia/trtllm:0.17.0 \
        trtllm-serve /engines/roleplay-awq-tp1 \
          --port 8001 \
          --kv_cache_free_gpu_mem_fraction 0.85 \
          --max_num_tokens 8192
```

> `server_manager.py` 的 `stop_server` 会用 `pkill -f trtllm-serve` 作为安全网，
> 但 Docker 容器需要额外处理。见下方补丁。

### 3.4 server_manager 对 Docker 容器的停止补丁

`stop_server` 的 safety net 需要能停掉 Docker 容器：

```yaml
# benchmark_plan.yaml 中加一个字段
  - id: "trtllm-awq"
    engine: tensorrt-llm
    docker_container_name: "bench-trtllm"   # 新增字段
    ...
```

`server_manager.py` 的 `stop_server` 会在下一节中支持这个字段。

---

## 四、gpu_sampler 环境（自动管理）

`server_manager.py` 会自动在 `/tmp/bench_sampler_venv` 创建一个只含 `psutil` 的最小 venv，
无需手动操作。

如果你希望 gpu_sampler 也用 conda env（例如 server 上已有一个装了 psutil 的 env）：

```yaml
server_configs:
  - id: "vllm-awq-baseline"
    server_venv: "/opt/miniconda3/envs/bench-vllm"  # 只要这个 env 里有 psutil 即可
```

---

## 五、远程 Server 部署

远程模式下，server 侧的环境完全由 server 机器自己管理，
orchestrator 只通过 SSH 执行命令，不需要在 client 上配置 server_venv。

```yaml
server_configs:
  - id: "vllm-remote"
    engine: vllm
    host: "192.168.1.100"
    user: "ubuntu"
    ssh_key: "~/.ssh/bench_key"
    port: 8000
    # launch_cmd 在 server 上执行，直接用 server 上的路径
    launch_cmd: |
      /opt/miniconda3/envs/bench-vllm/bin/python -m vllm.entrypoints.openai.api_server \
        --model /models/roleplay-model-awq \
        --port 8000 \
        --quantization awq \
        --gpu-memory-utilization 0.90
```

---

## 六、环境验证清单

```bash
# 1. 验证 client env
conda activate bench-client
aiperf --version
python -c "import yaml, psutil; print('client deps OK')"

# 2. 验证 vLLM env
conda activate bench-vllm
python -c "import vllm; print('vllm', vllm.__version__)"
python -c "import torch; print('cuda available:', torch.cuda.is_available())"

# 3. 验证 Docker（TRT-LLM）
docker run --rm --gpus all nvcr.io/nvidia/trtllm:0.17.0 nvidia-smi

# 4. 验证 gpu_sampler 隔离（orchestrator 会自动做，手动验证）
/tmp/bench_sampler_venv/bin/python src/gpu_sampler.py --interval 1 2>&1 | head -3
```
