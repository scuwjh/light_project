# 附加功能调度系统设计文档

**日期**: 2026-02-26
**功能**: 在对话中调用附加功能（如生成打卡照）

## 概述

在文物群聊中，支持通过两种方式触发附加功能：
1. 用户主动提及（文本中 @ 附加功能名称）→ 直接执行
2. 文物Agent提议使用 → 前端确认 → 执行

附加功能执行期间阻塞session，执行完成后结果作为文物消息发送，并继续调度对话。

## 需求背景

- 已实现"生成打卡照"功能模块，但未接入对话流程
- 需要让AI能够自然地提议使用附加功能
- 用户也可以主动触发附加功能
- 将来会扩展到5-6个附加功能

## 设计方案

### 方案选择

采用**混合方案**：
- 复用邀请流程的确认机制
- 使用独立的数据结构和事件类型
- 硬编码实现，但结构清晰便于扩展

### 核心流程

```
用户主动触发：
1. 用户消息包含 "@生成打卡照"
2. ChatService 解析文本识别附加功能
3. 直接执行（不需要确认）
4. 发送执行中状态事件
5. 结果作为文物消息发送

AI判断触发：
1. 文物发言提及功能（"要不要我用xxx功能？"）
2. 调度器识别意图
3. 发送 WebSocket 确认事件
4. 前端弹窗，用户同意/拒绝
5. 同意 → 执行附加功能 → 结果作为文物消息
6. 拒绝 → 记录拒绝 → 继续调度
```

## 详细设计

### 1. 数据结构

#### 1.1 AdditionalFeatureRequest

```python
from dataclasses import dataclass

@dataclass
class AdditionalFeatureRequest:
    """附加功能请求意图"""
    feature_id: str              # 功能ID，如 "life_snapshot"
    feature_name: str            # 功能名称，如 "生成打卡照"
    initiator_id: str | None     # 发起者文物ID（如果有）
    initiator_name: str | None   # 发起者名称
    params: dict[str, object]    # 调度器识别的参数
    reason: str                  # 为什么要调用这个功能
```

#### 1.2 Decision 扩展

```python
@dataclass
class Decision:
    mode: str                    # "agent" / "tool" / "none"
    target_id: str | None
    confidence: float
    reason: str
    invitation: InvitationIntent | None = None
    additional_feature_request: AdditionalFeatureRequest | None = None  # 新增
```

#### 1.3 附加功能定义

```python
# orchestrator/additional_features.py

@dataclass
class AdditionalFeatureDefinition:
    """附加功能定义"""
    id: str
    name: str
    description: str
    trigger_keywords: list[str]  # 用于文本解析识别
    prompt_hint: str  # 给文物Agent的提示文本
    requires_params: list[str]  # 需要的参数列表

# 硬编码的功能注册表
ADDITIONAL_FEATURES: dict[str, AdditionalFeatureDefinition] = {
    "life_snapshot": AdditionalFeatureDefinition(
        id="life_snapshot",
        name="生成打卡照",
        description="为文物生成生活随拍风格的打卡照片",
        trigger_keywords=["打卡照", "生活随拍", "拍照", "生成打卡照"],
        prompt_hint="生成打卡照：为文物生成生活随拍风格的打卡照片",
        requires_params=[],
    ),
    # 预留位置，方便添加新功能
    # "feature_2": AdditionalFeatureDefinition(...),
    # "feature_3": AdditionalFeatureDefinition(...),
}

def get_features_prompt_text() -> str:
    """生成给文物Agent的功能列表文本"""
    lines = ["## 可用的附加功能", "你可以在对话中自然地提及以下附加功能："]
    for feature in ADDITIONAL_FEATURES.values():
        lines.append(f"- {feature.name}：{feature.description}")
    return "\n".join(lines)

def get_stage_manager_features_text() -> str:
    """生成给Stage Manager的功能列表文本"""
    lines = ["可用的附加功能："]
    for feature in ADDITIONAL_FEATURES.values():
        lines.append(f"- {feature.id}: {feature.name}")
    return "\n".join(lines)
```

### 2. WebSocket 协议

#### 2.1 新增事件：additional_feature_request

