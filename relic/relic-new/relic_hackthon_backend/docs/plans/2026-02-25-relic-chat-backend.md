# Relic Chat Backend Implementation Plan

> **For Claude:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task.

**Goal:** 基于 `doc/` 中的架构设计文档，落地一个可运行的文物多 Agent 聊天后端（REST + WebSocket + 编排层 + 工具调用）。

**Architecture:** 采用四层结构：Gateway（HTTP/WS 入站）-> Orchestrator（发言选择与分发）-> Relic Agents（人格化回复）-> Tool Executor（文生图/地图等外部工具）。状态以 `session_id` 为隔离边界，所有消息以统一事件协议在 WS 通道流转，REST 负责会话生命周期与历史查询。

**Tech Stack:** Python 3.12, FastAPI, SQLAlchemy 2.x, Pydantic v2, Uvicorn, pytest, httpx, ruff, poetry。

---

## 范围边界（YAGNI）

- 本计划先实现“可用 MVP”：单聊/群聊、@文物、@工具、推荐拉群、历史消息回放。
- 图片生成/地图工具先提供抽象接口 + 可替换 mock 实现，不绑定具体第三方平台。
- 鉴权先采用 `device_id` 轻量方案，后续再替换正式用户体系。

## 执行约束

- 开发流程建议按 `@superpowers/test-driven-development` 执行。
- 若出现失败或行为异常，按 `@superpowers/systematic-debugging` 排查。
- 完成声明前执行 `@superpowers/verification-before-completion`。
- 本计划不包含 Git 提交步骤（遵循当前仓库协作约束）。

### Task 1: 建立项目骨架与最小可运行服务

**Files:**
- Create: `pyproject.toml`
- Create: `src/relic_backend/__init__.py`
- Create: `src/relic_backend/main.py`
- Create: `src/relic_backend/api/routes/health.py`
- Create: `tests/api/test_health.py`

**Step 1: Write the failing test**

```python
from fastapi.testclient import TestClient
from relic_backend.main import app

client = TestClient(app)

def test_health_check():
    resp = client.get("/api/v1/health")
    assert resp.status_code == 200
    assert resp.json() == {"status": "ok"}
```

**Step 2: Run test to verify it fails**

Run: `poetry run pytest "tests/api/test_health.py" -v`
Expected: FAIL with import error or missing route.

**Step 3: Write minimal implementation**

```python
from fastapi import FastAPI

app = FastAPI()

@app.get("/api/v1/health")
def health() -> dict[str, str]:
    return {"status": "ok"}
```

**Step 4: Run tests and lint**

Run: `poetry run pytest "tests/api/test_health.py" -v`
Expected: PASS  
Run: `poetry run ruff check "src" "tests"`
Expected: All checks passed.

### Task 2: 建立会话域模型与持久化层

**Files:**
- Create: `src/relic_backend/db/base.py`
- Create: `src/relic_backend/db/models.py`
- Create: `src/relic_backend/db/session.py`
- Create: `src/relic_backend/db/repositories/session_repository.py`
- Create: `tests/db/test_session_repository.py`

**Step 1: Write the failing repository test**

```python
def test_messages_are_isolated_by_session_id(session_repo):
    s1 = session_repo.create_single_session(device_id="d1", relic_id="relic_001")
    s2 = session_repo.create_single_session(device_id="d1", relic_id="relic_002")
    session_repo.append_message(s1.session_id, sender_id="user", content="A")
    session_repo.append_message(s2.session_id, sender_id="user", content="B")

    assert [m.content for m in session_repo.list_messages(s1.session_id)] == ["A"]
    assert [m.content for m in session_repo.list_messages(s2.session_id)] == ["B"]
```

**Step 2: Run test to verify it fails**

Run: `poetry run pytest "tests/db/test_session_repository.py::test_messages_are_isolated_by_session_id" -v`
Expected: FAIL with missing repository/model.

**Step 3: Write minimal implementation**

```python
class SessionType(str, Enum):
    SINGLE = "single"
    GROUP = "group"

class ChatSession(Base):
    __tablename__ = "chat_sessions"
    session_id = mapped_column(String, primary_key=True)
    device_id = mapped_column(String, index=True)
    session_type = mapped_column(String, default=SessionType.SINGLE.value)
```

补齐 `ChatMessage`、`SessionMember` 模型与 `SessionRepository` 的 create/list/delete/append 操作。

**Step 4: Run tests and lint**

Run: `poetry run pytest "tests/db/test_session_repository.py" -v`
Expected: PASS  
Run: `poetry run ruff check "src" "tests"`
Expected: All checks passed.

### Task 3: 落地 REST 会话生命周期 API

