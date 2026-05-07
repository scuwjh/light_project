from __future__ import annotations

import sqlite3
from pathlib import Path

from relic_backend.db.repositories.session_repository import SessionRepository
from relic_backend.db.session import create_session_factory, create_sqlite_engine


def _create_legacy_chat_sessions_table(db_path: Path) -> None:
    connection = sqlite3.connect(db_path)
    try:
        connection.execute(
            """
            CREATE TABLE chat_sessions (
                session_id VARCHAR(64) NOT NULL,
                device_id VARCHAR(128) NOT NULL,
                session_type VARCHAR(16) NOT NULL,
                title VARCHAR(255),
                topic VARCHAR(255),
                source_session_id VARCHAR(64),
                created_at DATETIME NOT NULL,
                updated_at DATETIME NOT NULL,
                PRIMARY KEY (session_id)
            )
            """
        )
        connection.execute("CREATE INDEX ix_chat_sessions_device_id ON chat_sessions (device_id)")
        connection.execute("CREATE INDEX ix_chat_sessions_updated_at ON chat_sessions (updated_at)")
        connection.commit()
    finally:
        connection.close()


def test_create_sqlite_engine_backfills_identify_columns_for_legacy_chat_sessions(
    tmp_path: Path,
) -> None:
    db_path = tmp_path / "legacy_schema.db"
    _create_legacy_chat_sessions_table(db_path)

    engine = create_sqlite_engine(f"sqlite+pysqlite:///{db_path}")
    session_factory = create_session_factory(engine)
    session_repo = SessionRepository(session_factory=session_factory)

    assert session_repo.list_sessions(device_id="device_1") == []

    connection = sqlite3.connect(db_path)
    try:
        columns = {row[1] for row in connection.execute("PRAGMA table_info('chat_sessions')")}
    finally:
        connection.close()
        engine.dispose()

    assert {"identify_title", "identify_subtitle", "identify_info", "identify_raw_json"}.issubset(columns)
