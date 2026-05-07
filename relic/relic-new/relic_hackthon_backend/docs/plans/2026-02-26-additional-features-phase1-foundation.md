# 附加功能系统实施计划 - Phase 1: 基础架构

> **For Claude:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task.

**Goal:** 建立附加功能系统的基础架构，包括数据结构、功能注册表和执行器

**Architecture:** 创建独立的附加功能模块，定义清晰的数据结构和执行接口，为后续集成做准备

**Tech Stack:** Python 3.11+, dataclasses, asyncio

---

## Task 1: 创建附加功能数据结构

**Files:**
- Create: `src/relic_backend/orchestrator/additional_features.py`
- Modify: `src/relic_backend/orchestrator/policies.py`

**Step 1: 创建附加功能定义模块**

创建 `src/relic_backend/orchestrator/additional_features.py`:

```python
"""附加功能定义和注册表模块"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(slots=True, frozen=True)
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
    # "feature_2": AdditionalFeatureDefinition(
    #     id="feature_2",
    #     name="功能2",
    #     description="功能2描述",
    #     trigger_keywords=["关键词1", "关键词2"],
    #     prompt_hint="功能2提示",
    #     requires_params=[],
    # ),
}


def get_features_prompt_text() -> str:
    """生成给文物Agent的功能列表文本"""
    if not ADDITIONAL_FEATURES:
        return ""

    lines = [
        "## 可用的附加功能",
        "你可以在对话中自然地提及以下附加功能，询问用户是否需要使用：",
    ]
    for feature in ADDITIONAL_FEATURES.values():
        lines.append(f"- {feature.name}：{feature.description}")

    lines.append("")
    lines.append('当你觉得合适时，可以说："要不要我用{功能名称}给你...？"')
    lines.append("系统会自动识别你的意图并询问用户。")
    lines.append("")
    lines.append("注意：不要过度推销功能，只在自然的对话场景中提及。")

    return "\n".join(lines)


def get_stage_manager_features_text() -> str:
    """生成给Stage Manager的功能列表文本"""
    if not ADDITIONAL_FEATURES:
        return "当前没有可用的附加功能。"

    lines = ["可用的附加功能："]
    for feature in ADDITIONAL_FEATURES.values():
        lines.append(f"- {feature.id}: {feature.name}")

    return "\n".join(lines)


def parse_feature_trigger(content: str) -> str | None:
    """
    从消息内容中解析附加功能触发

    Args:
        content: 消息内容

    Returns:
        功能ID，如果没有触发则返回None
    """
    for feature_id, feature_def in ADDITIONAL_FEATURES.items():
        for keyword in feature_def.trigger_keywords:
            if f"@{keyword}" in content:
                return feature_id
    return None
```

**Step 2: 在 policies.py 中添加 AdditionalFeatureRequest**

修改 `src/relic_backend/orchestrator/policies.py`，在 `InvitationIntent` 后添加：

```python
@dataclass(slots=True, frozen=True)
class AdditionalFeatureRequest:
    """附加功能请求意图"""

    feature_id: str  # 功能ID，如 "life_snapshot"
    feature_name: str  # 功能名称，如 "生成打卡照"
    initiator_id: str | None  # 发起者文物ID（如果有）
    initiator_name: str | None  # 发起者名称
    params: dict[str, object]  # 调度器识别的参数
    reason: str  # 为什么要调用这个功能
```

**Step 3: 扩展 Decision 数据类**

在 `src/relic_backend/orchestrator/policies.py` 的 `Decision` 类中添加字段：

```python
@dataclass(slots=True, frozen=True)
class Decision:
    mode: str
    target_id: str | None
    confidence: float
    reason: str
    invitation: InvitationIntent | None = None
    additional_feature_request: AdditionalFeatureRequest | None = None  # 新增
```

**Step 4: 验证导入**

运行 Python 验证导入：

```bash
poetry run python -c "from relic_backend.orchestrator.additional_features import ADDITIONAL_FEATURES, parse_feature_trigger; print('导入成功')"
```

Expected: 输出 "导入成功"

**Step 5: 提交基础数据结构**

```bash
git add src/relic_backend/orchestrator/additional_features.py src/relic_backend/orchestrator/policies.py
git commit -m "feat(orchestrator): 添加附加功能数据结构和注册表"
```

---

## Task 2: 创建附加功能执行器

**Files:**
- Create: `src/relic_backend/services/additional_feature_executor.py`
- Test: `tests/services/test_additional_feature_executor.py`

**Step 1: 编写执行器测试**

创建 `tests/services/test_additional_feature_executor.py`:

