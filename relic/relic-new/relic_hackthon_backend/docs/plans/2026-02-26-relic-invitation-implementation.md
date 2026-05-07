# 文物邀请功能实施计划

> **For Claude:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task.

**Goal:** 在文物群聊中添加邀请功能，允许文物在对话中自然提及其他文物，调度器识别后发送 WebSocket 事件给前端确认，用户同意后添加新文物并调度发言

**Architecture:** 扩展调度器 Decision 数据结构，增加 InvitationIntent 字段；Stage Manager prompt 增加邀请识别指令；ChatService 处理邀请事件并提供 API 接口

**Tech Stack:** Python 3.12+, FastAPI, SQLAlchemy, WebSocket, LLM (Charaboard)

---

## Task 1: 扩展调度器 Decision 数据结构

**Files:**
- Modify: `src/relic_backend/orchestrator/policies.py`

**Step 1: 读取现有 Decision 定义**

```bash
cat src/relic_backend/orchestrator/policies.py
```

**Step 2: 添加 InvitationIntent 数据类**

```python
from dataclasses import dataclass
from typing import Optional

@dataclass
class InvitationIntent:
    """邀请意图"""
    inviter_id: str           # 邀请者文物ID
    inviter_name: str         # 邀请者名称
    target_relic_name: str    # 被邀请文物名称
    reason: str              # 邀请理由
```

**Step 3: 扩展 Decision 数据类**

在 Decision 类中添加 invitation 字段：

```python
@dataclass(slots=True)
class Decision:
    mode: str
    target_id: str | None
    confidence: float
    reason: str
    invitation: Optional[InvitationIntent] = None  # 新增
```

**Step 4: 运行静态检查**

```bash
poetry run ruff check src/relic_backend/orchestrator/policies.py
```

Expected: 无错误

**Step 5: Commit**

```bash
git add src/relic_backend/orchestrator/policies.py
git commit -m "feat(dispatcher): 扩展 Decision 添加 InvitationIntent 字段"
```

---

## Task 2: 扩展 Stage Manager Prompt

**Files:**
- Modify: `src/relic_backend/orchestrator/next_speaker_predictor.py`

**Step 1: 读取现有 prompt 构建逻辑**

```bash
cat src/relic_backend/orchestrator/next_speaker_predictor.py
```

**Step 2: 找到 prompt 模板位置，添加邀请识别指令**

在 system_prompt 或 prompt_template 中增加：

```
## 额外任务
如果当前文物在对话中提到想邀请其他文物加入讨论，请在 invitation 字段中说明：
- inviter_name: 当前文物名称
- target_relic_name: 想邀请的文物名称（完整名称）
- reason: 为什么要邀请他（简短理由）

如果没有人想邀请其他文物，invitation 字段留空或设为 null。
```

**Step 3: 更新 response_format**

在 response_format 中添加 invitation 字段的 JSON Schema 定义：

```python
"invitation": {
    "anyOf": [
        {"type": "null"},
        {
            "type": "object",
            "properties": {
                "inviter_name": {"type": "string"},
                "target_relic_name": {"type": "string"},
                "reason": {"type": "string"}
            },
            "required": ["inviter_name", "target_relic_name", "reason"]
        }
    ]
}
```

**Step 4: 运行静态检查**

```bash
poetry run ruff check src/relic_backend/orchestrator/next_speaker_predictor.py
```

Expected: 无错误

**Step 5: Commit**

```bash
git add src/relic_backend/orchestrator/next_speaker_predictor.py
git commit -m "feat(prompt): Stage Manager 支持识别邀请意图"
```

---

## Task 3: 修改 Dispatcher 传递邀请信息

**Files:**
- Modify: `src/relic_backend/orchestrator/dispatcher.py`

**Step 1: 读取现有 Dispatcher 代码**

```bash
cat src/relic_backend/orchestrator/dispatcher.py
```

**Step 2: 修改 decide 方法传递完整 context**

确保 decide 方法将 invitation 信息从 predictor 传递到 Decision 返回值：

```python
def decide(self, event: dict, context: dict) -> Decision:
    # ... 现有逻辑 ...

    # 确保 invitation 信息被包含在返回值中
    return Decision(
        mode=mode,
        target_id=target_id,
        confidence=confidence,
        reason=reason,
        invitation=invitation,  # 新增
    )
```

**Step 3: 运行静态检查**

```bash
poetry run ruff check src/relic_backend/orchestrator/dispatcher.py
```

Expected: 无错误

**Step 4: Commit**

```bash
git add src/relic_backend/orchestrator/dispatcher.py
git commit -m "feat(dispatcher): 传递邀请意图信息"
```

---

## Task 4: 修改 ChatService 处理邀请事件

**Files:**
- Modify: `src/relic_backend/services/chat_service.py`

**Step 1: 读取现有代码，找到 handle_chat 方法**