**Files:**
- Create: `src/relic_backend/api/routes/sessions.py`
- Create: `src/relic_backend/domain/schemas/session.py`
- Create: `src/relic_backend/services/session_service.py`
- Modify: `src/relic_backend/main.py`
- Create: `tests/api/test_sessions_api.py`

**Step 1: Write failing API tests**

```python
def test_identify_creates_single_session(client):
    resp = client.post("/api/v1/sessions/identify", json={"image_url": "https://x/y.jpg"})
    assert resp.status_code == 200
    body = resp.json()
    assert "session_id" in body
    assert body["relic_info"]["id"].startswith("relic_")
```

再补充以下失败用例：  
- `POST /api/v1/sessions/group` 创建群聊  
- `GET /api/v1/sessions` 列表查询（按 `updated_at` 降序）  
- `GET /api/v1/sessions/{session_id}/messages` 历史记录  
- `DELETE /api/v1/sessions/{session_id}` 删除会话  
- `POST /api/v1/sessions/{session_id}/members` 增加成员  
- `GET /api/v1/sessions/{session_id}/mention_options` 返回文物和工具候选

**Step 2: Run tests to verify they fail**

Run: `poetry run pytest "tests/api/test_sessions_api.py" -v`
Expected: FAIL with missing handlers/schemas.

**Step 3: Implement minimal API handlers**

```python
@router.post("/sessions/identify", response_model=IdentifySessionResponse)
def identify_session(payload: IdentifySessionRequest, device_id: str = Header(..., alias="Device-ID")):
    return service.identify_and_create_session(device_id=device_id, image_url=payload.image_url)
```

确保所有响应字段与 `doc/架构设计.md` 对齐。

**Step 4: Run tests and lint**

Run: `poetry run pytest "tests/api/test_sessions_api.py" -v`
Expected: PASS  
Run: `poetry run ruff check "src" "tests"`
Expected: All checks passed.

### Task 4: 落地 WebSocket 协议与网关层

**Files:**
- Create: `src/relic_backend/domain/schemas/ws.py`
- Create: `src/relic_backend/gateway/ws_connection_manager.py`
- Create: `src/relic_backend/api/routes/ws_chat.py`
- Modify: `src/relic_backend/main.py`
- Create: `tests/ws/test_ws_protocol.py`

**Step 1: Write failing WS tests**

```python
def test_ws_chat_message_can_stream_back(test_client):
    with test_client.websocket_connect("/ws/chat/s_001?device_id=d1") as ws:
        ws.send_json({"type": "chat", "data": {"content": "你好"}})
        event = ws.receive_json()
        assert event["type"] in {"chat_stream", "status_event"}
```

补充失败用例：  
- 非法 `type` 返回 `error`  
- `tool_call` 触发 `tool_response(status=processing)`  
- 同一 `message_id` 的流式分片最后一包 `is_final=True`

**Step 2: Run tests to verify they fail**

Run: `poetry run pytest "tests/ws/test_ws_protocol.py" -v`
Expected: FAIL with missing WS endpoint.

**Step 3: Implement protocol and endpoint**

```python
class C2SChatEvent(BaseModel):
    type: Literal["chat"]
    data: ChatPayload

class S2CChatStream(BaseModel):
    type: Literal["chat_stream"] = "chat_stream"
    data: ChatStreamPayload
```

在 WS handler 内统一走 `dispatch_incoming_event(session_id, event)`。

**Step 4: Run tests and lint**

Run: `poetry run pytest "tests/ws/test_ws_protocol.py" -v`
Expected: PASS  
Run: `poetry run ruff check "src" "tests"`
Expected: All checks passed.

### Task 5: 实现编排层（@路由 + 连续说话控制）

**Files:**
- Create: `src/relic_backend/orchestrator/dispatcher.py`
- Create: `src/relic_backend/orchestrator/next_speaker_predictor.py`
- Create: `src/relic_backend/orchestrator/policies.py`
- Create: `tests/orchestrator/test_dispatcher.py`
- Create: `tests/orchestrator/test_next_speaker_predictor.py`

**Step 1: Write failing orchestrator tests**

```python
def test_at_relic_routes_to_target_agent(dispatcher):
    event = {"type": "chat", "data": {"content": "@越王勾践剑 你在吗", "mentions": {"type": "relic", "target_id": "relic_001"}}}
    decision = dispatcher.decide(event=event, context=ctx)
    assert decision.mode == "agent"
    assert decision.target_id == "relic_001"
```

补充失败用例：  
- `mentions.type=tool` 时直接路由 `tool`  
- 普通消息走 `implicit`，调用 `NextSpeakerPredictor`  
- 连续说话超过阈值时返回 `NONE`（防刷屏）

**Step 2: Run tests to verify they fail**

