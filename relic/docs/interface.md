1. 通信协议设计 (WebSocket)
    coding 架构设计 websocket 协议
    为了支持“流式输出”、“多 Agent 异步发言”和“主动触发推荐”，建议使用 WebSocket 传递 JSON 报文。
    基本格式：
{
        "type": "message", // message(消息), suggest(推荐拉群), tool_call(工具调用), error
                "session_id": "xxx",
                    "data": {
                                "sender_id": "relic_001", // 文物ID 或 "user"
                                        "sender_name": "越王勾践剑",
                                                "content": "我的剑身镀了一层铬...",
                                                        "is_final": false, // 是否流式结束
                                                                "extra": {} // 存放推荐的文物ID、生成的图片URL等
                                    }
}

---

2. API 接口详解
A. 会话初始化 (Session Lifecycle)
    这部分解决 session_id 的来源。
    1. 识别并开启单聊
    - 接口： POST /api/v1/sessions/identify
    - 功能： 用户上传图片，后端识别文物，创建第一个 Session。
    - 返回：
{
        "session_id": "s_789456",
                "relic_info": {
                            "id": "relic_001",
                                    "name": "越王勾践剑",
                                            "avatar": "https://..."
                                                    },
                    "first_message": "尔等何人，竟敢惊动本王宝剑？"
}
  
2. 手动创建群聊
- 接口： POST /api/v1/sessions/group
- 功能： 用户勾选多个文物主动发起群聊。
- 请求体： {"relic_ids": ["r1", "r2"], "topic": "青铜器的铸造工艺"}
- 返回： {"session_id": "s_group_123"}
  

---

B. 会话列表管理 (CRUD)
    这部分处理用户“返回首页”看到的聊天列表。

    1. 获取聊天列表
    - 接口： GET /api/v1/sessions
    - Header: Authorization: Device-ID-xxx (Hackathon 简单处理，用设备ID模拟用户)
    - 返回：
    [
            {
                        "session_id": "s_789456",
                                    "type": "single",
                                            "title": "与越王勾践剑的对话",
                                                    "last_message": "再会...",
                                                            "updated_at": "2023-10-27 10:00",
                                                                    "relics": [{"id": "r1", "name": "...", "avatar": "..."}]
                                                                            },
                                                                                {
                                                                                            "session_id": "s_group_123",
                                                                                                    "type": "group",
                                                                                                            "title": "绝代双骄：勾践剑 VS 夫差矛",
                                                                                                                    "relics": [...]
                                                                                                                            }
    ]
      
    2. 获取历史聊天记录
    - 接口： GET /api/v1/sessions/{session_id}/messages
    - 功能： 用户点进某个聊天框，加载之前的对话。
      
    3. 删除会话
    - 接口： DELETE /api/v1/sessions/{session_id}
    - 功能： 用户左滑删除某个不感兴趣的对话。
      

    ---

    C. 群聊成员管理 (针对 Agent 主动拉群场景)
    1. 发起群聊 API (核心)
    这个接口通常在用户点击单聊界面中的“接受建议”按钮时调用。
    - 接口地址： POST /api/v1/sessions/group
    - 功能： 根据推荐通过多个文物 ID 和话题，创建一个全新的群聊 Session。
    - 请求体 (Request Body)：
{
        "source_session_id": "s_single_001", // 来源：从哪个单聊里发起的（用于溯源上下文）
                "relic_ids": ["relic_001", "relic_002", "relic_003"], // 勾选的文物ID列表
                    "topic": "春秋战国的铸剑美学", // Agent 推荐的或者用户选定的群聊主题
                        "init_context": "刚才用户在聊关于越王勾践剑的锋利程度，现在大家聚在一起讨论工艺。" // 可选：传递之前的聊天语境
}
- 返回体 (Response Body)：
{
        "session_id": "s_group_999", // 新生成的群聊ID
                "topic": "春秋战国的铸剑美学",
                    "members": [
                                {"id": "relic_001", "name": "越王勾践剑", "avatar": "..."},
                            {"id": "relic_002", "name": "吴王夫差矛", "avatar": "..."},
                                    {"id": "relic_003", "name": "秦始皇陵铜车马", "avatar": "..."}
            ]
}
2. 向现有群聊添加文物 (拉群建议确认)
    - 接口： POST /api/v1/sessions/{session_id}/members
    - 功能： 当 Agent 建议“要不要把 XX 叫进来”时，用户点“确定”，将会话从“单聊”升级为“群聊”
    - 请求体： {"relic_id": "relic_005"}

    D.  群聊中的 @ 功能

    ---
    1. 获取 @ 候选列表 API
    前端在监听到用户输入 @ 符号时，调用此接口。
    - 接口地址： GET /api/v1/sessions/{session_id}/mention_options
    - 功能： 返回当前群聊中可以 @ 的成员和可以触发的工具指令。
    - 返回体 (Response Body)：
{
        "relics": [
                    {
                                    "relic_id": "relic_001",
                                                    "name": "越王勾践剑",
                                                                "avatar": "...",
                                                                            "description": "点击与之定向对话"
                                                                                        },
                    {
                                    "relic_id": "relic_002",
                                                "name": "吴王夫差矛",
                                                            "avatar": "...",
                                                                        "description": "点击与之定向对话"
                                                                                    }
            ],
                "tools": [
                            {
                                            "tool_id": "t_image_gen",
                                                        "name": "文物复原图",
                                                                    "command": "文生图", // 用户看到的指令，如 @文生图
                                                                                "description": "描述细节，由AI生成文物的复原渲染图",
                                                                                            "example": "@文生图 剑身布满黑色菱形花纹的样子"
                                                                                                        },
                        {
                                        "tool_id": "t_history_trace",
                                                    "name": "历史溯源",
                                                                "command": "看地图",
                                                                            "description": "展示该文物在历史版图上的流转路径",
                                                                                        "example": "@看地图 文物出土位置"
                                                                                                    }
                ]
}

