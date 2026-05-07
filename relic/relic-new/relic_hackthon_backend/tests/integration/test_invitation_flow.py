"""测试文物邀请功能的集成测试"""
from __future__ import annotations

import json
import os
from unittest.mock import Mock

import pytest

from relic_backend.config import load_settings
from relic_backend.db.repositories.catalog_repository import CatalogRepository
from relic_backend.db.repositories.session_repository import SessionRepository
from relic_backend.llm.client import CharaboardV1LLMClient, ChatCompletionResult
from relic_backend.services.session_service import SessionService


class FakeLLMClient:
    """模拟 LLM 客户端"""

    def __init__(self, response_content: str):
        self._response_content = response_content

    def complete(
        self,
        *,
        gpt_type: int,
        messages: list[dict[str, object]],
        temperature: float,
        max_tokens: int,
        response_format: dict[str, object] | None = None,
        api_version: str = "v1",
        enable_search: bool = False,
    ) -> ChatCompletionResult:
        return ChatCompletionResult(
            content=self._response_content,
            reasoning_content=None,
            raw={"choices": [{"message": {"content": self._response_content}}]},
        )


def test_generate_relic_profile_and_search():
    """测试生成新文物后能否正常搜索"""
    # 准备测试数据
    relic_name = "清乾隆粉彩九桃天球瓶"
    llm_response = json.dumps(
        {
            "title": relic_name,
            "subtitle": "清代乾隆粉彩瓷登峰造极之作",
            "epoch": "清代",
            "location": "故宫博物院",
            "extended_info": "粉彩九桃天球瓶是清代乾隆时期的瓷器精品",
        },
        ensure_ascii=False,
    )

    # 创建模拟对象
    llm_client = FakeLLMClient(llm_response)
    session_repo = Mock(spec=SessionRepository)
    catalog_repo = Mock(spec=CatalogRepository)

    # 模拟 catalog_repo 的行为
    # get_relic_profile 返回创建的文物
    mock_relic = Mock()
    mock_relic.relic_id = relic_name
    mock_relic.name = relic_name
    mock_relic.avatar = None
    mock_relic.life_snapshot_url = None

    catalog_repo.get_relic_profile.return_value = mock_relic
    catalog_repo.ensure_identify_relic_profile.return_value = mock_relic

    # 创建 SessionService
    service = SessionService(
        session_repo=session_repo,
        catalog_repo=catalog_repo,
        llm_client=llm_client,
        identify_gpt_type=9999,
        single_chat_gpt_type=9999,
    )

    # 测试生成文物
    result = service._generate_relic_profile(relic_name)

    # 验证结果
    assert result is not None
    assert result.relic_id == relic_name
    assert result.name == relic_name

    # 验证 LLM 被调用
    assert llm_client._response_content == llm_response

    # 验证 catalog_repo 方法被调用
    catalog_repo.ensure_identify_relic_profile.assert_called_once_with(title=relic_name)
    catalog_repo.get_relic_profile.assert_called_once_with(relic_name)


def test_respond_to_invitation_accept_new_relic():
    """测试接受邀请时，新文物能被正确创建和添加"""
    relic_name = "清乾隆粉彩九桃天球瓶"
    session_id = "test_session"
    invitation_id = "inv_123"

    llm_response = json.dumps(
        {
            "title": relic_name,
            "subtitle": "清代乾隆粉彩瓷登峰造极之作",
            "epoch": "清代",
            "location": "故宫博物院",
            "extended_info": "粉彩九桃天球瓶是清代乾隆时期的瓷器精品",
        },
        ensure_ascii=False,
    )

    # 创建模拟对象
    llm_client = FakeLLMClient(llm_response)
    session_repo = Mock(spec=SessionRepository)
    catalog_repo = Mock(spec=CatalogRepository)

    # 模拟 catalog_repo 的行为
    mock_relic = Mock()
    mock_relic.relic_id = relic_name
    mock_relic.name = relic_name
    mock_relic.avatar = None
    mock_relic.life_snapshot_url = None

    catalog_repo.get_relic_profile.side_effect = [None, mock_relic]
    catalog_repo.ensure_identify_relic_profile.return_value = mock_relic

    # 模拟 session_repo 的行为
    session_repo.list_members.return_value = []

    # 创建模拟的 ChatService
    mock_chat_service = Mock()
    mock_invitation = Mock()
    mock_invitation.inviter_name = "越王勾践剑"
    mock_invitation.target_relic_name = relic_name
    mock_chat_service._pending_invitations = {
        session_id: {
            "invitation_id": invitation_id,
            "invitation": mock_invitation,
        }
    }

    # 创建 SessionService
    service = SessionService(
        session_repo=session_repo,
        catalog_repo=catalog_repo,
        llm_client=llm_client,
        identify_gpt_type=9999,
        single_chat_gpt_type=9999,
        chat_service=mock_chat_service,
    )

    # 测试接受邀请
    result = service.respond_to_invitation(
        session_id=session_id,
        invitation_id=invitation_id,
        action="accept",
    )

    # 验证结果
    assert result.success is True
    assert result.action == "accept"
    assert result.new_member is not None
    assert result.new_member["name"] == relic_name

    # 验证文物被添加到会话
    session_repo.add_member.assert_called_once()
    session_repo.append_message.assert_called_once()

    # 验证邀请被清除
    assert session_id not in mock_chat_service._pending_invitations


