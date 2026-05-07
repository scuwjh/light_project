接入 charaboard 文档

接入相关的文档链接：
https://charaboard.com/docs/text/v3-api-guide
https://charaboard.com/docs/text/tool-call-api-guide
https://charaboard.com/docs/text/api-guide

部分网页内容可能已经在 @docs/ 中下载保存好了，如果没有的话你可以重新读取一下然后保存到 @docs/ 中。

密钥与 Cookie 不要写入仓库，请统一通过环境变量注入：

- `CHARABOARD_API_KEY`
- `CHARABOARD_BASE_URL`（默认 `https://api-chat.charaboard.com`）
- `CHARABOARD_APP_ID`
- `CHARABOARD_PLATFORM_ID`
- `CHARABOARD_QUALITY`
- `CHARABOARD_MAX_TIME`
- `LLM_IDENTIFY_GPT_TYPE`
- `LLM_SINGLE_CHAT_GPT_TYPE`
- `LLM_STAGE_MANAGER_GPT_TYPE`

这个网关调用与 OpenAI SDK 有兼容差异，接入前需按文档核对请求头和 `gpt_type` 参数。
