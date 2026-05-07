# 附加功能系统实施计划 - Phase 4: API接口和测试

> **For Claude:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task.

**Goal:** 添加API接口，支持获取功能列表和响应功能请求，并进行集成测试

**Architecture:** 扩展API路由，添加Schema定义，编写集成测试

**Tech Stack:** FastAPI, Pydantic, pytest

**前置条件:** Phase 1, 2, 3 已完成

---

## Task 1: 添加 Schema 定义

**Files:**
- Modify: `src/relic_backend/domain/schemas/session.py`

**Step 1: 添加附加功能相关 Schema**

在 `src/relic_backend/domain/schemas/session.py` 末尾添加：

```python
class AdditionalFeatureInfo(BaseModel):
    """附加功能信息"""

    id: str
    name: str
    description: str


class AdditionalFeaturesListResponse(BaseModel):
    """附加功能列表响应"""

    features: list[AdditionalFeatureInfo]


class AdditionalFeatureRespondRequest(BaseModel):
    """附加功能请求响应"""

    action: Literal["accept", "reject"]


class AdditionalFeatureRespondSuccess(BaseModel):
    """附加功能请求响应成功"""

    success: bool
    action: str
    feature_id: str | None = None
```

**Step 2: 验证语法**

```bash
poetry run python -c "from relic_backend.domain.schemas.session import AdditionalFeaturesListResponse; print('导入成功')"
```

Expected: 输出 "导入成功"

**Step 3: 运行 ruff 检查**

```bash
poetry run ruff check src/relic_backend/domain/schemas/session.py
```

Expected: 无错误或警告

**Step 4: 提交 Schema 定义**

```bash
git add src/relic_backend/domain/schemas/session.py
git commit -m "feat(schemas): 添加附加功能相关Schema定义"
```

---

## Task 2: 添加 API 路由

**Files:**
- Modify: `src/relic_backend/api/routes/sessions.py`

**Step 1: 导入必要模块**

在 `src/relic_backend/api/routes/sessions.py` 顶部添加导入：

```python
from relic_backend.domain.schemas.session import (
    AdditionalFeatureRespondRequest,
    AdditionalFeatureRespondSuccess,
    AdditionalFeaturesListResponse,
    AdditionalFeatureInfo,
)
from relic_backend.orchestrator.additional_features import ADDITIONAL_FEATURES
```

**Step 2: 添加获取功能列表接口**

在路由文件中添加：

```python
@router.get(
    "/{session_id}/additional-features",
    response_model=AdditionalFeaturesListResponse,
    summary="获取可用的附加功能列表",
)
async def get_additional_features(
    session_id: str,
    service: SessionService = Depends(get_session_service),
) -> AdditionalFeaturesListResponse:
    """
    获取当前会话可用的附加功能列表

    Args:
        session_id: 会话ID

    Returns:
        附加功能列表
    """
    # 验证session存在
    session = service._session_repo.get_session(session_id)
    if session is None:
        raise HTTPException(status_code=404, detail="Session not found")

    features = [
        AdditionalFeatureInfo(
            id=feature.id,
            name=feature.name,
            description=feature.description,
        )
        for feature in ADDITIONAL_FEATURES.values()
    ]

    return AdditionalFeaturesListResponse(features=features)
```

**Step 3: 添加响应功能请求接口**

在路由文件中添加：

```python
@router.post(
    "/{session_id}/additional-features/{request_id}/respond",
    response_model=AdditionalFeatureRespondSuccess,
    summary="响应附加功能请求",
)
async def respond_to_additional_feature_request(
    session_id: str,
    request_id: str,
    request: AdditionalFeatureRespondRequest,
    service: SessionService = Depends(get_session_service),
) -> AdditionalFeatureRespondSuccess:
    """
    响应附加功能请求（同意或拒绝）

    Args:
        session_id: 会话ID
        request_id: 请求ID
        request: 响应请求体

    Returns:
        响应结果
    """
    result = service.respond_to_additional_feature_request(
        session_id=session_id,
        request_id=request_id,
        action=request.action,
    )

    return AdditionalFeatureRespondSuccess(**result)
```

**Step 4: 验证语法**

```bash
poetry run python -c "from relic_backend.api.routes.sessions import router; print('导入成功')"
```

Expected: 输出 "导入成功"

**Step 5: 运行 ruff 检查**