```bash
cat src/relic_backend/services/chat_service.py | head -200
```

**Step 2: 在 handle_chat 方法中，调度决策后检查 invitation**

在 `decision = self._dispatcher.decide(...)` 之后，添加：

```python
# 检查是否有邀请意图
if decision.invitation:
    invitation_id = f"inv_{uuid4().hex[:12]}"
    # 缓存邀请信息（可选：存储到临时存储）
    yield {
        "type": "invitation",
        "data": {
            "invitation_id": invitation_id,
            "inviter_id": decision.invitation.inviter_id,
            "inviter_name": decision.invitation.inviter_name,
            "target_relic_name": decision.invitation.target_relic_name,
            "reason": decision.invitation.reason,
        },
    }
    # 记录到会话状态，等待前端响应
    self._pending_invitations[session_id] = {
        "invitation_id": invitation_id,
        "invitation": decision.invitation,
    }
```

**Step 3: 添加 _pending_invitations 字典初始化**

在 `__init__` 方法中添加：

```python
self._pending_invitations: dict[str, dict] = {}
```

**Step 4: 导入 uuid4**

确保文件顶部有：

```python
from uuid import uuid4
```

**Step 5: 运行静态检查**

```bash
poetry run ruff check src/relic_backend/services/chat_service.py
```

Expected: 无错误

**Step 6: Commit**

```bash
git add src/relic_backend/services/chat_service.py
git commit -m "feat(chat): 处理调度器返回的邀请意图"
```

---

## Task 5: 添加邀请响应 API 接口

**Files:**
- Modify: `src/relic_backend/api/routes/sessions.py`
- Modify: `src/relic_backend/domain/schemas/session.py`
- Modify: `src/relic_backend/services/session_service.py`

**Step 1: 添加请求/响应 Schema**

在 `src/relic_backend/domain/schemas/session.py` 中添加：

```python
from pydantic import BaseModel

class InvitationRespondRequest(BaseModel):
    action: Literal["accept", "reject"]

class InvitationRespondSuccess(BaseModel):
    success: bool
    action: str
    new_member: dict | None = None  # 仅 accept 时有值
```

**Step 2: 在 sessions.py 添加接口**

```python
@router.post(
    "/sessions/{session_id}/invitations/{invitation_id}/respond",
    response_model=InvitationRespondSuccess,
)
def respond_to_invitation(
    session_id: str,
    invitation_id: str,
    payload: InvitationRespondRequest,
    service: SessionService = Depends(get_session_service),
):
    return service.respond_to_invitation(
        session_id=session_id,
        invitation_id=invitation_id,
        action=payload.action,
    )
```

**Step 3: 在 session_service.py 添加方法**

```python
def respond_to_invitation(
    self,
    session_id: str,
    invitation_id: str,
    action: str,
) -> InvitationRespondSuccess:
    # 1. 获取邀请信息（从 ChatService 传递或从缓存获取）
    # 2. 记录系统消息
    # 3. 如果 accept：
    #    - 检查文物是否存在，不存在则调用 LLM 生成
    #    - 添加成员到 session
    #    - 触发调度让新文物发言
    # 4. 如果 reject：
    #    - 记录拒绝消息
    #    - 触发调度器再次决策
    pass
```

**Step 4: 运行静态检查**

```bash
poetry run ruff check src/relic_backend/api/routes/sessions.py src/relic_backend/domain/schemas/session.py src/relic_backend/services/session_service.py
```

Expected: 无错误

**Step 5: Commit**

```bash
git add src/relic_backend/api/routes/sessions.py src/relic_backend/domain/schemas/session.py src/relic_backend/services/session_service.py
git commit -m "feat(api): 添加邀请响应接口"
```

---

## Task 6: 添加新文物信息生成逻辑

**Files:**
- Create: `src/relic_backend/services/invitation_service.py` (可选，或放在 session_service.py)
- Modify: `src/relic_backend/prompts/identify.py`

**Step 1: 创建新文物生成的 prompt**

在 `src/relic_backend/prompts/identify.py` 中添加：

```python
relic_name_to_profile_template = """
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
{{"title": "清乾隆粉彩九桃天球瓶", "subtitle": "清代乾隆粉彩瓷登峰造极之作", "epoch": "清代", "location": "故宫博物院", "extended_info": "..."}}
"""
```

**Step 2: 添加生成方法**

```python
def build_relic_profile_messages(relic_name: str) -> list[dict]:
    prompt = relic_name_to_profile_template.format(relic_name=relic_name)
    return [
        {"role": "system", "content": "你是博物馆文物顾问，请根据文物名称生成详细信息。"},
        {"role": "user", "content": prompt},
    ]
```

**Step 3: 在 session_service.py 中添加生成逻辑**

