# 文物邀请功能设计文档

**日期**: 2026-02-26
**功能**: 文物在群聊中邀请其他文物加入讨论

## 概述

在文物群聊中，允许某个文物在对话中自然提及想邀请其他文物加入讨论。调度器（Stage Manager）识别到邀请意图后，通过 WebSocket 发送邀请事件给前端，前端弹窗确认，用户同意后添加新文物到群聊并让新文物做自我介绍。

## 需求背景

- 当前文物群聊只能通过前端手动添加成员
- 希望文物能自然地在对话中提及其他文物，增加互动性
- 需要用户确认才能添加，保护用户体验
- 拒绝后需要继续调度对话

## 设计方案

### 核心流程

```
1. 文物在对话中提及另一个文物
2. 调度器分析 → 识别邀请意图 → 返回 invitation 信息
3. ChatService 发送 WebSocket invitation 事件
4. 前端弹窗 → 用户同意/拒绝 → 调用 respond 接口
5. 后端处理：
   ├─ 同意：
   │   ├─ 记录系统消息："清余省花鸟图轴邀请了清乾隆粉彩九桃天球瓶"
   │   ├─ 检查文物是否在数据库中
   │   ├─ 不存在 → LLM 生成文物信息 → 保存到数据库
   │   ├─ 添加到 session 成员
   │   └─ 调度器调度新文物发言
   │
   └─ 拒绝：
       ├─ 记录系统消息："清余省花鸟图轴邀请清乾隆粉彩九桃天球瓶（已拒绝）"
       └─ 调度器再次决策 → 决定由哪个文物继续说话
```

### 1. 调度器扩展

#### 1.1 Decision 数据结构扩展

```python
from dataclasses import dataclass
from typing import Optional

@dataclass
class InvitationIntent:
    inviter_id: str           # 邀请者文物ID
    inviter_name: str         # 邀请者名称
    target_relic_name: str    # 被邀请文物名称
    reason: str              # 邀请理由

@dataclass
class Decision:
    mode: str                         # "agent" / "tool" / "none"
    target_id: str | None
    confidence: float
    reason: str
    invitation: Optional[InvitationIntent] = None  # 新增：邀请意图
```

#### 1.2 Stage Manager Prompt 扩展

在现有 prompt 基础上增加邀请识别指令：

```
## 额外任务
如果当前文物在对话中提到想邀请其他文物加入讨论，请在 invitation 字段中说明：
- inviter_name: 当前文物名称
- target_relic_name: 想邀请的文物名称（完整名称）
- reason: 为什么要邀请他（简短理由）

如果没有人想邀请其他文物，invitation 字段留空。
```

### 2. WebSocket 协议

#### 2.1 新增事件：invitation

```json
{
  "type": "invitation",
  "data": {
    "invitation_id": "inv_abc123",
    "inviter_id": "relic_001",
    "inviter_name": "清余省花鸟图轴",
    "target_relic_name": "清乾隆粉彩九桃天球瓶",
    "reason": "他对粉彩工艺很有研究，可以分享见解"
  }
}
```

**字段说明：**

| 字段 | 类型 | 说明 |
|------|------|------|
| invitation_id | string | 邀请唯一标识，用于后续接口确认 |
| inviter_id | string | 邀请者文物ID |
| inviter_name | string | 邀请者名称 |
| target_relic_name | string | 被邀请文物名称 |
| reason | string | 邀请理由 |

#### 2.2 消息流示例

```
1. dispatch_decision - 调度器决策（mode=agent）
2. status_event - 文物开始输入
3. chat_stream - 文物回复（包含邀请意图）
4. dispatch_decision - 调度器识别到邀请
5. invitation - 发送邀请事件给前端
   [前端弹窗等待用户确认]
6. 用户同意/拒绝 → 调用 respond 接口
7. system_message - 记录邀请结果
8. dispatch_decision - 调度器决定下一个发言文物
   [如果同意，新文物发言]
   [如果拒绝，其他文物继续]
```

