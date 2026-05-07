# Judge 节点日志增强

## 功能说明

Judge 节点在保存评估输出时，现在会在日志中记录使用的模型名称和温度参数。

## 日志格式

### 之前的日志格式
```
[Judge] Raw output saved: /path/to/output/judge/0.md
```

### 现在的日志格式
```
[Judge] Raw output saved: model=openai/gpt-4 temperature=0.7 /path/to/output/judge/0.md
```

## 实现细节

### 1. 修改 `_save_raw_judge_response()` 函数

添加了两个可选参数：
- `model_name: str | None` - 模型名称
- `temperature: float | None` - 温度参数

```python
def _save_raw_judge_response(
    run_idx: int,
    file_name: str,
    prompt_key: str,
    messages: list[tuple[str, str]],
    content: str,
    workflow_dir: Path | None = None,
    model_name: str | None = None,      # 新增
    temperature: float | None = None,   # 新增
) -> None:
    # ... 保存文件 ...

    # 构建模型信息字符串
    model_info = ""
    if model_name:
        model_info += f" model={model_name}"
    if temperature is not None:
        model_info += f" temperature={temperature}"

    # 记录日志
    logger.info(f"[Judge] Raw output saved:{model_info} {output_path}")
```

### 2. 修改 `run_single()` 方法

在调用模型前提取模型信息：

```python
# Get the appropriate model for this rule
model = self._get_model_for_rule(prompt_key)

# Extract model info for logging
model_name = getattr(model, 'model_name', None)
temperature = getattr(model, 'temperature', None)

# ... 调用模型 ...

# Save raw output with model info
_save_raw_judge_response(
    run_idx,
    file_name,
    prompt_key,
    messages,
    content,
    workflow_dir,
    model_name=model_name,      # 传递模型名称
    temperature=temperature      # 传递温度参数
)
```

## 使用场景

### 场景 1: 使用默认模型

**配置：**
```python
# config.py - RULE_MODEL_CONFIG 为空
RULE_MODEL_CONFIG = {}
```

**日志输出：**
```
[Judge] Raw output saved: model=openai/gpt-5.2 temperature=0.0 outputs/raw_judge_response/rush_order+batch_healux+3/judge/0.md
```

### 场景 2: 使用自定义模型配置

**配置：**
```python
# config.py
RULE_MODEL_CONFIG = {
    "explore_question": {
        "model": "openai/gpt-5.2",
        "temperature": 0.5
    },
    "user_blame": {
        "model": "openai/gpt-5.2",
        "temperature": 0.3
    }
}
```

**日志输出：**
```
[Judge] Rule 'explore_question' using custom model: openai/gpt-5.2, temperature: 0.5
[Judge] Raw output saved: model=openai/gpt-5.2 temperature=0.5 outputs/raw_judge_response/explore_question+batch_healux+3/judge/0.md

[Judge] Rule 'user_blame' using custom model: openai/gpt-5.2, temperature: 0.3
[Judge] Raw output saved: model=openai/gpt-5.2 temperature=0.3 outputs/raw_judge_response/user_blame+batch_healux+3/judge/0.md
```

### 场景 3: 混合配置（部分规则自定义）

**配置：**
```python
RULE_MODEL_CONFIG = {
    "repeat_question": {
        "model": "openai/gpt-5.2",
        "temperature": 0.4
    },
    # rush_order 使用默认配置
}
```

**日志输出：**
```
[Judge] Rule 'repeat_question' using custom model: openai/gpt-5.2, temperature: 0.4
[Judge] Raw output saved: model=openai/gpt-5.2 temperature=0.4 outputs/raw_judge_response/repeat_question+batch_healux+3/judge/0.md

[Judge] Raw output saved: model=openai/gpt-5.2 temperature=0.0 outputs/raw_judge_response/rush_order+batch_healux+3/judge/0.md
```

## 完整日志示例

运行评估时的完整日志流程：

```bash
$ python single_judge_agent.py "用探索性问题和用户指责规则评估healux文件，评估3次"
```

**日志输出：**
```
[Judge] Rule 'explore_question' using custom model: openai/gpt-5.2, temperature: 0.5
[Judge] Rule 'user_blame' using custom model: openai/gpt-5.2, temperature: 0.3
开始执行 3 次评估（并发，max_workers=3）...

[Judge] Raw output saved: model=openai/gpt-5.2 temperature=0.5 outputs/raw_judge_response/explore_question+batch_healux+3/judge/0.md
[Judge] explore_question output length: 2847 chars

[Judge] Raw output saved: model=openai/gpt-5.2 temperature=0.3 outputs/raw_judge_response/user_blame+batch_healux+3/judge/0.md
[Judge] user_blame output length: 1923 chars

  评估 1/3 完成

[Judge] Raw output saved: model=openai/gpt-5.2 temperature=0.5 outputs/raw_judge_response/explore_question+batch_healux+3/judge/1.md
[Judge] explore_question output length: 2901 chars

[Judge] Raw output saved: model=openai/gpt-5.2 temperature=0.3 outputs/raw_judge_response/user_blame+batch_healux+3/judge/1.md
[Judge] user_blame output length: 1887 chars

  评估 2/3 完成

[Judge] Raw output saved: model=openai/gpt-5.2 temperature=0.5 outputs/raw_judge_response/explore_question+batch_healux+3/judge/2.md
[Judge] explore_question output length: 2765 chars

[Judge] Raw output saved: model=openai/gpt-5.2 temperature=0.3 outputs/raw_judge_response/user_blame+batch_healux+3/judge/2.md
[Judge] user_blame output length: 1956 chars

  评估 3/3 完成
```

## 优势

1. **可追溯性**：每次评估都能清楚看到使用的模型和参数
2. **调试便利**：出现问题时可以快速定位是否与模型配置有关
3. **审计支持**：日志中包含完整的模型信息，便于审计和分析
4. **成本分析**：可以根据日志统计不同模型的使用情况

## 向后兼容

- 如果模型对象没有 `model_name` 或 `temperature` 属性，日志中不会显示这些信息
- 不影响现有功能，只是增强了日志输出
