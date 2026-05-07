import asyncio
import json
import sqlite3
import threading
from typing import Any

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, create_async_engine
from sqlalchemy.orm import sessionmaker

from mem0.memory.mysql_schemas import (
    FACT_EXTRACT_COUNTER_CREATE_TABLE_SQL,
    TIMELINE_CHECKPOINT_CREATE_TABLE_SQL,
    TIMELINE_MEMORY_INDEX_EXISTS_SQL,
    TIMELINE_MEMORY_CREATE_INDEX_SQL,
    TIMELINE_MEMORY_CREATE_TABLE_SQL,
)


class SQLiteTimelineStore:
    def __init__(self, db_path: str):
        self.db_path = db_path
        self.connection = sqlite3.connect(self.db_path, check_same_thread=False)
        self.connection.row_factory = sqlite3.Row
        self._lock = threading.Lock()
        self._create_tables()

    def _create_tables(self) -> None:
        with self._lock:
            self.connection.execute(
                """
                CREATE TABLE IF NOT EXISTS timeline_memory (
                    id TEXT PRIMARY KEY,
                    user_id TEXT NOT NULL,
                    assistant_id TEXT NOT NULL,
                    group_id TEXT,
                    product TEXT NOT NULL,
                    raw_content TEXT NOT NULL,
                    display_content TEXT NOT NULL,
                    generated_at TEXT NOT NULL,
                    updated_at TEXT,
                    source_type TEXT NOT NULL,
                    source_fact_ids TEXT NOT NULL
                )
                """
            )
            self.connection.execute(
                """
                CREATE TABLE IF NOT EXISTS timeline_checkpoint (
                    user_id TEXT NOT NULL,
                    assistant_id TEXT NOT NULL,
                    group_id TEXT,
                    last_timeline_memory_id TEXT,
                    last_generated_at TEXT,
                    last_consumed_fact_created_at TEXT,
                    last_consumed_fact_id TEXT,
                    updated_at TEXT,
                    PRIMARY KEY (user_id, assistant_id, group_id)
                )
                """
            )
            self.connection.execute(
                """
                CREATE TABLE IF NOT EXISTS fact_extract_counter (
                    user_id TEXT NOT NULL,
                    assistant_id TEXT NOT NULL,
                    group_id TEXT,
                    product TEXT NOT NULL,
                    last_seq INTEGER NOT NULL,
                    updated_at TEXT NOT NULL,
                    PRIMARY KEY (user_id, assistant_id, group_id, product)
                )
                """
            )
            self.connection.execute(
                """
                CREATE INDEX IF NOT EXISTS idx_timeline_memory_session_generated_at
                ON timeline_memory (user_id, assistant_id, group_id, product, generated_at DESC, id DESC)
                """
            )
            self.connection.commit()

    def create_timeline_memory(
        self,
        *,
        timeline_memory_id: str,
        user_id: str,
        assistant_id: str,
        group_id: str | None,
        product: str,
        raw_content: str,
        display_content: str,
        generated_at: str,
        updated_at: str | None,
        source_type: str,
        source_fact_ids: list[str],
    ) -> None:
        normalized_group_id = self._normalize_group_id(group_id)
        with self._lock:
            self.connection.execute(
                """
                INSERT INTO timeline_memory (
                    id, user_id, assistant_id, group_id, product,
                    raw_content, display_content, generated_at, updated_at,
                    source_type, source_fact_ids
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    timeline_memory_id,
                    user_id,
                    assistant_id,
                    normalized_group_id,
                    product,
                    raw_content,
                    display_content,
                    generated_at,
                    updated_at,
                    source_type,
                    json.dumps(source_fact_ids, ensure_ascii=False),
                ),
            )
            self.connection.commit()

    def list_timeline_memories(
        self,
        *,
        user_id: str,
        assistant_id: str,
        group_id: str | None,
        product: str,
        limit: int,
        cursor_generated_at: str | None,
        cursor_timeline_memory_id: str | None,
    ) -> list[dict[str, Any]]:
        normalized_group_id = self._normalize_group_id(group_id)
        query = """
                SELECT id, user_id, assistant_id, group_id, product,
                       raw_content, display_content, generated_at, updated_at,
                       source_type, source_fact_ids
                FROM timeline_memory
                WHERE user_id = ? AND assistant_id = ? AND group_id = ?
                  AND product = ?
        """
        params: list[Any] = [user_id, assistant_id, normalized_group_id, product]
        if cursor_generated_at is not None and cursor_timeline_memory_id is not None:
            query += """
                  AND (
                        generated_at < ?
                        OR (generated_at = ? AND id < ?)
                  )
            """
            params.extend([cursor_generated_at, cursor_generated_at, cursor_timeline_memory_id])
        query += """
                ORDER BY generated_at DESC, id DESC
                LIMIT ?
        """
        params.append(limit)
        with self._lock:
            rows = self.connection.execute(query, params).fetchall()
        return [self._row_to_timeline_item(row) for row in rows]

    def get_timeline_memory(self, *, timeline_memory_id: str) -> dict[str, Any] | None:
        with self._lock:
            row = self.connection.execute(
                """
                SELECT id, user_id, assistant_id, group_id, product,
                       raw_content, display_content, generated_at, updated_at,
                       source_type, source_fact_ids
                FROM timeline_memory
                WHERE id = ?
                """,
                (timeline_memory_id,),
            ).fetchone()
        if row is None:
            return None
        return self._row_to_timeline_item(row)

    def update_timeline_memory_display(
        self,
        *,
        timeline_memory_id: str,
        display_content: str,
        updated_at: str,
    ) -> bool:
        with self._lock:
            cursor = self.connection.execute(
                """
                UPDATE timeline_memory
                SET display_content = ?, updated_at = ?
                WHERE id = ?
                """,
                (display_content, updated_at, timeline_memory_id),
            )
            self.connection.commit()
        return cursor.rowcount > 0

    def delete_timeline_memory(self, *, timeline_memory_id: str) -> bool:
        with self._lock:
            cursor = self.connection.execute(
                "DELETE FROM timeline_memory WHERE id = ?",
                (timeline_memory_id,),
            )
            self.connection.commit()
        return cursor.rowcount > 0

    def get_checkpoint(
        self,
        *,
        user_id: str,
        assistant_id: str,
        group_id: str | None,
    ) -> dict[str, Any] | None:
        normalized_group_id = self._normalize_group_id(group_id)
        with self._lock:
            row = self.connection.execute(
                """
                SELECT user_id, assistant_id, group_id, last_timeline_memory_id,
                       last_generated_at, last_consumed_fact_created_at,
                       last_consumed_fact_id, updated_at
                FROM timeline_checkpoint
                WHERE user_id = ? AND assistant_id = ? AND group_id = ?
                """,
                (user_id, assistant_id, normalized_group_id),
            ).fetchone()
        if row is None:
            return None
        return dict(row)

    def upsert_checkpoint(
        self,
        *,
        user_id: str,
        assistant_id: str,
        group_id: str | None,
        last_timeline_memory_id: str,
        last_generated_at: str,
        last_consumed_fact_created_at: str | None,
        last_consumed_fact_id: str | None,
        updated_at: str,
    ) -> None:
        normalized_group_id = self._normalize_group_id(group_id)
        with self._lock:
            self.connection.execute(
                """
                INSERT INTO timeline_checkpoint (
                    user_id, assistant_id, group_id, last_timeline_memory_id,
                    last_generated_at, last_consumed_fact_created_at,
                    last_consumed_fact_id, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(user_id, assistant_id, group_id) DO UPDATE SET
                    last_timeline_memory_id = excluded.last_timeline_memory_id,
                    last_generated_at = excluded.last_generated_at,
                    last_consumed_fact_created_at = excluded.last_consumed_fact_created_at,
                    last_consumed_fact_id = excluded.last_consumed_fact_id,
                    updated_at = excluded.updated_at
                """,
                (
                    user_id,
                    assistant_id,
                    normalized_group_id,
                    last_timeline_memory_id,
                    last_generated_at,
                    last_consumed_fact_created_at,
                    last_consumed_fact_id,
                    updated_at,
                ),
            )
            self.connection.commit()

    def get_fact_extract_seq(
        self,
        *,
        user_id: str,
        assistant_id: str,
        group_id: str | None,
        product: str,
    ) -> int | None:
        normalized_group_id = self._normalize_group_id(group_id)
        with self._lock:
            row = self.connection.execute(
                """
                SELECT last_seq
                FROM fact_extract_counter
                WHERE user_id = ? AND assistant_id = ? AND group_id = ? AND product = ?
                """,
                (user_id, assistant_id, normalized_group_id, product),
            ).fetchone()
        if row is None:
            return None
        return int(row["last_seq"])

    def next_fact_extract_seq(
        self,
        *,
        user_id: str,
        assistant_id: str,
        group_id: str | None,
        product: str,
        initial_seq: int,
        updated_at: str,
    ) -> int:
        normalized_group_id = self._normalize_group_id(group_id)
        with self._lock:
            row = self.connection.execute(
                """
                SELECT last_seq
                FROM fact_extract_counter
                WHERE user_id = ? AND assistant_id = ? AND group_id = ? AND product = ?
                """,
                (user_id, assistant_id, normalized_group_id, product),
            ).fetchone()
            if row is None:
                next_seq = initial_seq
                self.connection.execute(
                    """
                    INSERT INTO fact_extract_counter (
                        user_id, assistant_id, group_id, product, last_seq, updated_at
                    ) VALUES (?, ?, ?, ?, ?, ?)
                    """,
                    (user_id, assistant_id, normalized_group_id, product, next_seq, updated_at),
                )
            else:
                next_seq = int(row["last_seq"]) + 1
                self.connection.execute(
                    """
                    UPDATE fact_extract_counter
                    SET last_seq = ?, updated_at = ?
                    WHERE user_id = ? AND assistant_id = ? AND group_id = ? AND product = ?
                    """,
                    (next_seq, updated_at, user_id, assistant_id, normalized_group_id, product),
                )
            self.connection.commit()
        return next_seq

    def close(self) -> None:
        with self._lock:
            if self.connection is not None:
                self.connection.close()
                self.connection = None

    def _row_to_timeline_item(self, row: sqlite3.Row) -> dict[str, Any]:
        try:
            source_fact_ids = json.loads(row["source_fact_ids"])
        except (TypeError, json.JSONDecodeError):
            source_fact_ids = []
        return {
            "timeline_memory_id": row["id"],
            "user_id": row["user_id"],
            "assistant_id": row["assistant_id"],
            "group_id": row["group_id"] or None,
            "product": row["product"],
            "raw_content": row["raw_content"],
            "display_content": row["display_content"],
            "generated_at": row["generated_at"],
            "updated_at": row["updated_at"],
            "source_type": row["source_type"],
            "source_fact_ids": source_fact_ids,
        }

    def _normalize_group_id(self, group_id: str | None) -> str:
        return group_id or ""


class AsyncMySQLTimelineStore:
    def __init__(self, mysql_conf: dict[str, Any]):
        self.mysql_conf = mysql_conf
        self.master_engine = self._create_engine(mysql_conf["host_master"])
        self.slave_engine = self._create_engine(mysql_conf["host_slave"])
        self.master_session_factory = sessionmaker(bind=self.master_engine, class_=AsyncSession, expire_on_commit=False)
        self.slave_session_factory = sessionmaker(bind=self.slave_engine, class_=AsyncSession, expire_on_commit=False)
        self._schema_lock = asyncio.Lock()
        self._schema_ready = False

    def _create_engine(self, host: str) -> AsyncEngine:
        return create_async_engine(
            f"mysql+aiomysql://{self.mysql_conf['username']}:{self.mysql_conf['password']}@"
            f"{host}:{self.mysql_conf['port']}/{self.mysql_conf['db_name']}?charset=utf8mb4",
            pool_size=int(self.mysql_conf["pool_size"]),
            pool_recycle=3600,
            pool_pre_ping=True,
        )

    async def _ensure_schema(self) -> None:
        if self._schema_ready:
            return
        async with self._schema_lock:
            if self._schema_ready:
                return
            async with self.master_engine.begin() as conn:
                await conn.execute(text(TIMELINE_MEMORY_CREATE_TABLE_SQL))
                await conn.execute(text(TIMELINE_CHECKPOINT_CREATE_TABLE_SQL))
                await conn.execute(text(FACT_EXTRACT_COUNTER_CREATE_TABLE_SQL))
                index_exists_result = await conn.execute(text(TIMELINE_MEMORY_INDEX_EXISTS_SQL))
                index_exists = int(index_exists_result.scalar_one() or 0) > 0
                if not index_exists:
                    await conn.execute(text(TIMELINE_MEMORY_CREATE_INDEX_SQL))
            self._schema_ready = True

    async def _execute_write(self, query: str, params: dict[str, Any]) -> int:
        await self._ensure_schema()
        async with self.master_session_factory() as session:
            result = await session.execute(text(query), params)
            await session.commit()
            return int(result.rowcount or 0)

    async def _fetch_all(self, query: str, params: dict[str, Any], fallback_to_master_on_empty: bool = True) -> list[dict[str, Any]]:
        await self._ensure_schema()
        async with self.slave_session_factory() as session:
            result = await session.execute(text(query), params)
            rows = [dict(item) for item in result.mappings().all()]
        if rows or not fallback_to_master_on_empty:
            return rows
        async with self.master_session_factory() as session:
            result = await session.execute(text(query), params)
            return [dict(item) for item in result.mappings().all()]

    async def _fetch_one(self, query: str, params: dict[str, Any], fallback_to_master_on_empty: bool = True) -> dict[str, Any] | None:
        rows = await self._fetch_all(query, params, fallback_to_master_on_empty=fallback_to_master_on_empty)
        if not rows:
            return None
        return rows[0]

    async def create_timeline_memory(
        self,
        *,
        timeline_memory_id: str,
        user_id: str,
        assistant_id: str,
        group_id: str | None,
        product: str,
        raw_content: str,
        display_content: str,
        generated_at: str,
        updated_at: str | None,
        source_type: str,
        source_fact_ids: list[str],
    ) -> None:
        await self._execute_write(
            """
            INSERT INTO timeline_memory (
                id, user_id, assistant_id, group_id, product,
                raw_content, display_content, generated_at, updated_at,
                source_type, source_fact_ids
            ) VALUES (
                :id, :user_id, :assistant_id, :group_id, :product,
                :raw_content, :display_content, :generated_at, :updated_at,
                :source_type, CAST(:source_fact_ids AS JSON)
            )
            """,
            {
                "id": timeline_memory_id,
                "user_id": user_id,
                "assistant_id": assistant_id,
                "group_id": self._normalize_group_id(group_id),
                "product": product,
                "raw_content": raw_content,
                "display_content": display_content,
                "generated_at": generated_at,
                "updated_at": updated_at,
                "source_type": source_type,
                "source_fact_ids": json.dumps(source_fact_ids, ensure_ascii=False),
            },
        )

    async def list_timeline_memories(
        self,
        *,
        user_id: str,
        assistant_id: str,
        group_id: str | None,
        product: str,
        limit: int,
        cursor_generated_at: str | None,
        cursor_timeline_memory_id: str | None,
    ) -> list[dict[str, Any]]:
        query = """
            SELECT id, user_id, assistant_id, group_id, product,
                   raw_content, display_content, generated_at, updated_at,
                   source_type, source_fact_ids
            FROM timeline_memory
            WHERE user_id = :user_id AND assistant_id = :assistant_id AND group_id = :group_id
              AND product = :product
        """
        params: dict[str, Any] = {
            "user_id": user_id,
            "assistant_id": assistant_id,
            "group_id": self._normalize_group_id(group_id),
            "product": product,
            "limit": limit,
        }
        if cursor_generated_at is not None and cursor_timeline_memory_id is not None:
            query += """
              AND (
                    generated_at < :cursor_generated_at
                    OR (generated_at = :cursor_generated_at AND id < :cursor_timeline_memory_id)
              )
            """
            params["cursor_generated_at"] = cursor_generated_at
            params["cursor_timeline_memory_id"] = cursor_timeline_memory_id
        query += " ORDER BY generated_at DESC, id DESC LIMIT :limit"
        rows = await self._fetch_all(query, params)
        return [self._row_to_timeline_item(row) for row in rows]

    async def get_timeline_memory(self, *, timeline_memory_id: str) -> dict[str, Any] | None:
        row = await self._fetch_one(
            """
            SELECT id, user_id, assistant_id, group_id, product,
                   raw_content, display_content, generated_at, updated_at,
                   source_type, source_fact_ids
            FROM timeline_memory
            WHERE id = :id
            """,
            {"id": timeline_memory_id},
        )
        if row is None:
            return None
        return self._row_to_timeline_item(row)

    async def update_timeline_memory_display(
        self,
        *,
        timeline_memory_id: str,
        display_content: str,
        updated_at: str,
    ) -> bool:
        row_count = await self._execute_write(
            """
            UPDATE timeline_memory
            SET display_content = :display_content, updated_at = :updated_at
            WHERE id = :id
            """,
            {"display_content": display_content, "updated_at": updated_at, "id": timeline_memory_id},
        )
        return row_count > 0

    async def delete_timeline_memory(self, *, timeline_memory_id: str) -> bool:
        row_count = await self._execute_write(
            "DELETE FROM timeline_memory WHERE id = :id",
            {"id": timeline_memory_id},
        )
        return row_count > 0

    async def get_checkpoint(
        self,
        *,
        user_id: str,
        assistant_id: str,
        group_id: str | None,
    ) -> dict[str, Any] | None:
        row = await self._fetch_one(
            """
            SELECT user_id, assistant_id, group_id, last_timeline_memory_id,
                   last_generated_at, last_consumed_fact_created_at,
                   last_consumed_fact_id, updated_at
            FROM timeline_checkpoint
            WHERE user_id = :user_id AND assistant_id = :assistant_id AND group_id = :group_id
            """,
            {
                "user_id": user_id,
                "assistant_id": assistant_id,
                "group_id": self._normalize_group_id(group_id),
            },
        )
        if row is None:
            return None
        row["group_id"] = row["group_id"] or None
        return row

    async def upsert_checkpoint(
        self,
        *,
        user_id: str,
        assistant_id: str,
        group_id: str | None,
        last_timeline_memory_id: str,
        last_generated_at: str,
        last_consumed_fact_created_at: str | None,
        last_consumed_fact_id: str | None,
        updated_at: str,
    ) -> None:
        await self._execute_write(
            """
            INSERT INTO timeline_checkpoint (
                user_id, assistant_id, group_id, last_timeline_memory_id,
                last_generated_at, last_consumed_fact_created_at,
                last_consumed_fact_id, updated_at
            ) VALUES (
                :user_id, :assistant_id, :group_id, :last_timeline_memory_id,
                :last_generated_at, :last_consumed_fact_created_at,
                :last_consumed_fact_id, :updated_at
            )
            ON DUPLICATE KEY UPDATE
                last_timeline_memory_id = VALUES(last_timeline_memory_id),
                last_generated_at = VALUES(last_generated_at),
                last_consumed_fact_created_at = VALUES(last_consumed_fact_created_at),
                last_consumed_fact_id = VALUES(last_consumed_fact_id),
                updated_at = VALUES(updated_at)
            """,
            {
                "user_id": user_id,
                "assistant_id": assistant_id,
                "group_id": self._normalize_group_id(group_id),
                "last_timeline_memory_id": last_timeline_memory_id,
                "last_generated_at": last_generated_at,
                "last_consumed_fact_created_at": last_consumed_fact_created_at,
                "last_consumed_fact_id": last_consumed_fact_id,
                "updated_at": updated_at,
            },
        )

    async def get_fact_extract_seq(
        self,
        *,
        user_id: str,
        assistant_id: str,
        group_id: str | None,
        product: str,
    ) -> int | None:
        row = await self._fetch_one(
            """
            SELECT last_seq
            FROM fact_extract_counter
            WHERE user_id = :user_id AND assistant_id = :assistant_id AND group_id = :group_id AND product = :product
            """,
            {
                "user_id": user_id,
                "assistant_id": assistant_id,
                "group_id": self._normalize_group_id(group_id),
                "product": product,
            },
        )
        if row is None:
            return None
        return int(row["last_seq"])

    async def next_fact_extract_seq(
        self,
        *,
        user_id: str,
        assistant_id: str,
        group_id: str | None,
        product: str,
        initial_seq: int,
        updated_at: str,
    ) -> int:
        current = await self.get_fact_extract_seq(
            user_id=user_id,
            assistant_id=assistant_id,
            group_id=group_id,
            product=product,
        )
        if current is None:
            next_seq = initial_seq
            await self._execute_write(
                """
                INSERT INTO fact_extract_counter (
                    user_id, assistant_id, group_id, product, last_seq, updated_at
                ) VALUES (:user_id, :assistant_id, :group_id, :product, :last_seq, :updated_at)
                """,
                {
                    "user_id": user_id,
                    "assistant_id": assistant_id,
                    "group_id": self._normalize_group_id(group_id),
                    "product": product,
                    "last_seq": next_seq,
                    "updated_at": updated_at,
                },
            )
            return next_seq

        next_seq = current + 1
        await self._execute_write(
            """
            UPDATE fact_extract_counter
            SET last_seq = :last_seq, updated_at = :updated_at
            WHERE user_id = :user_id AND assistant_id = :assistant_id AND group_id = :group_id AND product = :product
            """,
            {
                "last_seq": next_seq,
                "updated_at": updated_at,
                "user_id": user_id,
                "assistant_id": assistant_id,
                "group_id": self._normalize_group_id(group_id),
                "product": product,
            },
        )
        return next_seq

    async def close(self) -> None:
        await self.master_engine.dispose()
        await self.slave_engine.dispose()

    def _row_to_timeline_item(self, row: dict[str, Any]) -> dict[str, Any]:
        raw_source_fact_ids = row.get("source_fact_ids")
        if isinstance(raw_source_fact_ids, str):
            try:
                source_fact_ids = json.loads(raw_source_fact_ids)
            except (TypeError, json.JSONDecodeError):
                source_fact_ids = []
        elif isinstance(raw_source_fact_ids, list):
            source_fact_ids = raw_source_fact_ids
        else:
            source_fact_ids = []
        return {
            "timeline_memory_id": row["id"],
            "user_id": row["user_id"],
            "assistant_id": row["assistant_id"],
            "group_id": row["group_id"] or None,
            "product": row["product"],
            "raw_content": row["raw_content"],
            "display_content": row["display_content"],
            "generated_at": row["generated_at"],
            "updated_at": row["updated_at"],
            "source_type": row["source_type"],
            "source_fact_ids": source_fact_ids,
        }

    def _normalize_group_id(self, group_id: str | None) -> str:
        return group_id or ""


class TimelineStore:
    def __init__(
        self,
        *,
        provider: str,
        sqlite_db_path: str | None = None,
        mysql_conf: dict[str, Any] | None = None,
    ):
        normalized_provider = (provider or "sqlite").strip().lower()
        self.provider = normalized_provider
        if normalized_provider == "sqlite":
            if not sqlite_db_path:
                raise ValueError("timeline sqlite 模式必须提供 sqlite_db_path。")
            self._sqlite_impl = SQLiteTimelineStore(sqlite_db_path)
            self._mysql_impl = None
        elif normalized_provider == "mysql":
            if mysql_conf is None:
                raise ValueError("timeline mysql 模式必须提供 mysql_conf。")
            self._sqlite_impl = None
            self._mysql_impl = AsyncMySQLTimelineStore(mysql_conf)
        else:
            raise ValueError(f"unsupported timeline store provider: {provider}")

    async def create_timeline_memory(self, **kwargs) -> None:
        if self._mysql_impl is not None:
            await self._mysql_impl.create_timeline_memory(**kwargs)
            return
        await asyncio.to_thread(self._sqlite_impl.create_timeline_memory, **kwargs)

    async def list_timeline_memories(self, **kwargs) -> list[dict[str, Any]]:
        if self._mysql_impl is not None:
            return await self._mysql_impl.list_timeline_memories(**kwargs)
        return await asyncio.to_thread(self._sqlite_impl.list_timeline_memories, **kwargs)

    async def get_timeline_memory(self, **kwargs) -> dict[str, Any] | None:
        if self._mysql_impl is not None:
            return await self._mysql_impl.get_timeline_memory(**kwargs)
        return await asyncio.to_thread(self._sqlite_impl.get_timeline_memory, **kwargs)

    async def update_timeline_memory_display(self, **kwargs) -> bool:
        if self._mysql_impl is not None:
            return await self._mysql_impl.update_timeline_memory_display(**kwargs)
        return await asyncio.to_thread(self._sqlite_impl.update_timeline_memory_display, **kwargs)

    async def delete_timeline_memory(self, **kwargs) -> bool:
        if self._mysql_impl is not None:
            return await self._mysql_impl.delete_timeline_memory(**kwargs)
        return await asyncio.to_thread(self._sqlite_impl.delete_timeline_memory, **kwargs)

    async def get_checkpoint(self, **kwargs) -> dict[str, Any] | None:
        if self._mysql_impl is not None:
            return await self._mysql_impl.get_checkpoint(**kwargs)
        return await asyncio.to_thread(self._sqlite_impl.get_checkpoint, **kwargs)

    async def upsert_checkpoint(self, **kwargs) -> None:
        if self._mysql_impl is not None:
            await self._mysql_impl.upsert_checkpoint(**kwargs)
            return
        await asyncio.to_thread(self._sqlite_impl.upsert_checkpoint, **kwargs)

    async def get_fact_extract_seq(self, **kwargs) -> int | None:
        if self._mysql_impl is not None:
            return await self._mysql_impl.get_fact_extract_seq(**kwargs)
        return await asyncio.to_thread(self._sqlite_impl.get_fact_extract_seq, **kwargs)

    async def next_fact_extract_seq(self, **kwargs) -> int:
        if self._mysql_impl is not None:
            return await self._mysql_impl.next_fact_extract_seq(**kwargs)
        return await asyncio.to_thread(self._sqlite_impl.next_fact_extract_seq, **kwargs)

    async def close(self) -> None:
        if self._mysql_impl is not None:
            await self._mysql_impl.close()
            return
        await asyncio.to_thread(self._sqlite_impl.close)