### 3. API 接口设计

#### 3.1 邀请响应接口

```
POST /sessions/{session_id}/invitations/{invitation_id}/respond
```

**请求体：**
```json
{
  "action": "accept" | "reject"
}
```

**响应（同意）：**
```json
{
  "success": true,
  "action": "accept",
  "new_member": {
    "relic_id": "relic_new_001",
    "relic_name": "清乾隆粉彩九桃天球瓶"
  }
}
```

**响应（拒绝）：**
```json
{
  "success": true,
  "action": "reject"
}
```

**错误响应：**
```json
{
  "success": false,
  "error": {
    "code": "INVALID_INVITATION",
    "message": "邀请已过期或不存在"
  }
}
```

### 4. 新文物信息生成

#### 4.1 场景

当用户同意邀请，但被邀请文物不在数据库中时，需要调用 LLM 生成文物信息。

#### 4.2 Prompt 设计

参考现有文物识别 prompt，稍微修改输入方式：

```
请你根据文物名称生成该文物的基础信息。

## 文物名称
{relic_name}

## 输出要求
请根据文物名称推断其相关信息，输出以下字段：
- title: 文物名称
- subtitle: 10-20字的文物副标题（体现文物特色）
- epoch: 所属时代（如：清代、唐代、商代等）
- location: 现藏地（如：中国国家博物馆等，不确定可填空字符串）
- extended_info: 扩展信息（markdown格式，包含文物特色、工艺价值等）

示例输出：
{"title": "清乾隆粉彩九桃天球瓶", "subtitle": "清代乾隆粉彩瓷登峰造极之作", "epoch": "清代", "location": "故宫博物院", "extended_info": "..."}
```

#### 4.3 保存到数据库

生成的文物信息保存到 `relic_profiles` 表：

| 字段 | 来源 |
|------|------|
| relic_id | 生成的 UUID |
| name | LLM 返回的 title |
| avatar | 默认头像 |
| first_message | LLM 生成的自我介绍 |
| personality | 根据时代/类型推断的性格 |
| topics_json | 根据 extended_info 提取话题 |
| keywords_json | 根据文物特点提取关键词 |

### 5. 拒绝后的调度逻辑

当用户拒绝邀请时：

1. 记录系统消息到数据库：
   ```
   sender_id: "system"
   sender_name: "系统"
   content: "清余省花鸟图轴邀请清乾隆粉彩九桃天球瓶（已拒绝）"
   message_type: "system"
   ```

2. 调度器再次决策：
   - 调用 dispatcher.decide()
   - 传入上下文：包含"邀请被拒绝"的状态
   - 调度器决定下一个发言文物（或结束对话）

### 6. 前端联调文档

#### 6.1 WebSocket 事件监听

```javascript
const ws = new WebSocket('ws://localhost:8000/ws/chat/{session_id}?device_id={device_id}');

ws.onmessage = (event) => {
  const message = JSON.parse(event.data);

  if (message.type === 'invitation') {
    const data = message.data;
    // 弹窗确认
    showInvitationModal({
      invitationId: data.invitation_id,
      inviterName: data.inviter_name,
      targetRelicName: data.target_relic_name,
      reason: data.reason
    });
  }
};

function showInvitationModal(invitation) {
  // 显示确认弹窗
  const confirmed = confirm(
    `${invitation.inviterName} 邀请了 ${invitation.targetRelicName} 加入讨论\n` +
    `理由：${invitation.reason}\n\n` +
    `是否同意？`
  );

  // 调用接口反馈
  fetch(`/api/v1/sessions/${sessionId}/invitations/${invitation.invitationId}/respond`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      action: confirmed ? 'accept' : 'reject'
    })
  });
}
```

#### 6.2 完整联调测试步骤

##### 测试场景：文物邀请其他文物

1. **启动后端服务**
   ```bash
   poetry run uvicorn relic_backend.main:app --reload
   ```

