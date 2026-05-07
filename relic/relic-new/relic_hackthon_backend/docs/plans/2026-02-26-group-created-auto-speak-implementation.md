# 群聊创建后文物主动说话实现计划

> **For Claude:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task.

**Goal:** 群聊创建后，通过调度器层让文物主动说话

**Architecture:** 新增 group_created 事件类型，在 Dispatcher 中处理，ChatService 新增 handle_group_created 方法，SessionService 调用触发

**Tech Stack:** FastAPI, WebSocket, LLM, SQLite

---

## Task 1: Dispatcher 新增 group_created 事件处理

**Files:**
- Modify: `src/relic_backend/orchestrator/dispatcher.py`

**Step 1: 查看现有 dispatcher 代码**

```bash
cat src/relic_backend/orchestrator/dispatcher.py
```

**Step 2: 添加 group_created 事件处理**

在 `decide` 方法开头添加：

```python
def decide(self, event: dict[str, object], context: dict[str, object]) -> Decision:
    event_type = event.get("type")

    # 新增 group_created 事件处理
    if event_type == "group_created":
        import random
        candidates = context.get("candidate_agents", [])
        if not candidates:
            logger.info("dispatcher group_created: no candidates")
            return Decision.none(confidence=0.0, reason="没有候选文物")
        target_id = random.choice(candidates)
        logger.info("dispatcher group_created: randomly selected %s", target_id)
        return Decision.agent(
            target_id=target_id,
            confidence=1.0,
            reason="群聊创建后随机发言",
        )

    # ... 现有逻辑
```

**Step 3: 运行 ruff check**

```bash
poetry run ruff check src/relic_backend/orchestrator/dispatcher.py
```

Expected: All checks passed

---

## Task 2: ChatService 新增 handle_group_created 方法

**Files:**
- Modify: `src/relic_backend/services/chat_service.py`

**Step 1: 查看现有 imports**

确保已导入：
```python
from uuid import uuid4
from datetime import datetime, timezone
```

**Step 2: 添加 handle_group_created 方法**

在类中添加新方法（在 `_auto_continue_conversation` 方法之后）：

```python
def handle_group_created(
    self,
    session_id: str,
    topic: str,
) -> Generator[dict[str, object], None, None]:
    """群聊创建后，触发文物主动说话

    Args:
        session_id: 会话ID
        topic: 群聊主题
    """
    members = self._session_repo.list_members(session_id)
    candidate_agents = [member.relic_id for member in members]

    if not candidate_agents:
        logger.warning("handle_group_created: no members in session %s", session_id)
        return

    profiles = [self._relic_registry.get_profile(relic_id) for relic_id in candidate_agents]

    # 调用 dispatcher 决定谁说话
    decision = self._dispatcher.decide(
        event={"type": "group_created", "data": {"topic": topic}},
        context={
            "candidate_agents": candidate_agents,
            "candidate_agents_metadata": self._build_candidate_metadata(candidate_agents),
            "recent_messages": [],
            "continuous_agent_turns": 0,
            "forced_speaker_id": None,
        },
    )

    if decision.mode != "agent" or not decision.target_id:
        logger.warning("handle_group_created: no agent selected")
        return

    target_id = decision.target_id
    profile = self._relic_registry.get_profile(target_id)

    agent = RelicAgent(
        profile=profile,
        llm_client=self._llm_client,
        gpt_type=self._single_chat_gpt_type,
    )

    response = agent.respond(
        user_content=f"大家好，我们刚建了一个关于「{topic}」的群聊",
        session_messages=[],
        detect_result="",
        all_profiles=profiles,
        target_relic_id=target_id,
        directed=False,
    )

    message_id = f"msg_{uuid4().hex[:12]}"
    created_at = datetime.now(timezone.utc).isoformat()

    yield {
        "type": "status_event",
        "data": {"event": "typing", "relic_id": target_id},
    }

    chunks = self._stream_chunks(response)
    for index, chunk in enumerate(chunks):
        yield {
            "type": "chat_stream",
            "data": {
                "message_id": message_id,
                "relic_id": target_id,
                "content_delta": chunk,
                "is_final": index == len(chunks) - 1,
                "created_at": created_at,
            },
        }

    self._session_repo.append_message(
        session_id=session_id,
        sender_id=target_id,
        sender_name=agent.name,
        content=response,
        message_id=message_id,
    )

    logger.info(
        "handle_group_created reply appended: session_id=%s target_id=%s",
        session_id,
        target_id,
    )
```

**Step 3: 运行 ruff check**

```bash
poetry run ruff check src/relic_backend/services/chat_service.py
```

Expected: All checks passed

---

## Task 3: SessionService 调用 handle_group_created

**Files:**
- Modify: `src/relic_backend/services/session_service.py`

**Step 1: 找到 create_group_session 方法末尾**

查看当前 create_group_session 方法返回值之前的位置。

**Step 2: 添加触发调用**

在 `return CreateGroupSessionResponse(...)` 之前添加：

```python
# 群聊创建后，触发调度器让文物主动说话
if self._chat_service is not None and len(normalized_relic_ids) > 1:
    try:
        events = list(self._chat_service.handle_group_created(
            session_id=chat_session.session_id,
            topic=normalized_topic,
        ))
        logger.info(
            "create_group_session: triggered group_created events: session_id=%s event_count=%s",
            chat_session.session_id,
            len(events),
        )
    except Exception as exc:
        logger.exception("handle_group_created failed: session_id=%s", chat_session.session_id)
```

**Step 3: 运行 ruff check**

```bash
poetry run ruff check src/relic_backend/services/session_service.py
```

Expected: All checks passed

---

## Task 4: 测试验证

**Step 1: 重启服务**

```bash
pkill -f uvicorn
cd /data/shi/repos/relic_hackthon_backend
poetry run uvicorn relic_backend.main:app --host 0.0.0.0 --port 8003 > logs/app.log 2>&1 &
```

**Step 2: 创建群聊测试**

```bash
curl -X POST "http://192.168.12.228:5801/api/v1/sessions/manual_group" \
  -H "Device-ID: test_device" \
  -H "Content-Type: application/json" \
  -d '{
    "relic_ids": ["余省花鸟图", "沈铨松石火鸡图"],
    "topic": "清代宫廷文物"
  }'
```

**Step 3: 查看日志**

```bash
tail -50 logs/app.log | rg group_created
```

Expected: 看到 `handle_group_created` 相关日志

**Step 4: 查看消息**

```bash
curl "http://192.168.12.228:5801/api/v1/sessions/{session_id}/messages" \
  -H "Device-ID: test_device"
```

Expected: 第一条消息是文物发送的

---

## Task 5: 清理之前添加的无用代码

**Files:**
- Modify: `src/relic_backend/services/session_service.py`
- Modify: `src/relic_backend/domain/schemas/session.py`

**Step 1: 移除 first_speaker_id 字段**

从 `CreateGroupSessionResponse` 中移除 `first_speaker_id` 字段（如果之前添加了的话）

**Step 2: 运行 ruff check**

```bash
poetry run ruff check src/relic_backend/services/session_service.py src/relic_backend/domain/schemas/session.py
```

Expected: All checks passed
