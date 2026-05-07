
1. 协议基础约定
- 传输格式：JSON
- 连接地址：ws://domain/ws/chat/{session_id}
- 必带参数：token 或 device_id (用于身份校验)
  

---

2. 客户端 -> 服务端 (C2S)

这是用户发出的操作指令。

A. 发送普通消息 / @方向消息
{
    "type": "chat",
    "data": {
        "content": "@越王勾践剑 你是怎么来到这里的？", 
        "mentions": {
            "type": "relic", // relic 或 tool
            "target_id": "relic_001" // 被@的ID，如果是tool则是 tool_id
        },
        "reply_to": "msg_001" // (可选) 针对某条消息的回报
    }
}

B. 触发工具调用 (快捷方式)
注：虽然可以通过 chat 里的 mentions 触发，但也可以设计专用类型。
{
    "type": "tool_call",
    "data": {
        "tool_id": "t_image_gen",
        "params": {
            "prompt": "复原这把剑在战场上的样子"
        }
    }
}


---

3. 服务端 -> 客户端 (S2C)

这是最复杂的部分，因为后端要推送多种状态。

A. 流式文本返回 (Streaming Message)
这是最核心的消息包，用于展示 AI 逐字吐字的效果。
{
    "type": "chat_stream",
    "data": {
        "message_id": "msg_999", // 同一消息 ID 保持一致
        "relic_id": "relic_001", // 明确哪个文物在说话
        "content_delta": "我",   // 本次推送的内容增量
        "is_final": false        // 是否结束
    }
}

B. 工具处理状态 (Tool Status)
因为生图等工具可能需要 5-10 秒，必须有中间状态提示。
{
    "type": "tool_response",
    "data": {
        "tool_id": "t_image_gen",
        "status": "processing", // processing, success, error
        "message": "正在调色，请稍候...",
        "result": {
            "url": "https://...", // status 为 success 时返回
            "caption": "复原图生成完毕"
        }
    }
}

C. 智能推荐拉群 (Suggestion)
Agent 思考后，主动建议开启新群聊或加入新成员。
{
    "type": "suggestion",
    "data": {
        "suggest_type": "new_group", // 开启新群聊
        "topic": "吴越争霸：剑与矛的宿命",
        "relic_ids": ["relic_001", "relic_002"],
        "reason": "刚才提到了战争，要不要听听当年的对手怎么说？"
    }
}

D. 状态同步 (Events)
用于同步静默状态，增强互动感。
{
    "type": "status_event",
    "data": {
        "event": "typing", // 正在输入
        "relic_id": "relic_002"
    }
}


---

4. 重点场景 Review (核心追问)

Q1: 如果用户 @工具 "文生图"，后端怎么处理？
1. C2S: 用户发送 @文生图 复原古代风景。
2. S2C: 后端立即推送一个 chat_stream，告知用户：“好嘞，我这就为你画图...”（增强反馈感）。
3. Task: 后端启动异步任务去调用生图 API。
4. S2C: 后端发送 tool_response (status: processing)。
5. S2C: 任务完成后，发送 tool_response (status: success, url: "...")。
  
Q2: 如果多 Agent 抢着说话怎么办？
- Orchestrator（编排器）角色：后端需要一个逻辑层。当用户发消息后，编排器决定：
  - 如果是 @某人，只唤起那一个 Agent。
  - 如果是普通提问，根据 Prompt 权重（比如勾践剑性格傲娇，遇到战争话题抢答权重高）动态生成一个队列。
  - WS 实现：后端按顺序发送两个 chat_stream 包。前端根据 relic_id 渲染出两个气泡。
    
Q3: session_id 丢失了怎么办？
- WS 连接时如果断开，前端需要持有当前的 session_id 尝试重连。
- 重连成功后，前端应通过 REST API GET /v1/sessions/{id}/messages 拉取缺失的消息，而不是重走一遍 WS 的所有历史。
  
