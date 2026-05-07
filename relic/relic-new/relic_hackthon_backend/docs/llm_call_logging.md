# LLM 调用日志记录

## 功能说明

所有 LLM 接口调用（包括普通调用和流式调用）的输入输出都会自动记录到 JSONL 文件中。

## 日志文件位置

```
./logs/llm_calls/llm_calls.jsonl
```

## 日志格式

每行是一个 JSON 对象，包含以下字段：

```json
{
  "timestamp": "2026-02-26T10:30:45.123456+00:00",
  "call_type": "complete",  // 或 "stream_complete"
  "request": {
    "gpt_type": 1,
    "messages": [
      {"role": "system", "content": "..."},
      {"role": "user", "content": "..."}
    ],
    "temperature": 0.7,
    "max_tokens": 500,
    "response_format": null,
    "api_version": "v1",
    "enable_search": false
  },
  "response": {
    "content": "模型返回的完整内容",
    "reasoning_content": null,
    "raw": {
      // 原始响应数据
    }
  },
  "error": null  // 如果调用失败，这里会包含错误信息
}
```

## 流式调用说明

对于流式调用（`stream_complete`），日志会在流式响应完全结束后记录，`response.content` 字段包含累积的完整内容。

## 查看日志

### 查看最近的调用

```bash
tail -f logs/llm_calls/llm_calls.jsonl
```

### 格式化查看

```bash
cat logs/llm_calls/llm_calls.jsonl | jq '.'
```

### 统计调用次数

```bash
wc -l logs/llm_calls/llm_calls.jsonl
```

### 查看特定类型的调用

```bash
# 查看所有流式调用
cat logs/llm_calls/llm_calls.jsonl | jq 'select(.call_type == "stream_complete")'

# 查看所有失败的调用
cat logs/llm_calls/llm_calls.jsonl | jq 'select(.error != null)'
```

### 分析响应长度

```bash
cat logs/llm_calls/llm_calls.jsonl | jq '.response.content | length'
```

## 配置

日志记录器在应用启动时自动初始化，无需额外配置。如需修改日志文件路径，可以在 `src/relic_backend/main.py` 中修改：

```python
llm_log_dir = Path("./logs/llm_calls")  # 修改这里
llm_call_logger = LLMCallLogger(llm_log_dir / "llm_calls.jsonl")
```

## 注意事项

1. **日志文件会持续增长**：建议定期清理或归档旧日志
2. **包含敏感信息**：日志中包含完整的请求和响应内容，请妥善保管
3. **性能影响**：日志记录是同步写入的，但对性能影响很小
4. **错误处理**：即使日志写入失败，也不会影响 LLM 调用本身

## 示例：Python 脚本分析日志

### 使用内置分析工具

项目提供了一个便捷的日志分析脚本：

```bash
# 分析默认日志文件
poetry run python scripts/analyze_llm_logs.py

# 分析指定日志文件
poetry run python scripts/analyze_llm_logs.py logs/llm_calls/llm_calls.jsonl
```

分析报告包含：
- 总调用次数和成功/失败统计
- 调用类型分布（complete vs stream_complete）
- 模型类型分布
- 响应和请求的统计信息
- 时间范围
- 最近的错误详情

### 自定义分析脚本

```python
import json
from pathlib import Path
from collections import Counter

log_file = Path("logs/llm_calls/llm_calls.jsonl")

# 统计调用类型
call_types = Counter()
total_tokens = 0

with log_file.open("r", encoding="utf-8") as f:
    for line in f:
        entry = json.loads(line)
        call_types[entry["call_type"]] += 1
        total_tokens += len(entry["response"]["content"])

print(f"调用统计: {dict(call_types)}")
print(f"总响应字符数: {total_tokens}")
```
