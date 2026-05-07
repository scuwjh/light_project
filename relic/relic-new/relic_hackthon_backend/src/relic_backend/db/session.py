from __future__ import annotations

import logging

from sqlalchemy import Engine, create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from relic_backend.db.base import Base
from relic_backend.db import models  # noqa: F401

logger = logging.getLogger(__name__)


_SQLITE_CHAT_SESSIONS_OPTIONAL_COLUMNS: dict[str, str] = {
    "identify_title": "VARCHAR(255)",
    "identify_subtitle": "VARCHAR(255)",
    "identify_epoch": "VARCHAR(255)",
    "identify_location": "VARCHAR(255)",
    "identify_extended_info": "TEXT",
    "identify_info": "TEXT",
    "identify_raw_json": "TEXT",
}

_SQLITE_RELIC_PROFILES_OPTIONAL_COLUMNS: dict[str, str] = {
    "life_snapshot_url": "VARCHAR(512)",
}


def _sqlite_column_names(engine: Engine, table_name: str) -> set[str]:
    with engine.connect() as connection:
        rows = connection.exec_driver_sql(f"PRAGMA table_info('{table_name}')")
        return {str(row[1]) for row in rows}


def _ensure_sqlite_chat_sessions_columns(engine: Engine) -> None:
    table_names = set(Base.metadata.tables)
    if "chat_sessions" not in table_names:
        return

    existing_columns = _sqlite_column_names(engine, "chat_sessions")
    missing_columns = {
        name: ddl
        for name, ddl in _SQLITE_CHAT_SESSIONS_OPTIONAL_COLUMNS.items()
        if name not in existing_columns
    }
    if not missing_columns:
        return

    with engine.begin() as connection:
        for column_name, column_type in missing_columns.items():
            connection.exec_driver_sql(f"ALTER TABLE chat_sessions ADD COLUMN {column_name} {column_type}")
            logger.info("sqlite schema backfill: table=chat_sessions add_column=%s", column_name)


def _ensure_sqlite_relic_profiles_columns(engine: Engine) -> None:
    table_names = set(Base.metadata.tables)
    if "relic_profiles" not in table_names:
        return

    existing_columns = _sqlite_column_names(engine, "relic_profiles")
    missing_columns = {
        name: ddl
        for name, ddl in _SQLITE_RELIC_PROFILES_OPTIONAL_COLUMNS.items()
        if name not in existing_columns
    }
    if not missing_columns:
        return

    with engine.begin() as connection:
        for column_name, column_type in missing_columns.items():
            connection.exec_driver_sql(f"ALTER TABLE relic_profiles ADD COLUMN {column_name} {column_type}")
            logger.info("sqlite schema backfill: table=relic_profiles add_column=%s", column_name)


def _ensure_sqlite_schema_compatibility(engine: Engine) -> None:
    if engine.dialect.name != "sqlite":
        return
    _ensure_sqlite_chat_sessions_columns(engine)
    _ensure_sqlite_relic_profiles_columns(engine)


def create_sqlite_engine(database_url: str) -> Engine:
    connect_args: dict[str, object] = {}
    pool_kwargs: dict[str, object] = {}

    if ":memory:" in database_url:
        connect_args = {"check_same_thread": False}
        pool_kwargs = {"poolclass": StaticPool}

    engine = create_engine(database_url, connect_args=connect_args, **pool_kwargs)
    Base.metadata.create_all(engine)
    _ensure_sqlite_schema_compatibility(engine)
    return engine


def create_session_factory(engine: Engine) -> sessionmaker[Session]:
    return sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)
