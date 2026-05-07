# WebSocket 调度决策事件设计文档

**日期**: 2026-02-26
**功能**: 在 WebSocket 协议中新增调度决策事件，方便前端联调问题

## 概述

在 WebSocket 消息流中添加 `dispatch_decision` 事件类型，将调度器的决策结果实时发送给前端。这样前端开发者可以清楚地看到每次对话时系统是如何决策的，便于调试和问题排查。

## 需求背景

- 前端开发者需要了解调度器的决策逻辑
- 调试时需要知道为什么某个文物被选中回复
- 需要查看连续发言次数、置信度等调试信息
- 便于排查文物未按预期回复的问题

## 设计方案

### 事件协议设计

#### 新增事件类型：`dispatch_decision`

**事件结构：**
```json
{
  "type": "dispatch_decision",
  "data": {
    "mode": "agent",
    "target_id": "relic_001",
    "confidence": 0.9,
    "reason": "用户显式 @ 文物",
    "continuous_turns": 2,
    "trigger": "user_message"
  }
}
```

**字段说明：**

| 字段 | 类型 | 说明 | 可能值 |
|------|------|------|--------|
| `mode` | string | 调度模式 | "agent" / "tool" / "none" |
| `target_id` | string \| null | 被选中的文物或工具ID | mode=none时为null |
| `confidence` | float | 决策置信度 | 0.0 - 1.0 |
| `reason` | string | 决策原因（人类可读） | 如"用户显式 @ 文物" |
| `continuous_turns` | int | 当前连续发言次数 | 0 - MAX_CONTINUOUS_AGENT_TURNS |
| `trigger` | string | 触发来源 | "user_message" / "auto_continue" |

**mode 说明：**
- `agent`: 选中某个文物回复
- `tool`: 选中某个工具执行
- `none`: 不需要回复，停止对话

#### 发送时机

**在以下两个位置发送：**

1. **用户消息触发的调度**
   - 位置：`handle_chat` 方法中，调用 `dispatcher.decide()` 之后
   - 时机：在文物开始回复之前（`status_event` 之前）

2. **自动继续对话触发的调度**
   - 位置：`_auto_continue_conversation` 方法中，调用 `dispatcher.decide()` 之后
   - 时机：在下一个文物开始回复之前

#### 消息流示例

**用户发送消息后的完整消息流：**

```
1. dispatch_decision (调度决策)
   {
     "type": "dispatch_decision",
     "data": {
       "mode": "agent",
       "target_id": "relic_001",
       "confidence": 1.0,
       "reason": "用户显式 @ 文物",
       "continuous_turns": 0,
       "trigger": "user_message"
     }
   }

2. status_event (文物开始输入)
   {
     "type": "status_event",
     "data": {"event": "typing", "relic_id": "relic_001"}
   }

3. chat_stream (流式返回内容)
   {
     "type": "chat_stream",
     "data": {
       "message_id": "msg_abc123",
       "relic_id": "relic_001",
       "content_delta": "你好",
       "is_final": false
     }
   }

4. dispatch_decision (自动继续对话的调度)
   {
     "type": "dispatch_decision",
     "data": {
       "mode": "agent",
       "target_id": "relic_002",
       "confidence": 0.9,
       "reason": "模型判断该文物最适合接话",
       "continuous_turns": 1,
       "trigger": "auto_continue"
     }
   }

5. status_event (下一个文物开始输入)
   ...
```

### 实现位置

#### 修改文件

**`src/relic_backend/services/chat_service.py`**

需要修改的方法：
1. `handle_chat()` - 用户消息触发的调度
2. `_auto_continue_conversation()` - 自动继续对话的调度

#### 实现逻辑

**在 `handle_chat` 方法中：**

```python
# 调用调度器
decision = self._dispatcher.decide(...)

# 发送调度决策事件
yield {
    "type": "dispatch_decision",
    "data": {
        "mode": decision.mode,
        "target_id": decision.target_id,
        "confidence": decision.confidence,
        "reason": decision.reason,
        "continuous_turns": self._continuous_turns.get(session_id, 0),
        "trigger": "user_message",
    },
}

# 后续处理...
```

**在 `_auto_continue_conversation` 方法中：**

```python
# 调用调度器
decision = self._dispatcher.decide(...)

# 发送调度决策事件
yield {
    "type": "dispatch_decision",
    "data": {
        "mode": decision.mode,
        "target_id": decision.target_id,
        "confidence": decision.confidence,
        "reason": decision.reason,
        "continuous_turns": continuous_turns,
        "trigger": "auto_continue",
    },
}

# 后续处理...
```

