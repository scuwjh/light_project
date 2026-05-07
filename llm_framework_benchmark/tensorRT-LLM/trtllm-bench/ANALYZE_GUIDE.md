# 分析脚本使用说明

## analyze_results.py

这个脚本用于分析 TensorRT-LLM 基准测试的结果。

### 功能

分析以下参数的性能影响：

1. **Default** - 基线配置
2. **Max Batch Size** - 批次大小影响
3. **Tensor Parallel Size** - 张量并行影响
4. **Pipeline Parallel Size** - 流水线并行影响
5. **Max Beam Width** - 最大束宽影响
6. **Max Num Tokens** - 最大令牌数影响
7. **Max Seq Len** - 最大序列长度影响
8. **KV Cache Fraction** - KV缓存配置影响

### 使用方法

```bash
cd /data/$(whoami)/llm_framework_benchmark/tensorRT-LLM/trtllm-bench
python3 analyze_results.py
```

### 前提条件

1. 已运行 `run_benchmarks.sh` 生成测试结果
2. 结果保存在 `results/Qwen_Qwen2.5-7B-Instruct/` 目录
3. 安装了 pandas: `pip install pandas`

### 输出内容

脚本会输出以下分析：

#### 1. 默认配置分析
- 不同输入长度的性能
- 不同并发级别的性能
- 最佳吞吐量配置
- 最低延迟配置

#### 2. 批次大小分析
- 不同批次大小的性能对比
- 批次大小对吞吐量的影响

#### 3. 张量并行分析
- TP=1 vs TP=2 性能对比
- 加速比和延迟降低

#### 4. 流水线并行分析
- PP=1 vs PP=2 性能对比
- 流水线并行的效果

#### 5. 最大束宽分析
- 不同 max_beam_width 的性能
- 束搜索对性能的影响

#### 6. 最大令牌数分析
- 不同 max_num_tokens 的性能
- 最优配置推荐

#### 7. 最大序列长度分析
- 不同 max_seq_len 的性能
- 长文本处理能力

#### 8. KV缓存分析
- 不同缓存比例的性能
- 内存效率对比

#### 9. 综合总结
- 关键性能指标
- 优化建议

### 自定义分析

如果需要分析其他模型的结果，修改脚本第8行：

```python
base_dir = Path("results/YOUR_MODEL_NAME")
```

### 示例输出

```
================================================================================
DEFAULT CONFIGURATION ANALYSIS
================================================================================

Total configurations tested: 36

Input lengths tested: [32, 64, 128, 256, 512, 1024]
Concurrency levels tested: [1, 4, 8, 16, 32, 64]

--- Performance Summary by Input Length ---
                throughput                    avg_latency
                      mean    std    min    max        mean    std
input_len
32                 1234.56  45.67  ...    ...        0.0234  0.0012
...

================================================================================
MAX NUM TOKENS ANALYSIS
================================================================================

Total configurations tested: 27
Max num tokens tested: [1024, 2048, 4096]

--- Performance by Max Num Tokens ---
                throughput            avg_latency
                      mean    std         mean    std
max_num_tokens
1024               1100.23  34.56        0.0245  0.0011
2048               1234.56  45.67        0.0234  0.0012
4096               1189.34  38.90        0.0239  0.0010
...
```

### 注意事项

1. 确保测试结果文件存在且格式正确
2. 如果某些测试未运行，对应的分析会显示 "No data available"
3. 脚本会自动跳过不存在的测试结果文件
4. 建议在完整测试完成后运行分析

### 故障排除

**问题**: `FileNotFoundError: results/Qwen_Qwen2.5-7B-Instruct`

**解决**:
- 检查是否已运行 `run_benchmarks.sh`
- 确认结果目录路径正确
- 修改脚本中的 `base_dir` 路径

**问题**: `ModuleNotFoundError: No module named 'pandas'`

**解决**:
```bash
pip install pandas
```

**问题**: 某些分析显示 "No data available"

**解决**:
- 这是正常的，表示对应的测试还未运行
- 运行完整的 `run_benchmarks.sh` 即可生成所有数据