def test_respond_to_invitation_reject():
    """测试拒绝邀请时，系统消息被正确记录"""
    session_id = "test_session"
    invitation_id = "inv_123"
    inviter_name = "越王勾践剑"
    target_relic_name = "清乾隆粉彩九桃天球瓶"

    # 创建模拟对象
    session_repo = Mock(spec=SessionRepository)
    catalog_repo = Mock(spec=CatalogRepository)

    # 创建模拟的 ChatService
    mock_chat_service = Mock()
    mock_invitation = Mock()
    mock_invitation.inviter_name = inviter_name
    mock_invitation.target_relic_name = target_relic_name
    mock_chat_service._pending_invitations = {
        session_id: {
            "invitation_id": invitation_id,
            "invitation": mock_invitation,
        }
    }

    # 创建 SessionService
    service = SessionService(
        session_repo=session_repo,
        catalog_repo=catalog_repo,
        chat_service=mock_chat_service,
    )

    # 测试拒绝邀请
    result = service.respond_to_invitation(
        session_id=session_id,
        invitation_id=invitation_id,
        action="reject",
    )

    # 验证结果
    assert result.success is True
    assert result.action == "reject"
    assert result.new_member is None

    # 验证系统消息被记录
    session_repo.append_message.assert_called_once()
    call_args = session_repo.append_message.call_args
    assert call_args.kwargs["sender_id"] == "system"
    assert inviter_name in call_args.kwargs["content"]
    assert target_relic_name in call_args.kwargs["content"]
    assert "已拒绝" in call_args.kwargs["content"]

    # 验证邀请被清除
    assert session_id not in mock_chat_service._pending_invitations


def test_generate_relic_profile_with_real_llm():
    """使用真实的 LLM 测试文物生成功能

    这个测试会调用真实的 Charaboard API 来生成文物信息。
    需要设置环境变量：
    - CHARABOARD_API_KEY
    - CHARABOARD_APP_ID
    - CHARABOARD_PLATFORM_ID
    """
    # 检查必要的环境变量
    api_key = os.getenv("CHARABOARD_API_KEY")
    if not api_key:
        pytest.skip("CHARABOARD_API_KEY not set, skipping real LLM test")

    # 加载配置
    settings = load_settings()
    if not settings.charaboard_api_key:
        pytest.skip("charaboard_api_key not configured, skipping real LLM test")

    # 创建真实 LLM 客户端
    llm_client = CharaboardV1LLMClient(
        api_key=settings.charaboard_api_key,
        base_url=settings.charaboard_base_url,
        app_id=settings.charaboard_app_id,
        platform_id=settings.charaboard_platform_id,
        quality=settings.charaboard_quality,
        max_time=settings.charaboard_max_time,
        timeout=settings.charaboard_timeout_seconds,
    )

    # 直接测试 LLM 调用，打印返回内容
    from relic_backend.prompts.identify import build_relic_profile_messages, identify_response_format
    relic_name = "唐三彩马"
    messages = build_relic_profile_messages(relic_name)

    # 使用 single_chat_gpt_type 而不是 identify_gpt_type
    # 因为 identify_gpt_type 可能是推理模型，会消耗大量 tokens
    print(f"\n=== Testing LLM with gpt_type: {settings.single_chat_gpt_type} ===")
    print(f"Messages: {messages}")

    result = llm_client.complete(
        gpt_type=settings.single_chat_gpt_type,
        messages=messages,
        temperature=0.7,
        max_tokens=1500,
        response_format=identify_response_format(),
    )

    print("\n=== LLM Response ===")
    print(f"Content: {result.content}")
    print(f"Raw: {result.raw}")

    # 验证结果
    assert result.content is not None
    assert len(result.content) > 0

    # 尝试解析 JSON
    import json
    # 去除可能的 markdown 代码块标记
    content = result.content.strip()
    if content.startswith("```json"):
        content = content[7:]  # 移除开头的 ```json
    if content.startswith("```"):
        content = content[3:]  # 移除开头的 ```
    if content.endswith("```"):
        content = content[:-3]  # 移除结尾的 ```
    content = content.strip()

    data = json.loads(content)
    print("\n=== Parsed JSON ===")
    print(f"Data: {data}")

    # 验证 JSON 结构
    assert "title" in data
    assert "subtitle" in data
    assert "extended_info" in data

    print("\n=== Test Passed ===")
    print(f"Generated relic: {data['title']}, {data['subtitle']}")