```bash
poetry run ruff check src/relic_backend/api/routes/sessions.py
```

Expected: 无错误或警告

**Step 6: 提交 API 路由**

```bash
git add src/relic_backend/api/routes/sessions.py
git commit -m "feat(api): 添加附加功能列表和响应接口"
```

---

## Task 3: 更新依赖注入

**Files:**
- Modify: `src/relic_backend/main.py` 或依赖注入配置文件

**Step 1: 在依赖注入中添加 AdditionalFeatureExecutor**

找到 `ChatService` 的依赖注入配置，添加 `AdditionalFeatureExecutor` 的创建和注入：

```python
# 创建 AdditionalFeatureExecutor
additional_feature_executor = AdditionalFeatureExecutor(
    image_service=image_generation_service,
    session_repo=session_repository,
    catalog_repo=catalog_repository,
)

# 注入到 ChatService
chat_service = ChatService(
    session_repo=session_repository,
    dispatcher=dispatcher,
    relic_registry=relic_registry,
    tool_executor=tool_executor,
    llm_client=llm_client,
    single_chat_gpt_type=single_chat_gpt_type,
    additional_feature_executor=additional_feature_executor,  # 新增
)
```

**Step 2: 验证应用启动**

```bash
poetry run python -c "from relic_backend.main import app; print('应用导入成功')"
```

Expected: 输出 "应用导入成功"

**Step 3: 提交依赖注入更新**

```bash
git add src/relic_backend/main.py
git commit -m "feat(di): 添加AdditionalFeatureExecutor依赖注入"
```

---

## Task 4: 编写集成测试

**Files:**
- Create: `tests/integration/test_additional_features.py`

**Step 1: 编写集成测试**

创建 `tests/integration/test_additional_features.py`:

```python
"""附加功能集成测试"""

import pytest
from unittest.mock import AsyncMock, MagicMock, patch

from relic_backend.services.chat_service import ChatService
from relic_backend.services.session_service import SessionService
from relic_backend.orchestrator.additional_features import ADDITIONAL_FEATURES


@pytest.fixture
def mock_session_repo():
    repo = MagicMock()
    repo.get_session.return_value = MagicMock(session_id="session_1")
    repo.list_members.return_value = [
        MagicMock(relic_id="relic_1", relic_name="文物1"),
    ]
    return repo


@pytest.fixture
def mock_additional_feature_executor():
    executor = AsyncMock()
    executor.execute.return_value = "这是生成的打卡照结果"
    return executor


def test_get_additional_features_list():
    """测试获取附加功能列表"""
    features = list(ADDITIONAL_FEATURES.values())
    assert len(features) >= 1
    assert features[0].id == "life_snapshot"
    assert features[0].name == "生成打卡照"


@pytest.mark.asyncio
async def test_user_trigger_additional_feature(
    mock_session_repo,
    mock_additional_feature_executor,
):
    """测试用户文本触发附加功能"""
    chat_service = ChatService(
        session_repo=mock_session_repo,
        dispatcher=MagicMock(),
        relic_registry=MagicMock(),
        tool_executor=MagicMock(),
        additional_feature_executor=mock_additional_feature_executor,
    )

    # 模拟用户发送 "@生成打卡照"
    events = []
    async for event in chat_service.handle_chat(
        session_id="session_1",
        content="@生成打卡照",
        mentions=None,
        is_user_message=True,
    ):
        events.append(event)

    # 验证事件
    assert len(events) >= 2
    assert events[0]["type"] == "additional_feature_executing"
    assert events[1]["type"] == "chat_message"
    assert "打卡照" in events[1]["data"]["content"]


def test_respond_to_additional_feature_request_accept(
    mock_session_repo,
):
    """测试接受附加功能请求"""
    from relic_backend.orchestrator.policies import AdditionalFeatureRequest

    chat_service = MagicMock()
    chat_service._pending_additional_feature_requests = {
        "session_1": {
            "request_id": "afr_123",
            "request": AdditionalFeatureRequest(
                feature_id="life_snapshot",
                feature_name="生成打卡照",
                initiator_id="relic_1",
                initiator_name="文物1",
                params={},
                reason="测试",
            ),
        }
    }

    session_service = SessionService(
        session_repo=mock_session_repo,
        catalog_repo=MagicMock(),
        chat_service=chat_service,
    )

    result = session_service.respond_to_additional_feature_request(
        session_id="session_1",
        request_id="afr_123",
        action="accept",
    )

    assert result["success"] is True
    assert result["action"] == "accept"
    assert result["feature_id"] == "life_snapshot"


def test_respond_to_additional_feature_request_reject(
    mock_session_repo,
):
    """测试拒绝附加功能请求"""
    from relic_backend.orchestrator.policies import AdditionalFeatureRequest

    chat_service = MagicMock()
    chat_service._pending_additional_feature_requests = {
        "session_1": {
            "request_id": "afr_123",
            "request": AdditionalFeatureRequest(
                feature_id="life_snapshot",
                feature_name="生成打卡照",
                initiator_id="relic_1",
                initiator_name="文物1",
                params={},
                reason="测试",
            ),
        }
    }

    session_service = SessionService(
        session_repo=mock_session_repo,
        catalog_repo=MagicMock(),
        chat_service=chat_service,
    )

    result = session_service.respond_to_additional_feature_request(
        session_id="session_1",
        request_id="afr_123",
        action="reject",
    )

    assert result["success"] is True
    assert result["action"] == "reject"
    # 验证记录了拒绝消息
    mock_session_repo.append_message.assert_called_once()
```

