"""Debug replay version storage for fact and anchor memory snapshots."""

import json
import sqlite3
import threading
from dataclasses import dataclass
from typing import Any


_CREATE_DEBUG_FACT_VERSIONS_TABLE_SQL = """
CREATE TABLE IF NOT EXISTS debug_fact_versions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    logical_memory_id TEXT NOT NULL,
    event TEXT NOT NULL,
    content TEXT,
    embedding_json TEXT,
    user_id TEXT NOT NULL,
    assistant_id TEXT NOT NULL,
    group_id TEXT NOT NULL,
    product TEXT NOT NULL,
    memory_layer TEXT NOT NULL,
    memory_type TEXT NOT NULL,
    fact_extract_seq INTEGER NOT NULL,
    extract_msg_cursor INTEGER NOT NULL,
    source_log_id TEXT,
    created_at TEXT NOT NULL
)
"""

_CREATE_DEBUG_FACT_VERSIONS_IDX_SQL = """
CREATE INDEX IF NOT EXISTS idx_debug_fact_versions_session_cursor
ON debug_fact_versions (user_id, assistant_id, group_id, product, extract_msg_cursor)
"""

_CREATE_DEBUG_FACT_VERSIONS_MEMORY_IDX_SQL = """
CREATE INDEX IF NOT EXISTS idx_debug_fact_versions_memory
ON debug_fact_versions (logical_memory_id, extract_msg_cursor, fact_extract_seq, id)
"""

_CREATE_DEBUG_ANCHOR_VERSIONS_TABLE_SQL = """
CREATE TABLE IF NOT EXISTS debug_anchor_versions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id TEXT NOT NULL,
    assistant_id TEXT NOT NULL,
    group_id TEXT NOT NULL,
    product TEXT NOT NULL,
    anchor_content TEXT NOT NULL,
    word_count INTEGER NOT NULL,
    fact_extract_seq INTEGER NOT NULL,
    extract_msg_cursor INTEGER NOT NULL,
    source_log_id TEXT,
    created_at TEXT NOT NULL
)
"""

_CREATE_DEBUG_ANCHOR_VERSIONS_IDX_SQL = """
CREATE INDEX IF NOT EXISTS idx_debug_anchor_versions_session_cursor
ON debug_anchor_versions (user_id, assistant_id, group_id, product, extract_msg_cursor)
"""


@dataclass(frozen=True)
class FactVersionRecord:
    logical_memory_id: str
    event: str
    content: str | None
    embedding: list[float] | None
    user_id: str
    assistant_id: str
    group_id: str | None
    product: str
    memory_layer: str
    memory_type: str
    fact_extract_seq: int
    extract_msg_cursor: int
    source_log_id: str | None
    created_at: str


@dataclass(frozen=True)
class AnchorVersionRecord:
    user_id: str
    assistant_id: str
    group_id: str | None
    product: str
    anchor_content: str
    word_count: int
    fact_extract_seq: int
    extract_msg_cursor: int
    source_log_id: str | None
    created_at: str


