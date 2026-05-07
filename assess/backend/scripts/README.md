# Judge Parameter Optimization Script

## 概述

这个脚本用于测试不同的 judge 参数组合，找出在测试集上表现最好的配置。它会：

1. 从数据库加载人工标注数据（human_annotations 表）
2. 将数据分为 few-shot 集和测试集
3. 测试不同的参数组合（模型、温度、few-shot 采样策略等）
4. 计算评估指标（准确率、Kappa、F1 等）
5. 输出 JSON 和 CSV 格式的评估报告

## 前置要求

1. **数据准备**：数据库中需要有人工标注数据
   - 至少需要 2 个不同的 context 才能进行有意义的评估
   - 人工标注需要在 `human_annotations` 表中，包含 `grade` 和 `reasoning` 字段

2. **依赖安装**：
   ```bash
   pip install scikit-learn pandas
   ```

## 使用方法

### 快速测试（干跑模式）

不调用实际的 LLM API，使用随机预测来测试脚本逻辑：

```bash
python scripts/optimize_judge_params.py --dry-run --max-combinations 5
```

### 完整评估

```bash
python scripts/optimize_judge_params.py \
  --test-size 0.7 \
  --temperature 0.0,0.3,0.7 \
  --fewshot-k 0,4,8 \
  --fewshot-strategy random,balanced \
  --max-combinations 50 \
  --metric kappa \
  --output-dir results/
```

## 命令行参数

| 参数 | 类型 | 默认值 | 说明 |
|------|------|--------|------|
| `--test-size` | float | 0.7 | 测试集比例（0-1） |
| `--max-combinations` | int | 50 | 最大测试组合数 |
| `--temperature` | str | "0.0,0.3,0.7" | 温度值列表（逗号分隔） |
| `--fewshot-k` | str | "0,4,8" | Few-shot 数量列表（逗号分隔） |
| `--fewshot-strategy` | str | "random,balanced" | 采样策略列表（逗号分隔） |
| `--output-dir` | str | "results/" | 结果输出目录 |
| `--metric` | str | "kappa" | 优化目标指标（kappa/accuracy/f1） |
| `--dry-run` | flag | False | 干跑模式（不调用 LLM） |

## 输出文件

脚本会生成两个文件：

1. **JSON 详细报告** (`results/optimization_report_{timestamp}.json`)
   - 包含所有配置的详细评估结果
   - 包含混淆矩阵、每类别 F1 分数等
   - 包含元数据（时间戳、数据集大小等）

2. **CSV 汇总表格** (`results/optimization_summary_{timestamp}.csv`)
   - 适合在 Excel 中查看
   - 包含所有配置的关键指标
   - 可以快速比较不同配置的性能

## 评估指标

- **Accuracy**: 准确率（预测正确的比例）
- **Cohen's Kappa**: 考虑随机一致性的一致性系数（更严格的评价指标）
- **F1 Score (macro)**: 宏平均 F1 分数
- **Confusion Matrix**: 混淆矩阵

## Few-shot 采样策略

- **random**: 随机采样
- **balanced**: 平衡采样（每个类别平均采样）

## 示例

### 查看结果

```bash
# 查看 CSV 汇总
cat results/optimization_summary_*.csv | column -t -s,

# 查看最优配置（JSON）
python -m json.tool results/optimization_report_*.json | grep -A 20 "Best Configuration"
```

### 典型工作流

1. 快速测试确保脚本正常工作：
   ```bash
   python scripts/optimize_judge_params.py --dry-run --max-combinations 3
   ```

2. 小规模实际评估：
   ```bash
   python scripts/optimize_judge_params.py \
     --max-combinations 10 \
     --temperature 0.3,0.7 \
     --fewshot-k 0,4
   ```

3. 完整评估：
   ```bash
   python scripts/optimize_judge_params.py \
     --max-combinations 100 \
     --temperature 0.0,0.3,0.5,0.7,1.0 \
     --fewshot-k 0,2,4,8,16 \
     --fewshot-strategy random,balanced
   ```

## 注意事项

1. **数据分割策略**：脚本按 `ctx_id` 分割数据，避免同一 context 的数据同时出现在 few-shot 和测试集中

2. **Few-shot 采样**：在评估每个测试样本时，会自动排除该样本所属的 context

3. **API 费用**：不使用 `--dry-run` 时会调用实际的 LLM API，请注意 API 费用

4. **最小数据量**：建议至少有 10 个不同的 context 和 50 个以上的标注样本才能得到有意义的评估结果

## 故障排查

### 错误：No annotated data found

**原因**：数据库中没有人工标注数据

**解决方案**：
1. 检查 `human_annotations` 表是否有数据
2. 确保数据有 `grade` 和 `reasoning` 字段

### 错误：Only X context(s) available

**原因**：数据量太少，无法进行有效分割

**解决方案**：
1. 添加更多人工标注数据
2. 临时情况下脚本会使用相同数据作为 few-shot 和测试集（仅用于演示）

### 警告：Stratified split failed

**原因**：某些标签的样本数太少，无法进行分层采样

**影响**：脚本会自动降级为随机分割，对结果影响不大

## 进阶使用

### 自定义评估指标

修改 `calculate_metrics()` 函数添加自定义指标。

### 并发评估

编辑脚本的 `main()` 函数，使用 `asyncio.gather()` 并发评估多个配置：

```python
semaphore = asyncio.Semaphore(5)
results = await asyncio.gather(*[evaluate_with_limit(c) for c in param_combinations])
```

### 添加更多参数

在 `generate_param_grid()` 函数中添加更多参数维度（如 `max_tokens`, `top_p` 等）。
