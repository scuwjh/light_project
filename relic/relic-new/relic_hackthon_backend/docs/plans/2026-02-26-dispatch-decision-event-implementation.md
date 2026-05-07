# WebSocket 调度决策事件实施计划

> **For Claude:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task.

**Goal:** 在 WebSocket 消息流中添加 `dispatch_decision` 事件，将调度器决策结果发送给前端

**Architecture:** 在 `handle_chat` 和 `_auto_continue_conversation` 方法中，调度决策后立即 yield 新的 `dispatch_decision` 事件，包含 mode、target_id、confidence、reason、continuous_turns、trigger 等信息

**Tech Stack:** Python 3.11+, FastAPI WebSocket, 现有调度器架构

---

## Task 1: 在 handle_chat 中添加调度决策事件

**Files:**
- Modify: `src/relic_backend/services/chat_service.py:127-144`

**Step 1: 在调度决策后添加事件发送**

在 `handle_chat` 方法中，`decision = self._dispatcher.decide(...)` 之后，`logger.info` 之前添加：

```python
        decision = self._dispatcher.decide(
            event={"type": "chat", "data": {"content": content, "mentions": mentions}},
            context={
                "last_user_content": content,
                "candidate_agents": candidate_agents,
                "candidate_agents_metadata": self._build_candidate_metadata(candidate_agents),
                "recent_messages": self._build_recent_messages(session_messages),
                "continuous_agent_turns": self._continuous_turns.get(session_id, 0),
                "forced_speaker_id": forced_speaker_id,
            },
        )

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

        logger.info(
            "handle_chat decision: session_id=%s mode=%s target_id=%s reason=%s",
            session_id,
            decision.mode,
            decision.target_id,
            decision.reason,
        )
```

**Step 2: 运行静态检查**

```bash
poetry run ruff check src/relic_backend/services/chat_service.py
```

Expected: 无错误

**Step 3: Commit**

```bash
git add src/relic_backend/services/chat_service.py
git commit -m "feat(ws): 在用户消息调度后发送 dispatch_decision 事件"
```

---

## Task 2: 在 _auto_continue_conversation 中添加调度决策事件

**Files:**
- Modify: `src/relic_backend/services/chat_service.py:320-350`

**Step 1: 在自动继续对话的调度决策后添加事件发送**

在 `_auto_continue_conversation` 方法中，`decision = self._dispatcher.decide(...)` 之后，`logger.info` 之前添加：

```python
        # 调用 dispatcher 判断是否需要继续
        decision = self._dispatcher.decide(
            event={"type": "auto_continue", "data": {}},
            context={
                "last_user_content": last_user_content,
                "candidate_agents": candidate_agents,
                "candidate_agents_metadata": self._build_candidate_metadata(candidate_agents),
                "recent_messages": self._build_recent_messages(session_messages),
                "continuous_agent_turns": continuous_turns,
                "forced_speaker_id": forced_speaker_id,
            },
        )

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

        logger.info(
            "auto_continue decision: session_id=%s mode=%s target_id=%s reason=%s",
            session_id,
            decision.mode,
            decision.target_id,
            decision.reason,
        )
```

**Step 2: 运行静态检查**

```bash
poetry run ruff check src/relic_backend/services/chat_service.py
```

Expected: 无错误

**Step 3: Commit**

```bash
git add src/relic_backend/services/chat_service.py
git commit -m "feat(ws): 在自动继续对话调度后发送 dispatch_decision 事件"
```

---

## Task 3: 手动测试验证

**Files:**
- N/A (手动测试)

**Step 1: 启动应用**

```bash
poetry run uvicorn relic_backend.main:app --reload
```

Expected: 应用成功启动

**Step 2: 使用 WebSocket 客户端连接**

使用浏览器控制台或 WebSocket 测试工具连接：

```javascript
const ws = new WebSocket('ws://localhost:8000/ws/chat/test_session_id?device_id=test_device');

ws.onmessage = (event) => {
  const message = JSON.parse(event.data);
  console.log('[WS]', message.type, message.data);
};

ws.onopen = () => {
  // 发送用户消息
  ws.send(JSON.stringify({
    type: 'chat',
    data: {
      content: '你好',
      mentions: null
    }
  }));
};
```

**Step 3: 验证消息流**

