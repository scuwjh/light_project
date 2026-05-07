# TensorRT-LLM 测试脚本使用指南

## 重要说明

### 服务器配置参数需要重启

大多数 TensorRT-LLM 的配置参数是**服务器启动时的参数**，修改这些参数需要**重启服务器**：

- ✅ **需要重启的参数**:
  - `--tp_size` (Tensor Parallel Size)
  - `--pp_size` (Pipeline Parallel Size)
  - `--max_batch_size` (最大批次大小)
  - `--max_beam_width` (最大束宽)
  - `--max_num_tokens` (最大token数)
  - `--max_seq_len` (最大序列长度)
  - `--kv_cache_free_gpu_memory_fraction` (KV缓存内存比例)

- ❌ **不需要重启的参数**:
  - `temperature` (温度 - 在请求级别控制)
  - `max_tokens` (最大生成token数 - 在请求级别控制)

## 使用方式

### 方式一：自动化测试（推荐用于完整测试）

使用 `run_benchmarks.sh` 自动运行所有配置的测试：

```bash
cd /data/$(whoami)/llm_framework_benchmark/tensorRT-LLM/trtllm-bench

./run_benchmarks.sh \
  --model "Qwen/Qwen2.5-7B-Instruct" \
  --output-dir ./results \
  --content-length "32,64,128,256,512,1024" \
  --concurrency "1,4,8,16,32,64" \
  --num-iters 10
```

这个脚本会：
1. 自动启动/停止 Docker 容器
2. 为每个配置重启服务器
3. 运行所有基准测试
4. 保存结果到指定目录

### 方式二：手动测试（推荐用于单个配置测试）

#### 步骤 1: 启动服务器

```bash
# 基础启动命令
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
    trtllm-serve "Qwen/Qwen2.5-7B-Instruct" --host 0.0.0.0 --port 8000

# 带特定配置的启动命令示例：

# TP=2
trtllm-serve "Qwen/Qwen2.5-7B-Instruct" --host 0.0.0.0 --tp_size 2

# PP=2
trtllm-serve "Qwen/Qwen2.5-7B-Instruct" --host 0.0.0.0 --pp_size 2

# Max Batch Size=32
trtllm-serve "Qwen/Qwen2.5-7B-Instruct" --host 0.0.0.0 --max_batch_size 32

# Max Beam Width=4
trtllm-serve "Qwen/Qwen2.5-7B-Instruct" --host 0.0.0.0 --max_beam_width 4

# Max Num Tokens=2048
trtllm-serve "Qwen/Qwen2.5-7B-Instruct" --host 0.0.0.0 --max_num_tokens 2048

# Max Seq Len=4096
trtllm-serve "Qwen/Qwen2.5-7B-Instruct" --host 0.0.0.0 --max_seq_len 4096

# KV Cache Fraction=0.9
trtllm-serve "Qwen/Qwen2.5-7B-Instruct" --host 0.0.0.0 --kv_cache_free_gpu_memory_fraction 0.9
```

#### 步骤 2: 等待服务器就绪

```bash
# 检查健康状态
curl http://localhost:8000/health

# 或者持续检查直到就绪
while ! curl -s http://localhost:8000/health > /dev/null; do
    echo "Waiting for server..."
    sleep 5
done
echo "Server is ready!"
```

#### 步骤 3: 运行测试

```bash
cd /data/$(whoami)/llm_framework_benchmark/tensorRT-LLM/trtllm-bench

# 直接调用 Python 脚本
python3 scripts/default_server.py \
    --host localhost \
    --port 8000 \
    --model "Qwen/Qwen2.5-7B-Instruct" \
    --output-dir ./results

python3 scripts/tensor_parallel_size_server.py \
    --host localhost --port 8000 --model "Qwen/Qwen2.5-7B-Instruct" --tp-size 2

python3 scripts/pipeline_parallel_size_server.py \
    --host localhost --port 8000 --model "Qwen/Qwen2.5-7B-Instruct" --pp-size 2

python3 scripts/max_batch_size_server.py \
    --host localhost --port 8000 --model "Qwen/Qwen2.5-7B-Instruct" --max-batch-size 32

python3 scripts/max_beam_width_server.py \
    --host localhost --port 8000 --model "Qwen/Qwen2.5-7B-Instruct" --max-beam-width 4

python3 scripts/max_num_tokens_server.py \
    --host localhost --port 8000 --model "Qwen/Qwen2.5-7B-Instruct" --max-num-tokens 2048

python3 scripts/max_seq_len_server.py \
    --host localhost --port 8000 --model "Qwen/Qwen2.5-7B-Instruct" --max-seq-len 4096

python3 scripts/kv_cache_config_server.py \
    --host localhost --port 8000 --model "Qwen/Qwen2.5-7B-Instruct" --kv-cache-fraction 0.9
```

#### 步骤 4: 停止服务器

```bash
docker stop trtllm-server
```

#### 步骤 5: 测试下一个配置（如需要）

重复步骤 1-4，使用不同的服务器参数。

## 测试脚本说明

所有测试脚本都位于 `scripts/` 目录下：

### 1. scripts/default_server.py - 默认配置基准测试
- 测试默认配置的性能
- 不需要特殊的服务器参数

