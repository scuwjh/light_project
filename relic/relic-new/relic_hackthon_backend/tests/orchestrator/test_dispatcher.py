from relic_backend.orchestrator.dispatcher import Dispatcher
from relic_backend.orchestrator.next_speaker_predictor import NextSpeakerPredictor


def build_dispatcher() -> Dispatcher:
    predictor = NextSpeakerPredictor()
    return Dispatcher(predictor=predictor)


def test_at_relic_routes_to_target_agent() -> None:
    dispatcher = build_dispatcher()
    event = {
        "type": "chat",
        "data": {
            "content": "@越王勾践剑 你在吗",
            "mentions": {"type": "relic", "target_id": "relic_001"},
        },
    }
    decision = dispatcher.decide(event=event, context={})
    assert decision.mode == "agent"
    assert decision.target_id == "relic_001"


def test_at_tool_routes_to_tool_executor() -> None:
    dispatcher = build_dispatcher()
    event = {
        "type": "chat",
        "data": {
            "content": "@文生图 画一下",
            "mentions": {"type": "tool", "target_id": "t_image_gen"},
        },
    }
    decision = dispatcher.decide(event=event, context={})
    assert decision.mode == "tool"
    assert decision.target_id == "t_image_gen"


def test_implicit_message_uses_predictor() -> None:
    dispatcher = build_dispatcher()
    context = {
        "last_user_content": "说说战争",
        "candidate_agents": ["relic_001", "relic_002"],
        "continuous_agent_turns": 0,
    }
    event = {"type": "chat", "data": {"content": "说说战争"}}
    decision = dispatcher.decide(event=event, context=context)
    assert decision.mode == "agent"
    assert decision.target_id in {"relic_001", "relic_002"}


def test_predictor_returns_none_when_continuous_talk_too_much() -> None:
    predictor = NextSpeakerPredictor()
    context = {
        "last_user_content": "继续",
        "candidate_agents": ["relic_001", "relic_002"],
        "continuous_agent_turns": 2,
    }
    decision = predictor.predict(context=context)
    assert decision.mode == "none"
    assert decision.target_id is None
