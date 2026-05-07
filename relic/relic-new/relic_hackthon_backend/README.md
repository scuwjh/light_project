# relic_hackthon_backend

## 功能特性

### LLM 调用日志记录

所有 LLM 接口调用（包括普通调用和流式调用）的输入输出都会自动记录到 JSONL 文件中。

- **日志文件位置**: `./logs/llm_calls/llm_calls.jsonl`
- **日志格式**: 每行一个 JSON 对象，包含时间戳、请求参数、响应内容和错误信息
- **详细文档**: 参见 [docs/llm_call_logging.md](docs/llm_call_logging.md)

## 环境变量

以下变量用于模型网关接入（均从环境变量读取，不在代码中写死密钥）：

- `CHARABOARD_API_KEY`
- `CHARABOARD_BASE_URL`（默认 `https://api-chat.charaboard.com`）
- `CHARABOARD_APP_ID`（默认 `4`）
- `CHARABOARD_PLATFORM_ID`（默认 `5`）
- `CHARABOARD_QUALITY`（默认 `speed`）
- `CHARABOARD_MAX_TIME`（可选，秒）
- `CHARABOARD_TIMEOUT_SECONDS`（默认 `180`，LLM 请求超时时间）
- `LLM_IDENTIFY_GPT_TYPE`
- `LLM_SINGLE_CHAT_GPT_TYPE`
- `LLM_STAGE_MANAGER_GPT_TYPE`
- `AUTO_TURN_MAX_STEPS`（默认 `3`）
- `AUTO_TURN_COOLDOWN_MS`（默认 `1000`，当前用于配置约定）

## 节点调用约定

- 文物识别（带图片 `base64`）：`/v2/chat/completions`（多模态）
- 单聊回复与连续说话控制器：`/v1/chat/completions`（文本）
