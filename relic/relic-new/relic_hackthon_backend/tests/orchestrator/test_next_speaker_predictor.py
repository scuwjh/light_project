from relic_backend.llm.client import ChatCompletionResult
from relic_backend.orchestrator.next_speaker_predictor import NextSpeakerPredictor


class FakeLLMClient:
    def __init__(self, content: str):
        self._content = content

    def complete(
        self,
        *,
        gpt_type: int,
        messages: list[dict[str, object]],
        temperature: float,
        max_tokens: int,
        response_format: dict[str, object] | None = None,
        api_version: str = "v1",
    ) -> ChatCompletionResult:
        return ChatCompletionResult(
            content=self._content,
            reasoning_content=None,
            raw={"choices": [{"message": {"content": self._content}}]},
        )


def test_predictor_prefers_war_keyword() -> None:
    predictor = NextSpeakerPredictor()
    context = {
        "last_user_content": "聊聊战争",
        "candidate_agents": ["relic_003", "relic_002", "relic_001"],
        "candidate_agents_metadata": [
            {"relic_id": "relic_003", "name": "后司母戊鼎", "personality": "稳重", "topics": ["礼器"]},
            {"relic_id": "relic_002", "name": "吴王夫差矛", "personality": "暴躁", "topics": ["战争"]},
            {"relic_id": "relic_001", "name": "越王勾践剑", "personality": "冷峻", "topics": ["战争"]},
        ],
        "continuous_agent_turns": 0,
    }

    decision = predictor.predict(context=context)
    assert decision.mode == "agent"
    assert decision.target_id in {"relic_001", "relic_002"}
    assert decision.confidence >= 0.5


def test_predictor_prefers_forced_speaker_id() -> None:
    predictor = NextSpeakerPredictor()
    context = {
        "last_user_content": "随便聊聊",
        "candidate_agents": ["relic_001", "relic_002", "relic_003"],
        "continuous_agent_turns": 0,
        "forced_speaker_id": "relic_003",
    }

    decision = predictor.predict(context=context)
    assert decision.mode == "agent"
    assert decision.target_id == "relic_003"
    assert decision.confidence == 1.0


def test_predictor_parses_llm_json_schema_response() -> None:
    llm_client = FakeLLMClient(
        content='{"should_continue":true,"next_speaker_id":"relic_002","reason":"宿敌接话"}'
    )
    predictor = NextSpeakerPredictor(llm_client=llm_client, gpt_type=9999)
    context = {
        "last_user_content": "刚提到战争和宿敌",
        "candidate_agents": ["relic_001", "relic_002"],
        "candidate_agents_metadata": [
            {"relic_id": "relic_001", "name": "越王勾践剑", "personality": "自傲", "topics": ["战争"]},
            {"relic_id": "relic_002", "name": "吴王夫差矛", "personality": "暴躁", "topics": ["战争"]},
        ],
        "recent_messages": [
            {"sender": "user", "content": "说说吴越争霸"},
            {"sender": "越王勾践剑", "content": "我的锋芒无可匹敌"},
        ],
        "continuous_agent_turns": 0,
    }

    decision = predictor.predict(context=context)
    assert decision.mode == "agent"
    assert decision.target_id == "relic_002"
    assert decision.confidence == 0.9


def test_predictor_parses_invitation_intent() -> None:
    """测试调度器能否识别到邀请意图"""
    llm_client = FakeLLMClient(
        content='{"should_continue":true,"next_speaker_id":"relic_002","reason":"宿敌接话","invitation":{"inviter_name":"越王勾践剑","target_relic_name":"清乾隆粉彩九桃天球瓶","reason":"他对粉彩工艺很有研究"}}'
    )
    predictor = NextSpeakerPredictor(llm_client=llm_client, gpt_type=9999)
    context = {
        "last_user_content": "聊聊瓷器",
        "candidate_agents": ["relic_001", "relic_002"],
        "candidate_agents_metadata": [
            {"relic_id": "relic_001", "name": "越王勾践剑", "personality": "自傲", "topics": ["战争"]},
            {"relic_id": "relic_002", "name": "吴王夫差矛", "personality": "暴躁", "topics": ["战争"]},
        ],
        "recent_messages": [
            {"sender": "user", "content": "你觉得谁能聊聊瓷器？"},
            {"sender": "越王勾践剑", "content": "我有一位老朋友，清乾隆粉彩九桃天球瓶，他对粉彩工艺很有研究，我可以邀请他加入讨论。"},
        ],
        "continuous_agent_turns": 0,
    }

    decision = predictor.predict(context=context)
    assert decision.mode == "agent"
    assert decision.target_id == "relic_002"
    assert decision.confidence == 0.9
    # 验证邀请意图被正确解析
    assert decision.invitation is not None
    assert decision.invitation.inviter_name == "越王勾践剑"
    assert decision.invitation.target_relic_name == "清乾隆粉彩九桃天球瓶"
    assert decision.invitation.reason == "他对粉彩工艺很有研究"


def test_predictor_no_invitation_when_null() -> None:
    """测试当 LLM 返回 invitation=null 时，Decision 不应有 invitation"""
    llm_client = FakeLLMClient(
        content='{"should_continue":true,"next_speaker_id":"relic_001","reason":"正常接话","invitation":null}'
    )
    predictor = NextSpeakerPredictor(llm_client=llm_client, gpt_type=9999)
    context = {
        "last_user_content": "随便聊聊",
        "candidate_agents": ["relic_001", "relic_002"],
        "candidate_agents_metadata": [
            {"relic_id": "relic_001", "name": "越王勾践剑", "personality": "自傲", "topics": ["战争"]},
            {"relic_id": "relic_002", "name": "吴王夫差矛", "personality": "暴躁", "topics": ["战争"]},
        ],
        "recent_messages": [
            {"sender": "user", "content": "今天天气不错"},
        ],
        "continuous_agent_turns": 0,
    }

    decision = predictor.predict(context=context)
    assert decision.mode == "agent"
    assert decision.target_id == "relic_001"
    # invitation 为 null 时，Decision.invitation 应该是 None
    assert decision.invitation is None
