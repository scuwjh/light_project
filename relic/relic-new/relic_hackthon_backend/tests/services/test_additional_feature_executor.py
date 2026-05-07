"""附加功能执行器测试模块"""

import pytest
from unittest.mock import Mock, AsyncMock

from relic_backend.services.additional_feature_executor import AdditionalFeatureExecutor


@pytest.fixture
def mock_image_service():
    """Mock 图片服务"""
    service = Mock()
    service.generate_image = AsyncMock()
    return service


@pytest.fixture
def mock_session_repo():
    """Mock 会话仓储"""
    repo = Mock()
    repo.get_session = AsyncMock()
    return repo


@pytest.fixture
def mock_catalog_repo():
    """Mock 文物目录仓储"""
    repo = Mock()
    repo.get_relic = AsyncMock()
    return repo


@pytest.fixture
def executor(mock_image_service, mock_session_repo, mock_catalog_repo):
    """创建执行器实例"""
    return AdditionalFeatureExecutor(
        image_service=mock_image_service,
        session_repo=mock_session_repo,
        catalog_repo=mock_catalog_repo
    )


@pytest.mark.anyio
async def test_execute_unknown_feature(executor):
    """测试执行未知功能抛出 ValueError"""
    with pytest.raises(ValueError, match="未知的附加功能"):
        await executor.execute(
            feature_name="unknown_feature",
            session_id="test_session",
            params={}
        )


@pytest.mark.anyio
async def test_execute_life_snapshot_placeholder(executor):
    """测试生成打卡照功能返回占位字符串"""
    result = await executor.execute(
        feature_name="life_snapshot",
        session_id="test_session",
        params={"relic_id": "relic_001"}
    )

    assert isinstance(result, str)
    assert "生成打卡照功能正在开发中" in result
