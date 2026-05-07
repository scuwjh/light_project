from relic_backend.agents.relic_registry import RelicRegistry
from relic_backend.db.repositories.session_repository import SessionRepository
from relic_backend.db.session import create_session_factory, create_sqlite_engine
from relic_backend.orchestrator.dispatcher import Dispatcher
from relic_backend.orchestrator.next_speaker_predictor import NextSpeakerPredictor
from relic_backend.services.chat_service import ChatService
from relic_backend.tools.tool_executor import ToolExecutor


def build_chat_service() -> tuple[ChatService, str]:
    engine = create_sqlite_engine("sqlite+pysqlite:///:memory:")
    session_factory = create_session_factory(engine)
    repo = SessionRepository(session_factory=session_factory)
    chat_session = repo.create_single_session(
        device_id="device-001",
        relic_id="relic_001",
        relic_name="越王勾践剑",
        relic_avatar="https://example.com/relic_001.png",
    )
    predictor = NextSpeakerPredictor()
    dispatcher = Dispatcher(predictor=predictor)
    relic_registry = RelicRegistry()
    tool_executor = ToolExecutor()
    service = ChatService(
        session_repo=repo,
        dispatcher=dispatcher,
        relic_registry=relic_registry,
        tool_executor=tool_executor,
    )
    return service, chat_session.session_id


def test_tool_call_emits_processing_and_success() -> None:
    chat_service, session_id = build_chat_service()

    events = list(
        chat_service.handle_tool_call(
            session_id=session_id,
            tool_id="t_image_gen",
            params={"prompt": "复原古剑"},
        )
    )

    assert events[0]["type"] == "tool_response"
    assert events[0]["data"]["status"] == "processing"
    assert events[-1]["data"]["status"] == "success"


def test_agent_reply_streams_chat_stream_packets() -> None:
    chat_service, session_id = build_chat_service()

    events = list(chat_service.handle_chat(session_id=session_id, content="你是谁"))
    stream_events = [event for event in events if event["type"] == "chat_stream"]

    assert stream_events
    assert stream_events[-1]["data"]["is_final"] is True


def test_tool_call_returns_error_when_tool_unknown() -> None:
    chat_service, session_id = build_chat_service()

    events = list(
        chat_service.handle_tool_call(
            session_id=session_id,
            tool_id="unknown_tool",
            params={"prompt": "x"},
        )
    )

    assert events[-1]["data"]["status"] == "error"