```python
def _generate_relic_profile(self, relic_name: str) -> RelicProfileRecord:
    """根据文物名称生成文物信息"""
    messages = build_relic_profile_messages(relic_name)
    # 调用 LLM
    result = self._llm_client.complete(
        gpt_type=self._identify_gpt_type,
        messages=messages,
    )
    # 解析 JSON，保存到数据库
    data = json.loads(result.content)
    # 保存到 relic_profiles 表
    ...
    return profile
```

**Step 4: 运行静态检查**

```bash
poetry run ruff check src/relic_backend/prompts/identify.py src/relic_backend/services/session_service.py
```

Expected: 无错误

**Step 5: Commit**

```bash
git add src/relic_backend/prompts/identify.py src/relic_backend/services/session_service.py
git commit -m "feat: 添加新文物信息生成逻辑"
```

---

## Task 7: 实现拒绝后的调度逻辑

**Files:**
- Modify: `src/relic_backend/services/session_service.py`

**Step 1: 在 respond_to_invitation 方法中添加拒绝处理**

当 action == "reject" 时：

```python
# 记录系统消息
self._session_repo.append_message(
    session_id=session_id,
    sender_id="system",
    sender_name="系统",
    content=f"{inviter_name}邀请{target_relic_name}（已拒绝）",
    message_type="system",
)

# 触发调度器再次决策
# 可以通过 WebSocket 或返回事件给前端
return InvitationRespondSuccess(success=True, action="reject", new_member=None)
```

**Step 2: 运行静态检查**

```bash
poetry run ruff check src/relic_backend/services/session_service.py
```

Expected: 无错误

**Step 3: Commit**

```bash
git add src/relic_backend/services/session_service.py
git commit -m "feat: 实现拒绝邀请后的调度逻辑"
```

---

## Task 8: 更新前后端联调文档

**Files:**
- Modify: `docs/plans/2026-02-26-relic-invitation-design.md`

**Step 1: 在设计文档中添加完整的联调测试指南**

添加测试步骤和预期结果：

```markdown
## 完整联调测试步骤

### 测试场景：文物邀请其他文物

1. 启动后端服务
2. 创建群聊会话（包含至少 2 个文物）
3. WebSocket 连接
4. 发送用户消息，诱导文物提及另一个文物
5. 观察 WebSocket 收到 `invitation` 事件
6. 点击同意/拒绝，观察：
   - 同意：新文物加入，发送自我介绍
   - 拒绝：系统消息记录，调度器继续调度
```

**Step 2: Commit**

```bash
git add docs/plans/2026-02-26-relic-invitation-design.md
git commit -m "docs: 更新前后端联调文档"
```

---

## Task 9: 集成测试

**Files:**
- N/A

**Step 1: 启动应用**

```bash
poetry run uvicorn relic_backend.main:app --reload
```

**Step 2: 创建测试会话**

```bash
curl -X POST "http://localhost:8000/api/v1/sessions/group" \
  -H "Device-ID: test_device" \
  -H "Content-Type: application/json" \
  -d '{"relic_ids": ["relic_001", "relic_002"], "topic": "测试"}'
```

**Step 3: WebSocket 连接测试**

```javascript
const ws = new WebSocket('ws://localhost:8000/ws/chat/test_session_id?device_id=test_device');

ws.onmessage = (event) => {
  const msg = JSON.parse(event.data);
  console.log('[WS]', msg.type, msg.data);

  if (msg.type === 'invitation') {
    // 模拟用户同意
    fetch(`/api/v1/sessions/${sessionId}/invitations/${msg.data.invitation_id}/respond`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ action: 'accept' })
    });
  }
};
```

**Step 4: 验证**

Expected:
1. 文物回复中提及另一个文物
2. WebSocket 收到 `invitation` 事件
3. 调用 respond 接口后，新文物加入并发言

---

## Task 10: 最终验证和提交

**Files:**
- N/A

**Step 1: 运行完整静态检查**

```bash
poetry run ruff check src/relic_backend/
```

Expected: 无错误

**Step 2: 运行单元测试**

```bash
poetry run pytest tests/ -v
```

Expected: 所有测试通过

**Step 3: 最终提交**

```bash
git add -A
git commit -m "feat: 完成文物邀请功能

- 扩展调度器 Decision 数据结构支持 InvitationIntent
- Stage Manager prompt 增加邀请识别
- WebSocket 新增 invitation 事件
- 添加邀请响应 API 接口
- 新文物信息生成逻辑
- 拒绝后调度逻辑
- 前后端联调文档

Co-Authored-By: Claude Sonnet 4.5 <noreply@anthropic.com>"
```

---

## 注意事项

1. **invitation_id 存储**：当前实现中邀请信息存储在 ChatService 内存中，生产环境可能需要持久化存储
2. **邀请过期**：可以添加时间戳，超时后拒绝处理
3. **重复处理防护**：接口调用后标记为已处理，防止重复
4. **新文物 avatar**：生成时使用默认头像
5. **测试覆盖**：完成后添加单元测试覆盖新功能
