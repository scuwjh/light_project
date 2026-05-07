#!/bin/bash

# --- 配置区 -------------------------------------------------
# 请替换成你的飞书机器人 Webhook 地址
WEBHOOK_URL="https://open.feishu.cn/open-apis/bot/v2/hook/4cf4d92a-c034-436f-a650-ffaa7d1ff887"

# 消息内容
HOSTNAME=$(hostname)
CURRENT_TIME=$(date '+%Y-%m-%d %H:%M:%S')
MESSAGE_CONTENT="✅ vLLM 测试已完成\n\n🖥️ 服务器: ${HOSTNAME}\n⏰ 完成时间: ${CURRENT_TIME}"

# --- 发送消息 ------------------------------------------------
echo "正在发送飞书通知..."

# 构造符合飞书格式的 JSON 数据
# 注意：这里使用的是 "text" 类型的消息
JSON_DATA=$(cat <<EOF
{
    "msg_type": "text",
    "content": {
        "text": "${MESSAGE_CONTENT}"
    }
}
EOF
)

# 使用 curl 发送 POST 请求
HTTP_RESPONSE=$(curl -s -X POST \
    -H "Content-Type: application/json" \
    -d "${JSON_DATA}" \
    "${WEBHOOK_URL}")

# 检查飞书 API 的返回结果
if echo "${HTTP_RESPONSE}" | grep -q '"code":0'; then
    echo "✅ 通知发送成功！"
else
    echo "❌ 通知发送失败。"
    echo "飞书 API 返回: ${HTTP_RESPONSE}"
fi