### 前端处理建议

**前端可以这样处理该事件：**

```typescript
// 监听 WebSocket 消息
ws.onmessage = (event) => {
  const message = JSON.parse(event.data);

  if (message.type === 'dispatch_decision') {
    const { mode, target_id, confidence, reason, continuous_turns, trigger } = message.data;

    // 开发环境：在控制台显示调度信息
    if (process.env.NODE_ENV === 'development') {
      console.log('[Dispatch]', {
        mode,
        target: target_id,
        confidence,
        reason,
        turns: continuous_turns,
        trigger
      });
    }

    // 或者在 UI 上显示调试面板
    if (debugMode) {
      showDebugPanel({
        mode,
        target_id,
        confidence,
        reason,
        continuous_turns,
        trigger
      });
    }
  }
};
```

**建议的 UI 展示：**
- 在开发者工具面板中显示调度历史
- 用不同颜色标识不同的 mode
- 显示置信度条形图
- 高亮显示被选中的文物

## 优势

1. **调试便利**：前端可以实时看到调度决策过程
2. **问题排查**：快速定位为什么某个文物没有回复
3. **透明度**：了解 Stage Manager 的判断逻辑
4. **性能监控**：观察连续发言次数，判断是否达到上限
5. **独立事件**：不影响现有消息流，前端可选择性处理

## 注意事项

1. **事件顺序**：`dispatch_decision` 总是在对应的 `status_event` 之前发送
2. **mode=none**：当调度结果为 none 时，不会有后续的文物回复事件
3. **性能影响**：每次调度增加一个事件，对性能影响极小
4. **前端兼容**：前端可以忽略该事件，不影响现有功能
5. **生产环境**：建议前端在生产环境中忽略或隐藏该事件

## 测试建议

### 单元测试

测试 `handle_chat` 和 `_auto_continue_conversation` 方法：
- 验证 `dispatch_decision` 事件是否正确生成
- 验证事件中的字段是否完整
- 验证事件发送顺序是否正确

### 集成测试

通过 WebSocket 连接测试：
1. 发送用户消息，验证收到 `dispatch_decision` 事件
2. 验证事件中的 `trigger` 字段为 `user_message`
3. 验证自动继续对话时收到新的 `dispatch_decision` 事件
4. 验证 `trigger` 字段为 `auto_continue`
5. 验证 `continuous_turns` 递增

### 前端测试

1. 在浏览器控制台查看调度事件
2. 验证事件顺序：`dispatch_decision` → `status_event` → `chat_stream`
3. 测试不同的调度场景（@ 文物、自动继续、达到上限）

## 后续扩展

完成基础功能后，可以考虑：

1. **更丰富的调试信息**：
   - 添加候选文物列表
   - 添加 Stage Manager 的原始响应
   - 添加规则匹配详情

2. **可配置开关**：
   - 添加环境变量控制是否发送
   - 生产环境默认关闭

3. **前端调试工具**：
   - 开发专门的调试面板
   - 可视化调度决策树
   - 导出调度历史

4. **性能监控**：
   - 统计各种决策模式的分布
   - 分析置信度分布
   - 监控连续发言次数

## 实施验证

### 测试日期
2026-02-26

### 实施状态
✅ 已完成代码实现

### 实施内容
- ✅ 在 `handle_chat` 方法中添加 `dispatch_decision` 事件（commit: c2e4007）
- ✅ 在 `_auto_continue_conversation` 方法中添加 `dispatch_decision` 事件（commit: 8eca805）
- ✅ 代码通过 ruff 静态检查
- ⏳ 待手动测试验证消息流和字段完整性

### 事件位置
1. **用户消息触发：** `chat_service.py:138-148` - 在 dispatcher.decide() 之后，logger.info 之前
2. **自动继续对话：** `chat_service.py:346-358` - 在 dispatcher.decide() 之后，logger.info 之前

### 预期消息流
```
1. dispatch_decision (trigger="user_message")
2. status_event (event="typing")
3. chat_stream (流式内容)
4. dispatch_decision (trigger="auto_continue")
5. 如果 mode="agent"，继续 status_event 和 chat_stream
```

### 手动测试说明
需要启动应用并使用 WebSocket 客户端测试以下场景：
1. 用户 @ 文物 → 验证 reason 包含 "@ 文物"
2. 文物自动继续对话 → 验证 trigger="auto_continue"
3. 达到连续发言上限 → 验证 mode="none"
