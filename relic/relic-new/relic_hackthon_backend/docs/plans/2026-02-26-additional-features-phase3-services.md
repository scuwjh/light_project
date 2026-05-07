# 附加功能系统实施计划 - Phase 3: 服务层集成

> **For Claude:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task.

**Goal:** 将附加功能集成到ChatService和SessionService中，支持用户触发和AI判断两种方式

**Architecture:** 扩展ChatService处理附加功能请求，扩展SessionService提供响应接口

**Tech Stack:** Python 3.11+, FastAPI, WebSocket

**前置条件:** Phase 1 和 Phase 2 已完成

---

## Task 1: 扩展 ChatService - 用户文本触发

**Files:**
- Modify: `src/relic_backend/services/chat_service.py`

**Step 1: 导入附加功能模块**

在 `src/relic_backend/services/chat_service.py` 顶部添加导入：

```python
from relic_backend.orchestrator.additional_features import parse_feature_trigger
from relic_backend.services.additional_feature_executor import AdditionalFeatureExecutor
```

**Step 2: 在 __init__ 中添加执行器依赖**

修改 `ChatService.__init__` 方法签名：

```python
def __init__(
    self,
    session_repo: SessionRepository,
    dispatcher: Dispatcher,
    relic_registry: RelicRegistry,
    tool_executor: ToolExecutor,
    llm_client: CharaboardV1LLMClient | None = None,
    single_chat_gpt_type: int | None = None,
    additional_feature_executor: AdditionalFeatureExecutor | None = None,  # 新增
):
    self._session_repo = session_repo
    self._dispatcher = dispatcher
    self._relic_registry = relic_registry
    self._tool_executor = tool_executor
    self._llm_client = llm_client
    self._single_chat_gpt_type = single_chat_gpt_type
    self._additional_feature_executor = additional_feature_executor  # 新增
    self._continuous_turns: dict[str, int] = {}
    self._forced_speakers: dict[str, str] = {}
    self._pending_invitations: dict[str, dict] = {}
    self._pending_additional_feature_requests: dict[str, dict] = {}  # 新增
```

**Step 3: 在 handle_chat 开始处添加文本触发检测**

在 `handle_chat` 方法中，保存用户消息后，添加文本触发检测：

```python
        # 只有用户消息才保存到数据库
        if is_user_message:
            self._session_repo.append_message(
                session_id=session_id,
                sender_id="user",
                sender_name="user",
                content=content,
            )
            # 用户发送新消息，重置连续发言计数器
            self._continuous_turns[session_id] = 0
            logger.info("handle_chat reset continuous turns: session_id=%s", session_id)

            # 检查用户是否主动触发附加功能
            feature_id = parse_feature_trigger(content)
            if feature_id and self._additional_feature_executor:
                logger.info(
                    "handle_chat user triggered feature: session_id=%s feature_id=%s",
                    session_id,
                    feature_id,
                )
                # 用户主动触发，直接执行
                async for event in self._execute_additional_feature(
                    session_id=session_id,
                    feature_id=feature_id,
                    params={},
                    initiator_id=None,
                ):
                    yield event
                return
```

**Step 4: 实现 _execute_additional_feature 方法**

在 `ChatService` 类中添加新方法：

```python
    async def _execute_additional_feature(
        self,
        session_id: str,
        feature_id: str,
        params: dict[str, object],
        initiator_id: str | None,
    ) -> AsyncGenerator[dict[str, object], None]:
        """
        执行附加功能

        Args:
            session_id: 会话ID
            feature_id: 功能ID
            params: 参数
            initiator_id: 发起者文物ID（如果有）
        """
        from relic_backend.orchestrator.additional_features import ADDITIONAL_FEATURES

        feature_def = ADDITIONAL_FEATURES.get(feature_id)
        if not feature_def:
            logger.warning("Unknown feature: %s", feature_id)
            yield self._error_event("unknown_feature", f"未知的附加功能: {feature_id}")
            return

        if not self._additional_feature_executor:
            logger.error("AdditionalFeatureExecutor not configured")
            yield self._error_event("executor_not_configured", "附加功能执行器未配置")
            return

        # 确定执行者文物ID
        members = self._session_repo.list_members(session_id)
        if not members:
            logger.error("Session has no members: session_id=%s", session_id)
            yield self._error_event("no_members", "会话中没有成员")
            return

        executor_relic_id = initiator_id if initiator_id else members[0].relic_id
        executor_profile = self._relic_registry.get_profile(executor_relic_id)

        # 发送执行中状态
        yield {
            "type": "additional_feature_executing",
            "data": {
                "feature_id": feature_id,
                "feature_name": feature_def.name,
                "status": f"正在执行{feature_def.name}...",
            },
        }

        # 执行附加功能
        try:
            result_content = await self._additional_feature_executor.execute(
                session_id=session_id,
                feature_id=feature_id,
                params=params,
                executor_relic_id=executor_relic_id,
            )
        except Exception as exc:
            logger.exception("Additional feature execution failed: feature_id=%s", feature_id)
            result_content = f"抱歉，执行{feature_def.name}时遇到了问题：{str(exc)}"

        # 保存结果消息
        self._session_repo.append_message(
            session_id=session_id,
            sender_id=executor_relic_id,
            sender_name=executor_profile.name if executor_profile else "文物",
            content=result_content,
        )

        # 发送结果消息
        yield {
            "type": "chat_message",
            "data": {
                "sender_id": executor_relic_id,
                "sender_name": executor_profile.name if executor_profile else "文物",
                "content": result_content,
                "timestamp": datetime.now(timezone.utc).isoformat(),
            },
        }

        # 继续调度对话
        logger.info("Additional feature executed, continue dispatching: session_id=%s", session_id)
```