```json
{
  "type": "additional_feature_request",
  "data": {
    "request_id": "afr_abc123",
    "feature_id": "life_snapshot",
    "feature_name": "生成打卡照",
    "initiator_id": "relic_001",
    "initiator_name": "清余省花鸟图轴",
    "reason": "为你生成一张精美的打卡照片",
    "params": {}
  }
}
```

**字段说明**：

| 字段 | 类型 | 说明 |
|------|------|------|
| request_id | string | 请求唯一标识，用于后续接口确认 |
| feature_id | string | 功能ID |
| feature_name | string | 功能名称 |
| initiator_id | string | 发起者文物ID |
| initiator_name | string | 发起者名称 |
| reason | string | 调用理由 |
| params | object | 附加参数 |

#### 2.2 新增事件：additional_feature_executing

```json
{
  "type": "additional_feature_executing",
  "data": {
    "request_id": "afr_abc123",
    "feature_id": "life_snapshot",
    "feature_name": "生成打卡照",
    "status": "正在生成图片..."
  }
}
```

#### 2.3 消息流示例

**完整流程（AI判断触发）**：

```
1. user: "这个文物真漂亮"
2. dispatch_decision (mode=agent, target_id=relic_001)
3. status_event (relic_001 开始输入)
4. chat_stream (relic_001: "谢谢！要不要我用生成打卡照功能给你拍一张精美的照片？")
5. dispatch_decision (包含 additional_feature_request)
6. additional_feature_request (发送给前端确认)
   [前端弹窗等待用户确认]
7. 用户同意 → POST /respond (action=accept)
8. additional_feature_executing (status="正在生成图片...")
9. chat_message (relic_001: "这是我为你生成的打卡照 [图片URL]")
10. dispatch_decision (继续调度)
```

### 3. API 接口设计

#### 3.1 获取可用附加功能列表

```
GET /sessions/{session_id}/additional-features
```

**响应**：
```json
{
  "features": [
    {
      "id": "life_snapshot",
      "name": "生成打卡照",
      "description": "为文物生成生活随拍风格的打卡照片"
    }
  ]
}
```

#### 3.2 响应附加功能请求

```
POST /sessions/{session_id}/additional-features/{request_id}/respond
```

**请求体**：
```json
{
  "action": "accept" | "reject"
}
```

**响应（同意）**：
```json
{
  "success": true,
  "action": "accept"
}
```

**响应（拒绝）**：
```json
{
  "success": true,
  "action": "reject"
}
```

**错误响应**：
```json
{
  "success": false,
  "error": {
    "code": "INVALID_REQUEST",
    "message": "请求已过期或不存在"
  }
}
```

### 4. 调度器扩展

#### 4.1 Stage Manager Prompt 扩展

在现有 prompt 基础上增加附加功能识别指令：

```
## 附加功能识别
如果当前对话中文物提及想要使用某个附加功能（如"要不要我用生成打卡照功能给你拍一张？"），
请在 additional_feature 字段中说明：
- feature_id: 功能ID（life_snapshot）
- feature_name: 功能名称
- initiator_name: 发起者文物名称
- reason: 为什么要使用这个功能
- params: 需要的参数（如果有）

可用的附加功能：
- life_snapshot: 生成打卡照

如果没有提及附加功能，additional_feature 字段留空。
```

#### 4.2 NextSpeakerPredictor 解析逻辑

```python
# 在 _predict_by_stage_manager 方法中
additional_feature_data = payload.get("additional_feature")
if isinstance(additional_feature_data, dict):
    feature_id = additional_feature_data.get("feature_id")
    if feature_id in ADDITIONAL_FEATURES:
        initiator_name = additional_feature_data.get("initiator_name")
        # 从 context 获取 initiator_id
        initiator_id = None
        metadata = context.get("candidate_agents_metadata", [])
        for item in metadata:
            if isinstance(item, dict) and item.get("name") == initiator_name:
                initiator_id = item.get("relic_id")
                break

        additional_feature_request = AdditionalFeatureRequest(
            feature_id=feature_id,
            feature_name=additional_feature_data.get("feature_name", ""),
            initiator_id=initiator_id,
            initiator_name=initiator_name,
            params=additional_feature_data.get("params", {}),
            reason=additional_feature_data.get("reason", ""),
        )

        return Decision.agent(
            next_speaker_id,
            confidence=0.9,
            reason=reason,
            additional_feature_request=additional_feature_request,
        )
```