---
2. 后端对 @ 消息的处理逻辑
当用户通过 WebSocket 发送形如 @{name} {content} 的消息时，后端需要一个 Dispatcher (分发器) 进行解析。
情况 A：@文物 (定向对话)
    - 解析逻辑： 提取 relic_id。
    - 调度： 在 Multi-Agent 架构中，强制指派该 relic_id 对应的 Agent 进行下一轮发言，不再由 Orchestrator 随机分配。
    - Prompt 调整： 在发送给 LLM 的 Payload 中标记：User is specifically asking you...。
    情况 B：@工具 (触发功能)
    - 解析逻辑： 识别指令（如 文生图）。
    - 动作： 
      1. 提取指令后的关键词（prompt）。
        2. 后端调用 Tool Service（如 DALL-E 3 或 Stable Diffusion API）。
          3. WS 返回过程消息： {"type": "status", "content": "正在为您绘制复原图..."}。
            4. WS 返回结果消息：
{
        "type": "tool_result",
                "data": {
                            "tool_id": "t_image_gen",
                                    "image_url": "https://...",
                                            "caption": "根据您的描述，越王勾践剑在2000年前的复原形态如下。"
                                                    }
}

---

3. 后端处理逻辑逻辑流 (以单聊触发拉群为例)

    1. 用户通过 WS 发送消息： {"type":"message", "content":"你是怎么做出来的？"}。
    2. 后端 Agent 处理：
      - 调用 LLM 生成回答。
        - 判断逻辑： 检查上下文，发现适合引出“吴王夫差矛”。
        3. WS 返回回答： {"type":"message", "content":"我是经过高温淬火..."}。
        4. WS 发起推荐 (紧接着推送)：
{
        "type": "suggest",
                "data": {
                            "relic_id": "relic_002",
                                    "relic_name": "吴王夫差矛",
                                            "reason": "刚才提到了淬火工艺，我的老对手夫差矛也有独特的工艺，要叫他来聊聊吗？"
                                                    }
}
5. 用户操作： 前端弹窗，用户点“拉他进来”。
6. 前端调用 API： POST /api/v1/sessions/{id}/members。
7. 后端更新 Session 状态： 将该 Session 标记为 group 型，并在 DB 中关联 relic_002。
8. 后端触发新 Agent 开场： 夫差矛加入，WS 推送一条“夫差矛进群”的消息。
  

---

4. 重点注意项 (给后端开发的建议)

    1. 静默 ID 分配： 每一个文物在你的数据库里必须有唯一的 relic_id。
    2. 上下文隔离： 虽然是同一个用户，但 single_chat_1 和 group_chat_1 的大模型 Memory 必须通过 session_id 严格隔离。
    3. 头像异步： 图片生成（V2P）接口如果是 identify 的一部分，建议 identify 先返回基础信息，头像字段给个 null 或 generating，稍后通过另一接口或 WS 推送。
      
