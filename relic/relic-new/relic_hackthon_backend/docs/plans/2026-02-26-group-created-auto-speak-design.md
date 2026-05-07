# 群聊创建后文物主动说话设计方案

## 背景

群聊创建后，需要让文物主动说话，活跃群聊气氛。当前没有这个逻辑。

## 目标

群聊创建后，通过调度器层让文物主动说话。

## 方案：新增 group_created 事件类型

### 架构

```
SessionService.create_group_session
    ↓
ChatService.handle_group_created(session_id, topic)
    ↓
Dispatcher.decide(event={"type": "group_created", "data": {"topic": topic}}, context)
    ↓
NextSpeakerPredictor.predict - 随机选择一个文物
    ↓
返回事件流 (typing -> chat_stream)
```

### 实现细节

#### 1. Dispatcher 新增 group_created 事件处理

**文件**: `src/relic_backend/orchestrator/dispatcher.py`

```python
def decide(self, event: dict[str, object], context: dict[str, object]) -> Decision:
    event_type = event.get("type")

    # 新增 group_created 事件处理
    if event_type == "group_created":
        data = event.get("data", {})
        topic = data.get("topic", "")
        candidates = context.get("candidate_agents", [])

        if not candidates:
            return Decision.none(confidence=0.0, reason="没有候选文物")

        # 随机选择一个文物
        import random
        target_id = random.choice(candidates)
        logger.info("dispatcher group_created: randomly selected %s", target_id)
        return Decision.agent(
            target_id=target_id,
            confidence=1.0,
            reason="群聊创建后随机发言",
        )

    # ... 现有逻辑
```

#### 2. ChatService 新增 handle_group_created 方法

**文件**: `src/relic_backend/services/chat_service.py`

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
    directed = False

    # 构建 user_content 为群聊创建相关
    agent = RelicAgent(
        profile=profile,
        llm_client=self._llm_client,
        gpt_type=self._single_chat_gpt_type,
    )

    # 获取所有成员信息用于上下文
    response = agent.respond(
        user_content=f"大家好，我们刚建了一个关于「{topic}」的群聊",
        session_messages=[],
        detect_result="",
        all_profiles=profiles,
        target_relic_id=target_id,
        directed=directed,
    )

    message_id = f"msg_{uuid4().hex[:12]}"
    created_at = datetime.now(timezone.utc).isoformat()

    # 返回 typing 事件
    yield {
        "type": "status_event",
        "data": {"event": "typing", "relic_id": target_id},
    }

    # 返回流式消息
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

    # 保存消息到数据库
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

#### 3. SessionService 调用 handle_group_created

**文件**: `src/relic_backend/services/session_service.py`

```python
def create_group_session(...):
    # ... 现有逻辑 ...

    # 群聊创建后，触发调度器让文物主动说话
    if self._chat_service is not None:
        # 直接触发，不返回事件流（因为这是同步操作）
        events = list(self._chat_service.handle_group_created(
            session_id=chat_session.session_id,
            topic=normalized_topic,
        ))
        logger.info(
            "create_group_session: triggered group_created events: session_id=%s event_count=%s",
            chat_session.session_id,
            len(events),
        )

    return CreateGroupSessionResponse(...)
```

## 注意事项

1. **循环依赖**: SessionService 依赖 ChatService，ChatService 依赖 SessionRepository，需要确保初始化顺序正确
2. **日志记录**: 关键节点需要记录日志便于调试
3. **错误处理**: 如果 LLM 调用失败，需要有降级处理

## 测试场景

1. 创建单人群聊 → 不触发
2. 创建多人群聊 → 随机一个文物说话
3. 群聊主题影响说话内容
4. 多次创建群聊 → 每次随机选择不同文物
