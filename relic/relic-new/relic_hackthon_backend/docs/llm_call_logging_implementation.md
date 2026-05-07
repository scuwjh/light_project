# LLM 调用日志功能实现总结

## 实现内容

### 1. 核心组件

#### LLMCallLogger (src/relic_backend/llm/logger.py)
- 负责将 LLM 调用记录写入 JSONL 文件
- 支持记录请求参数、响应内容、错误信息
- 自动创建日志目录

#### CharaboardV1LLMClient 增强 (src/relic_backend/llm/client.py)
- 在 `complete()` 方法中集成日志记录
- 在 `stream_complete()` 方法中集成流式调用日志记录
- 流式调用会在流结束后记录完整的累积内容
- 错误情况也会被记录

### 2. 应用集成 (src/relic_backend/main.py)
- 在应用启动时初始化 LLMCallLogger
- 将 logger 实例传递给 LLM 客户端
- 日志文件位置: `./logs/llm_calls/llm_calls.jsonl`

### 3. 工具和文档

#### 分析工具 (scripts/analyze_llm_logs.py)
- 统计调用次数、类型分布
- 分析响应长度、请求长度
- 显示错误详情
- 时间范围分析

#### 文档
- `docs/llm_call_logging.md`: 详细使用文档
- `docs/llm_call_logging_examples.json`: 日志格式示例
- `README.md`: 功能说明

#### 测试 (tests/unit/test_llm_logger.py)
- 基本日志记录测试
- 流式调用测试
- 错误记录测试
- 多次调用测试

## 日志格式

每条日志是一个 JSON 对象，包含：
- `timestamp`: ISO 8601 格式的时间戳
- `call_type`: "complete" 或 "stream_complete"
- `request`: 完整的请求参数
- `response`: 响应内容（流式调用会累积完整内容）
- `error`: 错误信息（如果有）

## 使用方式

### 查看日志
```bash
# 实时查看
tail -f logs/llm_calls/llm_calls.jsonl

# 格式化查看
cat logs/llm_calls/llm_calls.jsonl | jq '.'
```

### 分析日志
```bash
poetry run python scripts/analyze_llm_logs.py
```

## 特性

✅ 自动记录所有 LLM 调用
✅ 支持普通调用和流式调用
✅ 记录完整的请求和响应
✅ 记录错误信息
✅ 不影响 LLM 调用本身（即使日志写入失败）
✅ 提供分析工具
✅ 完整的单元测试覆盖

## 注意事项

1. **日志文件会持续增长**，建议定期清理或归档
2. **包含敏感信息**，请妥善保管日志文件
3. **性能影响极小**，日志写入是同步的但很快
4. **错误容错**，日志写入失败不会影响 LLM 调用

## 文件清单

```
src/relic_backend/llm/
├── logger.py                    # 日志记录器
└── client.py                    # LLM 客户端（已增强）

src/relic_backend/
└── main.py                      # 应用入口（已集成）

tests/unit/
└── test_llm_logger.py          # 单元测试

scripts/
└── analyze_llm_logs.py         # 日志分析工具

docs/
├── llm_call_logging.md         # 使用文档
└── llm_call_logging_examples.json  # 示例

logs/llm_calls/
└── llm_calls.jsonl             # 日志文件（运行时生成）
```

## 测试结果

所有测试通过：
```
tests/unit/test_llm_logger.py::test_llm_call_logger_basic PASSED
tests/unit/test_llm_logger.py::test_llm_call_logger_stream PASSED
tests/unit/test_llm_logger.py::test_llm_call_logger_error PASSED
tests/unit/test_llm_logger.py::test_llm_call_logger_multiple_calls PASSED
```

代码质量检查通过：
```
poetry run ruff check src/relic_backend/
All checks passed!
```