Expected 消息顺序：
1. `dispatch_decision` - mode="agent", trigger="user_message"
2. `status_event` - event="typing"
3. `chat_stream` - 流式内容
4. `dispatch_decision` - mode="agent" 或 "none", trigger="auto_continue"
5. 如果 mode="agent"，继续 `status_event` 和 `chat_stream`

**Step 4: 验证字段完整性**

检查 `dispatch_decision` 事件包含所有必需字段：
- `mode`: string
- `target_id`: string | null
- `confidence`: float
- `reason`: string
- `continuous_turns`: int
- `trigger`: "user_message" | "auto_continue"

**Step 5: 测试不同场景**

测试以下场景：
1. 用户 @ 文物 → 验证 reason 包含 "@ 文物"
2. 文物自动继续对话 → 验证 trigger="auto_continue"
3. 达到连续发言上限 → 验证 mode="none"

**Step 6: 记录测试结果**

在控制台或日志中确认所有场景都正确发送了 `dispatch_decision` 事件。

---

## Task 4: 更新文档和示例

**Files:**
- Modify: `docs/plans/2026-02-26-dispatch-decision-event-design.md`

**Step 1: 添加实际测试结果**

在设计文档末尾添加"实施验证"章节：

```markdown
## 实施验证

### 测试日期
2026-02-26

### 测试结果
- ✅ 用户消息触发调度后正确发送 dispatch_decision 事件
- ✅ 自动继续对话触发调度后正确发送 dispatch_decision 事件
- ✅ 事件顺序正确：dispatch_decision → status_event → chat_stream
- ✅ 所有字段完整且类型正确
- ✅ trigger 字段正确区分 user_message 和 auto_continue

### 示例输出
[粘贴实际的 WebSocket 消息示例]
```

**Step 2: Commit**

```bash
git add docs/plans/2026-02-26-dispatch-decision-event-design.md
git commit -m "docs: 添加 dispatch_decision 事件实施验证结果"
```

---

## Task 5: 最终验证和清理

**Step 1: 运行完整静态检查**

```bash
poetry run ruff check src/relic_backend/
```

Expected: 无错误

**Step 2: 检查日志输出**

确认日志中包含调度决策信息，便于后端调试：

```bash
# 启动应用并观察日志
poetry run uvicorn relic_backend.main:app --reload
```

Expected: 看到类似日志：
```
INFO [relic_backend.services.chat_service] handle_chat decision: session_id=xxx mode=agent target_id=relic_001 reason=用户显式 @ 文物
```

**Step 3: 最终 Commit**

```bash
git add -A
git commit -m "feat: 完成 WebSocket 调度决策事件功能

- 在用户消息和自动继续对话时发送 dispatch_decision 事件
- 包含 mode、target_id、confidence、reason、continuous_turns、trigger 字段
- 便于前端联调和问题排查

Co-Authored-By: Claude Sonnet 4.5 <noreply@anthropic.com>"
```

---

## 注意事项

1. **事件顺序**：确保 `dispatch_decision` 在 `status_event` 之前发送
2. **字段类型**：确保 confidence 是 float，continuous_turns 是 int
3. **mode=none**：当 mode 为 none 时，target_id 应该为 None
4. **trigger 值**：只能是 "user_message" 或 "auto_continue"
5. **向后兼容**：前端可以忽略该事件，不影响现有功能

---

## 前端集成建议

前端开发者可以这样处理该事件：

```typescript
// 监听 WebSocket 消息
ws.onmessage = (event) => {
  const message = JSON.parse(event.data);

  if (message.type === 'dispatch_decision') {
    const { mode, target_id, confidence, reason, continuous_turns, trigger } = message.data;

    // 开发环境：在控制台显示
    if (process.env.NODE_ENV === 'development') {
      console.log('[Dispatch]', {
        mode,
        target: target_id,
        confidence: `${(confidence * 100).toFixed(0)}%`,
        reason,
        turns: continuous_turns,
        trigger
      });
    }

    // 或者在调试面板显示
    if (debugMode) {
      updateDebugPanel({
        mode,
        target_id,
        confidence,
        reason,
        continuous_turns,
        trigger,
        timestamp: new Date()
      });
    }
  }
};
```

---

## 后续扩展

完成基础功能后，可以考虑：

1. 添加环境变量控制是否发送该事件
2. 在事件中添加更多调试信息（如候选文物列表）
3. 开发前端调试面板可视化调度历史
4. 添加调度性能统计