### 5. 文物Agent上下文扩展

#### 5.1 注入附加功能信息

在构建文物Agent的system prompt时，注入附加功能列表：

```python
# 在 prompts/single_chat.py 或 prompts/group_chat.py

from relic_backend.orchestrator.additional_features import get_features_prompt_text

system_prompt = f"""
你是 {relic_name}，{personality}

{get_features_prompt_text()}

当你觉得合适时，可以自然地提及这些功能，例如：
"要不要我用生成打卡照功能给你拍一张精美的照片？"

注意：不要过度推销功能，只在自然的对话场景中提及。
"""
```

### 6. 附加功能执行器

#### 6.1 AdditionalFeatureExecutor

```python
# services/additional_feature_executor.py

from typing import Any
from relic_backend.services.image_generation_service import ImageGenerationService
from relic_backend.db.repositories.session_repository import SessionRepository
from relic_backend.db.repositories.catalog_repository import CatalogRepository

class AdditionalFeatureExecutor:
    """附加功能执行器"""

    def __init__(
        self,
        image_service: ImageGenerationService,
        session_repo: SessionRepository,
        catalog_repo: CatalogRepository,
    ):
        self._image_service = image_service
        self._session_repo = session_repo
        self._catalog_repo = catalog_repo

    async def execute(
        self,
        session_id: str,
        feature_id: str,
        params: dict[str, Any],
        executor_relic_id: str,  # 执行结果归属的文物ID
    ) -> str:
        """
        执行附加功能

        Args:
            session_id: 会话ID
            feature_id: 功能ID
            params: 参数
            executor_relic_id: 执行结果归属的文物ID

        Returns:
            执行结果消息内容

        Raises:
            ValueError: 未知的功能ID
        """
        # 硬编码分发
        if feature_id == "life_snapshot":
            return await self._execute_life_snapshot(session_id, executor_relic_id)
        # 预留位置
        # elif feature_id == "feature_2":
        #     return await self._execute_feature_2(...)
        else:
            raise ValueError(f"Unknown feature: {feature_id}")

    async def _execute_life_snapshot(
        self,
        session_id: str,
        executor_relic_id: str,
    ) -> str:
        """执行生成打卡照功能"""
        # 1. 获取session信息
        session = self._session_repo.get_session(session_id)
        if session is None:
            return "抱歉，会话不存在，无法生成打卡照。"

        # 2. 获取文物信息（从identify信息或catalog）
        # 假设从session的metadata或第一条identify消息中获取
        # 这里需要根据实际数据结构调整

        # 3. 调用 ImageGenerationService
        # result = await self._image_service.generate_life_snapshot(identify_response)

        # 4. 返回结果消息
        # if result.success:
        #     return f"这是我为你生成的打卡照：{result.image_url}"
        # else:
        #     return f"抱歉，生成打卡照时遇到了问题：{result.error_message}"

        # 临时实现
        return "生成打卡照功能正在开发中..."
```

### 7. ChatService 集成

#### 7.1 文本解析触发

```python
# 在 handle_chat 方法开始处
def _parse_additional_feature_trigger(content: str) -> str | None:
    """解析消息中的附加功能触发"""
    from relic_backend.orchestrator.additional_features import ADDITIONAL_FEATURES

    for feature_id, feature_def in ADDITIONAL_FEATURES.items():
        for keyword in feature_def.trigger_keywords:
            if f"@{keyword}" in content:
                return feature_id
    return None

# 在 handle_chat 中
feature_id = self._parse_additional_feature_trigger(content)
if feature_id and is_user_message:
    # 用户主动触发，直接执行
    executor_relic_id = self._get_executor_relic_id(session_id, initiator_id=None)
    yield {"type": "additional_feature_executing", "data": {...}}
    result_content = await self._additional_feature_executor.execute(
        session_id=session_id,
        feature_id=feature_id,
        params={},
        executor_relic_id=executor_relic_id,
    )
    # 保存结果消息
    self._session_repo.append_message(
        session_id=session_id,
        sender_id=executor_relic_id,
        sender_name=...,
        content=result_content,
    )
    yield {"type": "chat_message", "data": {...}}
    # 继续调度
    ...
```

#### 7.2 AI判断触发处理