class DebugReplayStore:
    """SQLite-backed debug replay store for fact and anchor version history."""

    def __init__(self, db_path: str):
        self.db_path = db_path
        self.connection = sqlite3.connect(self.db_path, check_same_thread=False)
        self.connection.row_factory = sqlite3.Row
        self._lock = threading.Lock()
        self._create_tables()

    def _create_tables(self) -> None:
        with self._lock:
            self.connection.execute(_CREATE_DEBUG_FACT_VERSIONS_TABLE_SQL)
            self.connection.execute(_CREATE_DEBUG_FACT_VERSIONS_IDX_SQL)
            self.connection.execute(_CREATE_DEBUG_FACT_VERSIONS_MEMORY_IDX_SQL)
            self.connection.execute(_CREATE_DEBUG_ANCHOR_VERSIONS_TABLE_SQL)
            self.connection.execute(_CREATE_DEBUG_ANCHOR_VERSIONS_IDX_SQL)
            self.connection.commit()

    def close(self) -> None:
        with self._lock:
            if self.connection is not None:
                self.connection.close()
                self.connection = None

    def add_fact_versions(self, records: list[FactVersionRecord]) -> None:
        if not records:
            return
        with self._lock:
            self.connection.executemany(
                """
                INSERT INTO debug_fact_versions (
                    logical_memory_id,
                    event,
                    content,
                    embedding_json,
                    user_id,
                    assistant_id,
                    group_id,
                    product,
                    memory_layer,
                    memory_type,
                    fact_extract_seq,
                    extract_msg_cursor,
                    source_log_id,
                    created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                [
                    (
                        item.logical_memory_id,
                        item.event,
                        item.content,
                        json.dumps(item.embedding, ensure_ascii=False) if item.embedding is not None else None,
                        item.user_id,
                        item.assistant_id,
                        self._normalize_group_id(item.group_id),
                        item.product,
                        item.memory_layer,
                        item.memory_type,
                        int(item.fact_extract_seq),
                        int(item.extract_msg_cursor),
                        item.source_log_id,
                        item.created_at,
                    )
                    for item in records
                ],
            )
            self.connection.commit()

    def add_anchor_version(self, record: AnchorVersionRecord) -> None:
        with self._lock:
            self.connection.execute(
                """
                INSERT INTO debug_anchor_versions (
                    user_id,
                    assistant_id,
                    group_id,
                    product,
                    anchor_content,
                    word_count,
                    fact_extract_seq,
                    extract_msg_cursor,
                    source_log_id,
                    created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    record.user_id,
                    record.assistant_id,
                    self._normalize_group_id(record.group_id),
                    record.product,
                    record.anchor_content,
                    int(record.word_count),
                    int(record.fact_extract_seq),
                    int(record.extract_msg_cursor),
                    record.source_log_id,
                    record.created_at,
                ),
            )
            self.connection.commit()

    def get_anchor_version_at_cursor(
        self,
        *,
        user_id: str,
        assistant_id: str,
        group_id: str | None,
        product: str,
        max_extract_msg_cursor: int,
    ) -> dict[str, Any] | None:
        """查询 debug_anchor_versions 中 cursor <= max_extract_msg_cursor 的最新一条 anchor 快照。"""
        normalized_group_id = self._normalize_group_id(group_id)
        with self._lock:
            try:
                row = self.connection.execute(
                    """
                    SELECT anchor_content, word_count, extract_msg_cursor, created_at
                    FROM debug_anchor_versions
                    WHERE user_id = ? AND assistant_id = ? AND group_id = ? AND product = ?
                      AND extract_msg_cursor <= ?
                    ORDER BY extract_msg_cursor DESC
                    LIMIT 1
                    """,
                    (user_id, assistant_id, normalized_group_id, product, max_extract_msg_cursor),
                ).fetchone()
            except sqlite3.OperationalError:
                return None
        if row is None:
            return None
        return {
            "anchor_content": row["anchor_content"],
            "word_count": int(row["word_count"] or 0),
            "extract_msg_cursor": int(row["extract_msg_cursor"] or 0),
            "created_at": row["created_at"],
        }

    def get_memory_anchor_state(
        self,
        *,
        user_id: str,
        assistant_id: str,
        group_id: str | None,
    ) -> dict[str, Any] | None:
        normalized_group_id = self._normalize_group_id(group_id)
        with self._lock:
            try:
                if group_id is None:
                    row = self.connection.execute(
                        """
                        SELECT user_id, agent_id, run_id, anchor_content, word_count, created_at, updated_at
                        FROM memory_anchor_state
                        WHERE user_id = ? AND agent_id = ? AND (run_id = ? OR run_id IS NULL)
                        ORDER BY CASE WHEN run_id = ? THEN 0 ELSE 1 END, updated_at DESC
                        LIMIT 1
                        """,
                        (user_id, assistant_id, normalized_group_id, normalized_group_id),
                    ).fetchone()
                else:
                    row = self.connection.execute(
                        """
                        SELECT user_id, agent_id, run_id, anchor_content, word_count, created_at, updated_at
                        FROM memory_anchor_state
                        WHERE user_id = ? AND agent_id = ? AND run_id = ?
                        """,
                        (user_id, assistant_id, normalized_group_id),
                    ).fetchone()
            except sqlite3.OperationalError:
                return None

        if row is None:
            return None
        return {
            "user_id": row["user_id"],
            "assistant_id": row["agent_id"],
            "group_id": row["run_id"],
            "anchor_content": row["anchor_content"],
            "word_count": int(row["word_count"] or 0),
            "created_at": row["created_at"],
            "updated_at": row["updated_at"],
        }

    def list_active_fact_versions(
        self,
        *,
        user_id: str,
        assistant_id: str | None,
        group_id: str | None,
        product: str | None = None,
        max_extract_msg_cursor: int,
        max_fact_extract_seq: int | None = None,
        limit: int | None = None,
    ) -> list[dict[str, Any]]:
        """Return active fact versions under cursor boundary (DELETE-filtered latest snapshot)."""
        where_clauses = [
            "user_id = ?",
            "extract_msg_cursor <= ?",
        ]
        params: list[Any] = [user_id, int(max_extract_msg_cursor)]
        if product is not None:
            where_clauses.append("product = ?")
            params.append(product)
        if assistant_id is not None:
            where_clauses.append("assistant_id = ?")
            params.append(assistant_id)
        if group_id is not None:
            where_clauses.append("group_id = ?")
            params.append(self._normalize_group_id(group_id))
        if max_fact_extract_seq is not None:
            where_clauses.append("fact_extract_seq <= ?")
            params.append(int(max_fact_extract_seq))

        where_sql = " AND ".join(where_clauses)
        limit_sql = ""
        if limit is not None:
            limit_sql = " LIMIT ?"
            params.append(int(limit))

        sql = f"""
        WITH latest_versions AS (
            SELECT
                id,
                logical_memory_id,
                event,
                content,
                embedding_json,
                user_id,
                assistant_id,
                group_id,
                product,
                memory_layer,
                memory_type,
                fact_extract_seq,
                extract_msg_cursor,
                source_log_id,
                created_at,
                ROW_NUMBER() OVER (
                    PARTITION BY logical_memory_id
                    ORDER BY extract_msg_cursor DESC, fact_extract_seq DESC, id DESC
                ) AS rn
            FROM debug_fact_versions
            WHERE {where_sql}
        )
        SELECT
            id,
            logical_memory_id,
            event,
            content,
            embedding_json,
            user_id,
            assistant_id,
            group_id,
            product,
            memory_layer,
            memory_type,
            fact_extract_seq,
            extract_msg_cursor,
            source_log_id,
            created_at
        FROM latest_versions
        WHERE rn = 1 AND event != 'DELETE'
        ORDER BY extract_msg_cursor DESC, fact_extract_seq DESC, id DESC
        {limit_sql}
        """

        with self._lock:
            rows = self.connection.execute(sql, params).fetchall()

        result: list[dict[str, Any]] = []
        for row in rows:
            result.append(
                {
                    "id": int(row["id"]),
                    "logical_memory_id": row["logical_memory_id"],
                    "event": row["event"],
                    "content": row["content"],
                    "embedding_json": row["embedding_json"],
                    "user_id": row["user_id"],
                    "assistant_id": row["assistant_id"],
                    "group_id": row["group_id"],
                    "product": row["product"],
                    "memory_layer": row["memory_layer"],
                    "memory_type": row["memory_type"],
                    "fact_extract_seq": int(row["fact_extract_seq"]),
                    "extract_msg_cursor": int(row["extract_msg_cursor"]),
                    "source_log_id": row["source_log_id"],
                    "created_at": row["created_at"],
                }
            )
        return result

    @staticmethod
    def _normalize_group_id(group_id: str | None) -> str:
        return group_id or ""
