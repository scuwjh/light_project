# Per-Rule Model Configuration Example

## 功能说明

每个子项规则可以配置独立的模型名称和温度参数。如果规则没有配置，则使用默认的 judge 模型和温度。

## 配置方法

在 `src/agent/config.py` 中的 `RULE_MODEL_CONFIG` 字典中添加规则配置：

```python
RULE_MODEL_CONFIG: dict[str, dict[str, Any]] = {
    "rush_order": {
        "model": "openai/gpt-4",
        "temperature": 0.7
    },
    "time_frame": {
        "model": "openai/gpt-3.5-turbo",
        "temperature": 0.3
    },
    # 其他规则使用默认配置
}
```

## 配置选项

每个规则可以配置以下参数：

| 参数 | 类型 | 说明 | 默认值 |
|------|------|------|--------|
| `model` | str | 模型名称 | 使用 `JUDGE_MODEL` 环境变量或 `openai/gpt-5.2` |
| `temperature` | float | 温度参数 (0.0-2.0) | 使用 `TEMPERATURE` 环境变量或 `0.0` |

## 使用场景

### 1. 不同规则使用不同模型

```python
RULE_MODEL_CONFIG = {
    # 复杂规则使用更强大的模型
    "empathy_evaluate": {
        "model": "openai/gpt-4",
        "temperature": 0.5
    },
    # 简单规则使用快速模型
    "star_sign": {
        "model": "openai/gpt-3.5-turbo",
        "temperature": 0.0
    },
}
```

### 2. 调整特定规则的创造性

```python
RULE_MODEL_CONFIG = {
    # 需要更多创造性的规则
    "visual_image": {
        "temperature": 0.8
    },
    # 需要严格一致性的规则
    "perspective_confusion": {
        "temperature": 0.0
    },
}
```

### 3. 成本优化

```python
RULE_MODEL_CONFIG = {
    # 关键规则使用高质量模型
    "rush_order": {
        "model": "openai/gpt-4"
    },
    # 其他规则使用经济模型（使用默认配置）
}
```

## 运行时行为

当执行评估时：

1. 系统读取每个规则的配置
2. 如果规则有自定义配置，创建独立的模型实例
3. 如果规则没有配置，使用默认的 judge 模型
4. 每个规则使用各自的模型进行评估

**日志输出示例：**
```
[Judge] Rule 'rush_order' using custom model: openai/gpt-4, temperature: 0.7
[Judge] Rule 'time_frame' using custom model: openai/gpt-3.5-turbo, temperature: 0.3
```

## 注意事项

1. **向后兼容**：如果 `RULE_MODEL_CONFIG` 为空，所有规则使用默认模型
2. **部分配置**：可以只配置 `model` 或 `temperature`，未配置的参数使用默认值
3. **性能影响**：使用不同模型会创建多个 API 连接，但评估仍然是并发的
4. **成本控制**：不同模型有不同的定价，请根据需求合理配置

## 完整示例

```python
# src/agent/config.py

RULE_MODEL_CONFIG: dict[str, dict[str, Any]] = {
    # 高质量模型用于复杂评估
    "empathy_evaluate": {
        "model": "openai/gpt-4",
        "temperature": 0.5
    },
    "explore_question": {
        "model": "openai/gpt-4",
        "temperature": 0.6
    },

    # 快速模型用于简单规则
    "star_sign": {
        "model": "openai/gpt-3.5-turbo",
        "temperature": 0.0
    },
    "name_hallucination": {
        "model": "openai/gpt-3.5-turbo",
        "temperature": 0.0
    },

    # 只调整温度，使用默认模型
    "visual_image": {
        "temperature": 0.8
    },

    # 其他规则（rush_order, time_frame 等）使用默认配置
}
```

## 验证配置

运行评估时，查看日志确认配置生效：

```bash
python single_judge_agent.py "用催单规则评估healux文件，评估3次"
```

日志中会显示每个规则使用的模型和温度。