```python
# 在 handle_chat 中，检查 decision.additional_feature_request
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
    # 等待用户响应
    return
```

### 8. SessionService 响应处理

#### 8.1 respond_to_additional_feature_request

```python
# session_service.py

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
    """
    if self._chat_service is None:
        raise HTTPException(status_code=500, detail="ChatService not configured")

    # 获取待处理请求
    pending = self._chat_service._pending_additional_feature_requests.get(session_id)
    if pending is None or pending.get("request_id") != request_id:
        raise HTTPException(status_code=404, detail="Request not found or expired")

    request = pending["request"]

    if action == "accept":
        # 执行附加功能
        executor_relic_id = self._get_executor_relic_id(
            session_id,
            request.initiator_id
        )

        # 这里需要异步执行，实际实现时需要调整
        # result_content = await self._additional_feature_executor.execute(...)

        # 清除待处理请求
        self._chat_service._pending_additional_feature_requests.pop(session_id, None)

        return {"success": True, "action": "accept"}

    elif action == "reject":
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

        return {"success": True, "action": "reject"}

    else:
        raise HTTPException(status_code=400, detail="Invalid action")

def _get_executor_relic_id(self, session_id: str, initiator_id: str | None) -> str:
    """获取执行结果归属的文物ID"""
    if initiator_id:
        return initiator_id
    # 默认返回session中的第一个文物
    members = self._session_repo.list_members(session_id)
    if not members:
        raise ValueError("Session has no members")
    return members[0].relic_id
```

### 9. 错误处理

#### 9.1 执行失败处理

```python
# 在 AdditionalFeatureExecutor.execute 中
try:
    result = await self._execute_xxx(...)
    return result
except Exception as exc:
    logger.exception("Additional feature execution failed: feature_id=%s", feature_id)
    return f"抱歉，执行{feature_id}时遇到了问题：{str(exc)}"
```

#### 9.2 请求过期处理

- request_id 设置5分钟有效期
- 在 respond 接口中检查时间戳
- 过期返回 404 错误

#### 9.3 重复请求防护

- respond 接口调用后立即从 `_pending_additional_feature_requests` 中移除
- 防止同一请求被多次执行

### 10. 边界情况

#### 10.1 session中没有文物

- 不应该出现（创建session时至少有1个文物）
- 如果出现，附加功能执行失败，返回错误消息

#### 10.2 附加功能执行期间用户发送新消息

- 阻塞session，新消息排队等待
- 或者返回提示："正在执行附加功能，请稍候"

#### 10.3 文本触发时功能ID不存在

- 忽略该触发，正常进行对话调度

## 实现要点

### 代码位置

1. **数据结构**：
   - `orchestrator/policies.py`：添加 `AdditionalFeatureRequest`
   - `orchestrator/additional_features.py`：新建，定义功能注册表

2. **调度器**：
   - `orchestrator/next_speaker_predictor.py`：解析 additional_feature
   - `prompts/stage_manager.py`：扩展 prompt

3. **执行器**：
   - `services/additional_feature_executor.py`：新建

4. **服务层**：
   - `services/chat_service.py`：文本解析、AI判断处理
   - `services/session_service.py`：respond 接口实现

5. **API层**：
   - `api/routes/sessions.py`：新增两个接口

6. **Prompt**：
   - `prompts/single_chat.py` 或 `prompts/group_chat.py`：注入功能列表

### 扩展新功能的步骤

1. 在 `ADDITIONAL_FEATURES` 中添加新功能定义
2. 在 `AdditionalFeatureExecutor.execute` 中添加分发逻辑
3. 实现 `_execute_xxx` 方法
4. 更新 Stage Manager prompt（自动从注册表生成）
5. 更新文物Agent prompt（自动从注册表生成）

## 注意事项

1. **请求过期**：request_id 设置有效期（如 5 分钟）
2. **重复请求**：respond 接口调用后标记为已处理
3. **执行阻塞**：附加功能执行期间阻塞session
4. **错误处理**：执行失败时返回友好的错误消息
5. **参数传递**：主要从session上下文获取，额外参数由调度器输出

## 后续扩展

1. **参数化配置**：支持前端传递额外参数
2. **异步执行**：长时间执行的功能支持后台执行
3. **执行历史**：记录所有附加功能执行历史
4. **权限控制**：不同session可用的功能不同