**Step 5: 验证语法**

```bash
poetry run python -c "from relic_backend.services.chat_service import ChatService; print('导入成功')"
```

Expected: 输出 "导入成功"

**Step 6: 运行 ruff 检查**

```bash
poetry run ruff check src/relic_backend/services/chat_service.py
```

Expected: 无错误或警告

**Step 7: 提交用户触发功能**

```bash
git add src/relic_backend/services/chat_service.py
git commit -m "feat(chat): 支持用户文本触发附加功能"
```

---

## Task 2: 扩展 ChatService - AI判断触发

**Files:**
- Modify: `src/relic_backend/services/chat_service.py`

**Step 1: 在 handle_chat 中检查 additional_feature_request**

在 `handle_chat` 方法中，检查邀请意图的代码后，添加附加功能请求检查：

```python
        # 检查是否有附加功能请求
        if decision.additional_feature_request:
            request_id = f"afr_{uuid4().hex[:12]}"
            self._pending_additional_feature_requests[session_id] = {
                "request_id": request_id,
                "request": decision.additional_feature_request,
            }
            yield {
                "type": "additional_feature_request",
                "data": {
                    "request_id": request_id,
                    "feature_id": decision.additional_feature_request.feature_id,
                    "feature_name": decision.additional_feature_request.feature_name,
                    "initiator_id": decision.additional_feature_request.initiator_id,
                    "initiator_name": decision.additional_feature_request.initiator_name,
                    "reason": decision.additional_feature_request.reason,
                    "params": decision.additional_feature_request.params,
                },
            }
            logger.info(
                "handle_chat additional_feature_request detected: session_id=%s feature_id=%s initiator=%s",
                session_id,
                decision.additional_feature_request.feature_id,
                decision.additional_feature_request.initiator_name,
            )
            # 等待用户响应
            return
```

**Step 2: 验证语法**

```bash
poetry run python -c "from relic_backend.services.chat_service import ChatService; print('导入成功')"
```

Expected: 输出 "导入成功"

**Step 3: 运行 ruff 检查**

```bash
poetry run ruff check src/relic_backend/services/chat_service.py
```

Expected: 无错误或警告

**Step 4: 提交AI判断触发功能**

```bash
git add src/relic_backend/services/chat_service.py
git commit -m "feat(chat): 支持AI判断触发附加功能请求"
```

---

## Task 3: 扩展 SessionService - 响应接口

**Files:**
- Modify: `src/relic_backend/services/session_service.py`

**Step 1: 实现 respond_to_additional_feature_request 方法**

在 `SessionService` 类中添加新方法：

```python
    def respond_to_additional_feature_request(
        self,
        session_id: str,
        request_id: str,
        action: str,
    ) -> dict:
        """
        响应附加功能请求

        Args:
            session_id: 会话ID
            request_id: 请求ID
            action: "accept" 或 "reject"

        Returns:
            响应结果

        Raises:
            HTTPException: 请求不存在或已过期
        """
        from fastapi import HTTPException, status

        if self._chat_service is None:
            logger.error("respond_to_additional_feature_request: chat_service not configured")
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="ChatService not configured",
            )

        # 获取待处理请求
        pending = self._chat_service._pending_additional_feature_requests.get(session_id)
        if pending is None or pending.get("request_id") != request_id:
            logger.warning(
                "respond_to_additional_feature_request: request not found: session_id=%s request_id=%s",
                session_id,
                request_id,
            )
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Request not found or expired",
            )

        request = pending["request"]

        if action == "accept":
            logger.info(
                "respond_to_additional_feature_request: accepted: session_id=%s feature_id=%s",
                session_id,
                request.feature_id,
            )

            # 清除待处理请求
            self._chat_service._pending_additional_feature_requests.pop(session_id, None)

            # 注意：实际执行需要在异步上下文中进行
            # 这里返回成功，实际执行由前端通过WebSocket触发
            return {
                "success": True,
                "action": "accept",
                "feature_id": request.feature_id,
            }

        elif action == "reject":
            logger.info(
                "respond_to_additional_feature_request: rejected: session_id=%s feature_id=%s",
                session_id,
                request.feature_id,
            )

            # 记录拒绝
            self._session_repo.append_message(
                session_id=session_id,
                sender_id="system",
                sender_name="系统",
                content=f"{request.initiator_name}提议使用{request.feature_name}（已拒绝）",
                message_type="system",
            )

            # 清除待处理请求
            self._chat_service._pending_additional_feature_requests.pop(session_id, None)

            return {
                "success": True,
                "action": "reject",
            }

        else:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Invalid action: {action}",
            )
```

**Step 2: 验证语法**

```bash
poetry run python -c "from relic_backend.services.session_service import SessionService; print('导入成功')"
```

Expected: 输出 "导入成功"

**Step 3: 运行 ruff 检查**

```bash
poetry run ruff check src/relic_backend/services/session_service.py
```

Expected: 无错误或警告

**Step 4: 提交响应接口**

```bash
git add src/relic_backend/services/session_service.py
git commit -m "feat(services): 添加附加功能请求响应接口"
```

---

## Phase 3 完成检查清单

- [x] ChatService 支持用户文本触发附加功能
- [x] ChatService 支持AI判断触发附加功能请求
- [x] 实现附加功能执行流程
- [x] SessionService 提供响应接口
- [x] 所有代码通过 ruff 检查

## 下一步

继续 Phase 4: API接口 (`2026-02-26-additional-features-phase4-api.md`)