2. **创建群聊会话**（包含至少 2 个文物）
   ```bash
   curl -X POST "http://localhost:8000/api/v1/sessions/group" \
     -H "Device-ID: test_device" \
     -H "Content-Type: application/json" \
     -d '{"relic_ids": ["relic_001", "relic_002"], "topic": "测试文物邀请"}'
   ```
   预期返回：
   ```json
   {
     "session_id": "session_xxx",
     "topic": "测试文物邀请",
     "members": [...]
   }
   ```

3. **WebSocket 连接**
   ```javascript
   const ws = new WebSocket('ws://localhost:8000/ws/chat/session_xxx?device_id=test_device');

   ws.onmessage = (event) => {
     const msg = JSON.parse(event.data);
     console.log('[WS]', msg.type, msg.data);

     if (msg.type === 'invitation') {
       // 保存 invitation_id，调用响应接口
       handleInvitation(msg.data);
     }
   };
   ```

4. **发送用户消息**，诱导文物提及另一个文物
   - 发送消息如："你觉得谁可以加入讨论？"
   - 或发送与某文物相关的话题，等待当前文物主动提及想邀请其他文物

5. **观察 WebSocket 收到 `invitation` 事件**
   ```json
   {
     "type": "invitation",
     "data": {
       "invitation_id": "inv_abc123",
       "inviter_id": "relic_001",
       "inviter_name": "清余省花鸟图轴",
       "target_relic_name": "清乾隆粉彩九桃天球瓶",
       "reason": "他对粉彩工艺很有研究"
     }
   }
   ```

6. **调用响应接口**

   **同意邀请：**
   ```bash
   curl -X POST "http://localhost:8000/api/v1/sessions/session_xxx/invitations/inv_abc123/respond" \
     -H "Content-Type: application/json" \
     -d '{"action": "accept"}'
   ```
   预期返回：
   ```json
   {
     "success": true,
     "action": "accept",
     "new_member": {
       "id": "relic_new_001",
       "name": "清乾隆粉彩九桃天球瓶",
       "avatar": "..."
     }
   }
   ```

   **拒绝邀请：**
   ```bash
   curl -X POST "http://localhost:8000/api/v1/sessions/session_xxx/invitations/inv_abc123/respond" \
     -H "Content-Type: application/json" \
     -d '{"action": "reject"}'
   ```
   预期返回：
   ```json
   {
     "success": true,
     "action": "reject",
     "new_member": null
   }
   ```

7. **验证结果**

   - **同意后**：
     - WebSocket 收到 `system` 类型消息："xxx加入群聊，向各位问好。"
     - 新文物自动发言做自我介绍
     - 成员列表增加新文物

   - **拒绝后**：
     - WebSocket 收到 `system` 类型消息："xxx邀请了xxx（已拒绝）"
     - 调度器继续调度，其他文物继续发言

##### 测试检查点

| 检查点 | 预期结果 |
|--------|---------|
| 文物回复中提及另一个文物 | LLM 能识别到邀请意图 |
| WebSocket 收到 invitation 事件 | 包含 invitation_id、inviter_name、target_relic_name、reason |
| accept 接口返回 | new_member 包含新文物信息 |
| reject 接口返回 | new_member 为 null |
| 新文物加入群聊 | 成员列表包含新文物，系统消息记录 |
| 拒绝后继续对话 | 调度器正常调度其他文物发言 |

## 注意事项

1. **邀请过期**：invitation_id 设置有效期（如 5 分钟），过期后前端调用 respond 接口返回错误
2. **重复邀请**：防止同一邀请被多次处理，respond 接口调用后标记为已处理
3. **文物已存在**：如果被邀请文物已在数据库中，直接添加成员，不需要调用 LLM
4. **调度器决策**：拒绝后调度器决策时，需要传入"邀请被拒绝"的上下文，避免再次触发同一邀请

## 后续扩展

1. **自动邀请**：增加配置项，可以选择不需要用户确认自动邀请
2. **邀请历史**：记录所有邀请历史，前端可以查看
3. **多文物邀请**：支持一次邀请多个文物
