# LLM 调用日志 - 快速参考

## 📁 日志位置
```
./logs/llm_calls/llm_calls.jsonl
```

## 🔍 快速查看

### 实时监控
```bash
tail -f logs/llm_calls/llm_calls.jsonl
```

### 格式化查看
```bash
cat logs/llm_calls/llm_calls.jsonl | jq '.'
```

### 统计分析
```bash
poetry run python scripts/analyze_llm_logs.py
```

## 📊 常用查询

### 查看最近 10 条
```bash
tail -10 logs/llm_calls/llm_calls.jsonl | jq '.'
```

### 查看所有错误
```bash
cat logs/llm_calls/llm_calls.jsonl | jq 'select(.error != null)'
```

### 查看流式调用
```bash
cat logs/llm_calls/llm_calls.jsonl | jq 'select(.call_type == "stream_complete")'
```

### 统计调用次数
```bash
wc -l logs/llm_calls/llm_calls.jsonl
```

### 查看响应长度
```bash
cat logs/llm_calls/llm_calls.jsonl | jq '.response.content | length'
```

## 📝 日志字段

| 字段 | 说明 |
|------|------|
| `timestamp` | 调用时间 (ISO 8601) |
| `call_type` | 调用类型 (complete/stream_complete) |
| `request.gpt_type` | 模型类型 |
| `request.messages` | 输入消息列表 |
| `request.temperature` | 温度参数 |
| `request.max_tokens` | 最大 token 数 |
| `response.content` | 响应内容 |
| `error` | 错误信息（如果有） |

## 🧹 日志维护

### 清空日志
```bash
> logs/llm_calls/llm_calls.jsonl
```

### 归档日志
```bash
mv logs/llm_calls/llm_calls.jsonl logs/llm_calls/llm_calls_$(date +%Y%m%d).jsonl
```

### 压缩旧日志
```bash
gzip logs/llm_calls/llm_calls_*.jsonl
```

## 🔗 相关文档

- 详细文档: [docs/llm_call_logging.md](llm_call_logging.md)
- 实现说明: [docs/llm_call_logging_implementation.md](llm_call_logging_implementation.md)
- 示例格式: [docs/llm_call_logging_examples.json](llm_call_logging_examples.json)
