from relic_backend.db.repositories.session_repository import SessionRepository
from relic_backend.db.session import create_sqlite_engine, create_session_factory


def build_repo() -> SessionRepository:
    engine = create_sqlite_engine("sqlite+pysqlite:///:memory:")
    session_factory = create_session_factory(engine)
    return SessionRepository(session_factory=session_factory)


def test_messages_are_isolated_by_session_id() -> None:
    session_repo = build_repo()
    s1 = session_repo.create_single_session(device_id="d1", relic_id="relic_001")
    s2 = session_repo.create_single_session(device_id="d1", relic_id="relic_002")

    session_repo.append_message(s1.session_id, sender_id="user", sender_name="user", content="A")
    session_repo.append_message(s2.session_id, sender_id="user", sender_name="user", content="B")

    assert [m.content for m in session_repo.list_messages(s1.session_id)] == ["A"]
    assert [m.content for m in session_repo.list_messages(s2.session_id)] == ["B"]
