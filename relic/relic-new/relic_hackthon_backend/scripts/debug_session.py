#!/usr/bin/env python3
"""调试 session 为什么没有继续对话的脚本"""

import logging
import os
import sys
from pathlib import Path

# 添加项目路径
sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

from relic_backend.agents.relic_registry import RelicRegistry
from relic_backend.config import load_settings
from relic_backend.db.repositories.catalog_repository import CatalogRepository
from relic_backend.db.repositories.session_repository import SessionRepository
from relic_backend.db.session import create_session_factory, create_sqlite_engine
from relic_backend.llm.client import CharaboardV1LLMClient
from relic_backend.orchestrator.dispatcher import Dispatcher
from relic_backend.orchestrator.next_speaker_predictor import NextSpeakerPredictor

# 配置日志
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s [%(name)s] %(message)s")
logger = logging.getLogger(__name__)


def main(session_id: str):
    """调试指定 session"""
    # 初始化数据库
    db_url = os.getenv("DATABASE_URL", "sqlite+pysqlite:///./relic_backend.db")
    engine = create_sqlite_engine(db_url)
    session_factory = create_session_factory(engine)
    session_repo = SessionRepository(session_factory=session_factory)
    catalog_repo = CatalogRepository(session_factory=session_factory)

    # 加载配置
    settings = load_settings()

    # 初始化 LLM 客户端
    llm_client = None
    if settings.charaboard_api_key:
        llm_client = CharaboardV1LLMClient(
            api_key=settings.charaboard_api_key,
            base_url=settings.charaboard_base_url,
            app_id=settings.charaboard_app_id,
            platform_id=settings.charaboard_platform_id,
            quality=settings.charaboard_quality,
            max_time=settings.charaboard_max_time,
            timeout=settings.charaboard_timeout_seconds,
        )
        logger.info("LLM client initialized")
    else:
        logger.warning("CHARABOARD_API_KEY not set, LLM client disabled")

    # 获取 session 信息
    session = session_repo.get_session(session_id)
    if not session:
        logger.error(f"Session {session_id} not found")
        return

    logger.info(f"Session: {session.session_id}, type: {session.session_type}")
    logger.info(f"Created: {session.created_at}, Updated: {session.updated_at}")

    # 获取消息和成员
    session_messages = session_repo.list_messages(session_id)
    members = session_repo.list_members(session_id)
    candidate_agents = [member.relic_id for member in members]

    logger.info(f"Total messages: {len(session_messages)}")
    logger.info(f"Members: {[m.relic_name for m in members]}")

    # 显示最近的消息
    print("\n=== Recent Messages ===")
    for msg in session_messages[-10:]:
        print(f"[{msg.created_at}] {msg.sender_name}: {msg.content[:100]}")

    # 获取最后一条用户消息
    last_user_msg = None
    for msg in reversed(session_messages):
        if msg.sender_id == "user":
            last_user_msg = msg.content
            break

    # 构建 metadata
    relic_registry = RelicRegistry(catalog_repo=catalog_repo)
    metadata = []
    for relic_id in candidate_agents:
        profile = relic_registry.get_profile(relic_id)
        metadata.append(
            {
                "relic_id": profile.relic_id,
                "name": profile.name,
                "personality": profile.personality,
                "topics": list(profile.topics),
            }
        )

    # 构建 recent_messages
    recent_messages = []
    for item in list(session_messages)[-8:]:
        if item.message_type not in {"chat", "status"}:
            continue
        sender = "User" if item.sender_id == "user" else item.sender_name
        recent_messages.append({"sender": sender, "content": item.content})

    # 计算连续发言次数
    continuous_turns = 0
    for msg in reversed(session_messages):
        if msg.sender_id == "user":
            break
        if msg.message_type == "chat":
            continuous_turns += 1

    print(f"\n=== Context ===")
    print(f"Last user message: {last_user_msg}")
    print(f"Continuous agent turns: {continuous_turns}")
    print(f"Candidates: {candidate_agents}")

    # 测试 auto_continue 决策
    print(f"\n=== Testing auto_continue Decision ===")

    predictor = NextSpeakerPredictor(
        llm_client=llm_client,
        gpt_type=settings.stage_manager_gpt_type,
    )
    dispatcher = Dispatcher(predictor=predictor)

    context = {
        "last_user_content": last_user_msg,
        "candidate_agents": candidate_agents,
        "candidate_agents_metadata": metadata,
        "recent_messages": recent_messages,
        "continuous_agent_turns": continuous_turns,
        "forced_speaker_id": None,
    }

    decision = dispatcher.decide(
        event={"type": "auto_continue", "data": {}},
        context=context,
    )

    print(f"\nDecision:")
    print(f"  Mode: {decision.mode}")
    print(f"  Target ID: {decision.target_id}")
    print(f"  Reason: {decision.reason}")
    print(f"  Confidence: {decision.confidence}")

    if decision.mode == "none":
        print("\n❌ 决策结果：不继续对话")
        print(f"   原因：{decision.reason}")
    elif decision.mode == "agent":
        target_name = next((m.relic_name for m in members if m.relic_id == decision.target_id), decision.target_id)
        print(f"\n✅ 决策结果：{target_name} 应该继续说话")
        print(f"   原因：{decision.reason}")


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: python scripts/debug_session.py <session_id>")
        sys.exit(1)

    main(sys.argv[1])