```python
"""附加功能执行器测试"""

from unittest.mock import AsyncMock, MagicMock

import pytest

from relic_backend.services.additional_feature_executor import AdditionalFeatureExecutor


@pytest.fixture
def mock_image_service():
    return AsyncMock()


@pytest.fixture
def mock_session_repo():
    return MagicMock()


@pytest.fixture
def mock_catalog_repo():
    return MagicMock()


@pytest.fixture
def executor(mock_image_service, mock_session_repo, mock_catalog_repo):
    return AdditionalFeatureExecutor(
        image_service=mock_image_service,
        session_repo=mock_session_repo,
        catalog_repo=mock_catalog_repo,
    )


@pytest.mark.asyncio
async def test_execute_unknown_feature(executor):
    """测试执行未知功能"""
    with pytest.raises(ValueError, match="Unknown feature"):
        await executor.execute(
            session_id="session_1",
            feature_id="unknown_feature",
            params={},
            executor_relic_id="relic_1",
        )


@pytest.mark.asyncio
async def test_execute_life_snapshot_placeholder(executor):
    """测试生成打卡照功能（占位实现）"""
    result = await executor.execute(
        session_id="session_1",
        feature_id="life_snapshot",
        params={},
        executor_relic_id="relic_1",
    )

    assert isinstance(result, str)
    assert len(result) > 0
```

**Step 2: 运行测试验证失败**

```bash
poetry run pytest tests/services/test_additional_feature_executor.py -v
```

Expected: FAIL - 模块不存在

**Step 3: 实现执行器**

创建 `src/relic_backend/services/additional_feature_executor.py`:

```python
"""附加功能执行器模块"""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from relic_backend.db.repositories.catalog_repository import CatalogRepository
    from relic_backend.db.repositories.session_repository import SessionRepository
    from relic_backend.services.image_generation_service import ImageGenerationService

logger = logging.getLogger(__name__)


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
        executor_relic_id: str,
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
        logger.info(
            "执行附加功能: session_id=%s feature_id=%s executor_relic_id=%s",
            session_id,
            feature_id,
            executor_relic_id,
        )

        # 硬编码分发
        if feature_id == "life_snapshot":
            return await self._execute_life_snapshot(session_id, executor_relic_id, params)
        # 预留位置
        # elif feature_id == "feature_2":
        #     return await self._execute_feature_2(session_id, executor_relic_id, params)
        else:
            raise ValueError(f"Unknown feature: {feature_id}")

    async def _execute_life_snapshot(
        self,
        session_id: str,
        executor_relic_id: str,
        params: dict[str, Any],
    ) -> str:
        """
        执行生成打卡照功能

        Args:
            session_id: 会话ID
            executor_relic_id: 执行者文物ID
            params: 参数

        Returns:
            结果消息内容
        """
        logger.info(
            "执行生成打卡照: session_id=%s executor_relic_id=%s",
            session_id,
            executor_relic_id,
        )

        # TODO: 实际实现
        # 1. 从 session 获取文物信息
        # 2. 构造 IdentifySessionResponse
        # 3. 调用 ImageGenerationService.generate_life_snapshot
        # 4. 返回结果消息

        # 占位实现
        return "生成打卡照功能正在开发中，敬请期待..."
```

**Step 4: 运行测试验证通过**

```bash
poetry run pytest tests/services/test_additional_feature_executor.py -v
```

Expected: PASS - 所有测试通过

**Step 5: 运行 ruff 检查**

```bash
poetry run ruff check src/relic_backend/services/additional_feature_executor.py tests/services/test_additional_feature_executor.py
```

Expected: 无错误或警告

**Step 6: 提交执行器实现**

```bash
git add src/relic_backend/services/additional_feature_executor.py tests/services/test_additional_feature_executor.py
git commit -m "feat(services): 添加附加功能执行器基础实现"
```

---

## Task 3: 添加辅助函数

**Files:**
- Modify: `src/relic_backend/services/session_service.py`

**Step 1: 在 SessionService 中添加获取执行者文物ID的方法**

在 `src/relic_backend/services/session_service.py` 的 `SessionService` 类中添加方法：

```python
def _get_executor_relic_id(self, session_id: str, initiator_id: str | None) -> str:
    """
    获取执行结果归属的文物ID

    Args:
        session_id: 会话ID
        initiator_id: 发起者文物ID（如果有）

    Returns:
        执行者文物ID

    Raises:
        ValueError: session中没有成员
    """
    if initiator_id:
        return initiator_id

    # 默认返回session中的第一个文物
    members = self._session_repo.list_members(session_id)
    if not members:
        raise ValueError(f"Session {session_id} has no members")

    return members[0].relic_id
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

**Step 4: 提交辅助函数**

```bash
git add src/relic_backend/services/session_service.py
git commit -m "feat(services): 添加获取执行者文物ID的辅助方法"
```

---

## Phase 1 完成检查清单

- [x] 创建附加功能数据结构和注册表
- [x] 扩展 Decision 支持附加功能请求
- [x] 实现附加功能执行器基础框架
- [x] 添加辅助函数
- [x] 所有代码通过 ruff 检查
- [x] 所有测试通过

## 下一步

继续 Phase 2: 调度器集成 (`2026-02-26-additional-features-phase2-orchestrator.md`)