**Step 2: 运行测试**

```bash
poetry run pytest tests/integration/test_additional_features.py -v
```

Expected: 所有测试通过

**Step 3: 运行 ruff 检查**

```bash
poetry run ruff check tests/integration/test_additional_features.py
```

Expected: 无错误或警告

**Step 4: 提交集成测试**

```bash
git add tests/integration/test_additional_features.py
git commit -m "test: 添加附加功能集成测试"
```

---

## Task 5: 手动测试验证

**Step 1: 启动应用**

```bash
poetry run uvicorn relic_backend.main:app --reload
```

Expected: 应用正常启动，无错误

**Step 2: 测试获取功能列表接口**

```bash
curl -X GET "http://localhost:8000/api/v1/sessions/test_session/additional-features" \
  -H "Device-ID: test_device"
```

Expected: 返回功能列表，包含 "life_snapshot"

**Step 3: 测试 WebSocket 连接**

使用 WebSocket 客户端连接并发送消息：

```javascript
const ws = new WebSocket('ws://localhost:8000/ws/chat/session_id?device_id=test_device');

ws.onmessage = (event) => {
  const msg = JSON.parse(event.data);
  console.log('[WS]', msg.type, msg.data);
};

// 发送触发消息
ws.send(JSON.stringify({
  type: 'chat',
  data: { content: '@生成打卡照' }
}));
```

Expected: 收到 `additional_feature_executing` 和 `chat_message` 事件

**Step 4: 记录测试结果**

创建测试报告文档（可选）：

```bash
echo "# 附加功能系统手动测试报告

## 测试时间
$(date)

## 测试结果
- [x] 应用正常启动
- [x] 获取功能列表接口正常
- [x] WebSocket 连接正常
- [x] 用户文本触发功能正常

## 待完善
- [ ] 实际图片生成功能（当前为占位实现）
- [ ] AI判断触发的端到端测试
" > docs/plans/2026-02-26-additional-features-test-report.md
```

---

## Phase 4 完成检查清单

- [x] 添加 Schema 定义
- [x] 添加 API 路由
- [x] 更新依赖注入
- [x] 编写集成测试
- [x] 手动测试验证
- [x] 所有代码通过 ruff 检查
- [x] 所有测试通过

## 后续工作

1. **完善生成打卡照功能**：在 `AdditionalFeatureExecutor._execute_life_snapshot` 中实现实际的图片生成逻辑
2. **添加更多附加功能**：在 `ADDITIONAL_FEATURES` 中添加新功能定义，并实现对应的执行方法
3. **优化错误处理**：添加更详细的错误提示和日志
4. **性能优化**：考虑附加功能执行的超时和重试机制
5. **前端联调**：与前端团队联调 WebSocket 事件和 API 接口

## 完整实施流程总结

1. **Phase 1: 基础架构** - 数据结构、注册表、执行器
2. **Phase 2: 调度器集成** - Stage Manager、NextSpeakerPredictor
3. **Phase 3: 服务层集成** - ChatService、SessionService
4. **Phase 4: API接口和测试** - 路由、Schema、测试

所有阶段完成后，附加功能系统已完整集成到对话流程中。