Run: `poetry run pytest "tests/orchestrator" -v`
Expected: FAIL with missing decision logic.

**Step 3: Implement minimal policy**

```python
if mention and mention.type == "relic":
    return Decision.agent(mention.target_id)
if mention and mention.type == "tool":
    return Decision.tool(mention.target_id)
return predictor.predict(context)
```

`predictor` 初版可为“规则优先 + 小模型可插拔接口”，对应 `doc/连续说话控制器.md`。

**Step 4: Run tests and lint**

Run: `poetry run pytest "tests/orchestrator" -v`
Expected: PASS  
Run: `poetry run ruff check "src" "tests"`
Expected: All checks passed.

### Task 6: 实现 Agent 层与 Tool 执行层

**Files:**
- Create: `src/relic_backend/agents/relic_agent.py`
- Create: `src/relic_backend/agents/relic_registry.py`
- Create: `src/relic_backend/tools/tool_executor.py`
- Create: `src/relic_backend/services/chat_service.py`
- Create: `tests/services/test_chat_service.py`

**Step 1: Write failing service tests**

```python
def test_tool_call_emits_processing_and_success(chat_service):
    events = list(chat_service.handle_tool_call(session_id="s1", tool_id="t_image_gen", prompt="复原古剑"))
    assert events[0]["type"] == "tool_response"
    assert events[0]["data"]["status"] == "processing"
    assert events[-1]["data"]["status"] == "success"
```

补充失败用例：  
- Agent 回复按 `chat_stream` 分片输出  
- tool 异常时返回 `status=error` 且带错误文本

**Step 2: Run tests to verify they fail**

Run: `poetry run pytest "tests/services/test_chat_service.py" -v`
Expected: FAIL with missing executor/agent service.

**Step 3: Implement minimal execution pipeline**

```python
yield tool_processing_event(tool_id)
result = self.tool_executor.execute(tool_id=tool_id, params=params)
yield tool_success_event(tool_id, result)
```

`RelicAgent` 先实现模板化 persona（后续再接真实 LLM provider）。

**Step 4: Run tests and lint**

Run: `poetry run pytest "tests/services/test_chat_service.py" -v`
Expected: PASS  
Run: `poetry run ruff check "src" "tests"`
Expected: All checks passed.

### Task 7: 打通推荐拉群链路与端到端验收

**Files:**
- Modify: `src/relic_backend/services/chat_service.py`
- Modify: `src/relic_backend/api/routes/sessions.py`
- Create: `tests/e2e/test_single_to_group_flow.py`
- Create: `tests/e2e/test_session_isolation.py`
- Create: `doc/开发接口对齐清单.md`

**Step 1: Write failing E2E tests**

```python
def test_single_chat_can_suggest_and_upgrade_to_group(client, ws_client):
    session_id = client.post("/api/v1/sessions/identify", json={"image_url": "https://x"}).json()["session_id"]
    # 1) WS 发普通消息 2) 收到 suggestion 3) 调用 members API 4) 新成员欢迎消息
    ...
```

补充失败用例：  
- `session_id` 断线重连后可通过历史 API 补消息  
- 不同 `session_id` 间消息严格隔离

**Step 2: Run tests to verify they fail**

Run: `poetry run pytest "tests/e2e" -v`
Expected: FAIL with incomplete flow.

**Step 3: Implement flow completion**

实现以下关键点：  
- 推荐事件 `type=suggestion` 的触发条件与 payload  
- `POST /api/v1/sessions/{session_id}/members` 后会话类型升级为 `group`  
- 新成员入场欢迎消息通过 WS 推送

**Step 4: Run full verification**

Run: `poetry run pytest "tests" -v`
Expected: PASS  
Run: `poetry run ruff check "src" "tests"`
Expected: All checks passed.

---

## 里程碑与交付物

1. M1（Day 1）: Task 1-2 完成，后端基础可启动、数据层可用。  
2. M2（Day 2）: Task 3-5 完成，REST + WS + 编排核心可运行。  
3. M3（Day 3）: Task 6-7 完成，推荐拉群链路可端到端演示。  

## 风险与预案

1. LLM 延迟波动导致 WS 体验抖动  
预案：Agent 回复统一走分片流式 + 超时 fallback 文案。  
2. 工具调用失败影响主链路  
预案：工具执行与聊天主流程解耦，失败只返回 `tool_response.error`。  
3. 群聊刷屏  
预案：连续说话阈值 + `confidence` 下限 + 冷却时间控制。

---

Plan complete and saved to `docs/plans/2026-02-25-relic-chat-backend.md`。

执行有两种方式：

1. Subagent-Driven（同会话分任务推进）  
2. Parallel Session（新会话按 executing-plans 串行执行）