### 2. scripts/tensor_parallel_size_server.py - 张量并行测试
- 测试不同的 TP 大小（1, 2）
- **每个 TP 值需要重启服务器**
- 示例：
  ```bash
  # 测试 TP=1
  docker run ... trtllm-serve ... --tp_size 1
  python3 scripts/tensor_parallel_size_server.py --tp-size 1
  docker stop trtllm-server

  # 测试 TP=2
  docker run ... trtllm-serve ... --tp_size 2
  python3 scripts/tensor_parallel_size_server.py --tp-size 2
  docker stop trtllm-server
  ```

### 3. scripts/pipeline_parallel_size_server.py - 流水线并行测试
- 测试不同的 PP 大小（1, 2）
- **每个 PP 值需要重启服务器**

### 4. scripts/max_batch_size_server.py - 最大批次大小测试
- 测试不同的批次大小（8, 16, 32, 64）
- **每个批次大小需要重启服务器**

### 5. scripts/max_beam_width_server.py - 最大束宽测试
- 测试不同的束宽（1, 4）
- **每个束宽需要重启服务器**

### 6. scripts/max_num_tokens_server.py - 最大令牌数测试
- 测试不同的最大令牌数（1024, 2048, 4096）
- **每个配置需要重启服务器**

### 7. scripts/max_seq_len_server.py - 最大序列长度测试
- 测试不同的最大序列长度（2048, 4096, 8192）
- **每个配置需要重启服务器**

### 8. scripts/kv_cache_config_server.py - KV缓存配置测试
- 测试不同的 KV 缓存内存比例（0.8, 0.9, 0.95）
- **每个配置需要重启服务器**

## 完整测试流程示例

```bash
cd /data/$(whoami)/llm_framework_benchmark/tensorRT-LLM/trtllm-bench

# 1. 测试默认配置
docker run --rm -d --name trtllm-server ... \
    trtllm-serve "Qwen/Qwen2.5-7B-Instruct" --host 0.0.0.0
python3 scripts/default_server.py --host localhost --port 8000 --model "Qwen/Qwen2.5-7B-Instruct"
docker stop trtllm-server

# 2. 测试 TP=1
docker run --rm -d --name trtllm-server ... \
    trtllm-serve "Qwen/Qwen2.5-7B-Instruct" --host 0.0.0.0 --tp-size 1
python3 scripts/tensor_parallel_size_server.py --host localhost --port 8000 --model "Qwen/Qwen2.5-7B-Instruct" --tp-size 1
docker stop trtllm-server

# 3. 测试 TP=2
docker run --rm -d --name trtllm-server ... \
    trtllm-serve "Qwen/Qwen2.5-7B-Instruct" --host 0.0.0.0 --tp_size 2
python3 scripts/tensor_parallel_size_server.py --host localhost --port 8000 --model "Qwen/Qwen2.5-7B-Instruct" --tp-size 2
docker stop trtllm-server

# 4. 测试 PP=2
docker run --rm -d --name trtllm-server ... \
    trtllm-serve "Qwen/Qwen2.5-7B-Instruct" --host 0.0.0.0 --pp_size 2
python3 scripts/pipeline_parallel_size_server.py --host localhost --port 8000 --model "Qwen/Qwen2.5-7B-Instruct" --pp-size 2
docker stop trtllm-server

# 5. 测试 Max Batch Size=32
docker run --rm -d --name trtllm-server ... \
    trtllm-serve "Qwen/Qwen2.5-7B-Instruct" --host 0.0.0.0 --max_batch_size 32
python3 scripts/max_batch_size_server.py --host localhost --port 8000 --model "Qwen/Qwen2.5-7B-Instruct" --max-batch-size 32
docker stop trtllm-server
```

## 结果分析

测试结果保存在 `./results` 目录下，按照配置组织：

```
results/
  I32_M32_C1/           # Input=32, MaxTokens=32, Concurrency=1
    default_server.json
    tensor_parallel_size_server.json
    max_batch_size_server.json
    ...
  I64_M64_C4/
    ...
```

每个 JSON 文件包含：
- `metadata`: 测试配置信息
- `results`: 性能指标数组
  - `avg_latency`: 平均延迟
  - `p50_latency`, `p90_latency`, `p99_latency`: 百分位延迟
  - `throughput`: 吞吐量（tokens/秒）
  - `time_to_first_token`: 首token时间

## 与 vLLM 对比

使用相同的目录结构和指标，可以直接与 vLLM 的测试结果对比：

```bash
python3 ../compare_trtllm_vllm.py \
    --trtllm-dir ./results \
    --vllm-dir ../../vllm/server_benchmarks/results
```

## 常见问题

### Q: 为什么需要重启服务器？
A: TensorRT-LLM 的大多数配置参数（如 TP size、batch size、KV cache）是在服务器启动时初始化的，运行时无法修改。

### Q: 如何知道服务器已经就绪？
A: 使用 `curl http://localhost:8000/health` 检查健康端点，返回 200 表示就绪。

### Q: 测试需要多长时间？
A: 每个配置组合（content_length × concurrency）默认运行 10 次迭代 + 3 次预热，具体时间取决于模型大小和硬件性能。

### Q: 可以并行测试吗？
A: 不建议。每个测试需要独占 GPU 资源，并行测试会导致资源竞争和不准确的结果。
