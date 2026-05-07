"""独立的 fact_extract_counter 存储, 不依赖 timeline 配置即可工作。"""

import asyncio
import sqlite3
import threading
from typing import Any

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, create_async_engine
from sqlalchemy.orm import sessionmaker


# ---------------------------------------------------------------------------
# 返回值类型
# ---------------------------------------------------------------------------

class FactSeqInfo:
    """单次 next 调用的返回结果。"""
    __slots__ = ("seq", "msg_cursor")

    def __init__(self, seq: int, msg_cursor: int):
        self.seq = seq
        self.msg_cursor = msg_cursor


# ---------------------------------------------------------------------------
# SQLite 实现
# ---------------------------------------------------------------------------

_SQLITE_CREATE_TABLE = """
CREATE TABLE IF NOT EXISTS fact_extract_counter (
    user_id TEXT NOT NULL,
    assistant_id TEXT NOT NULL,
    group_id TEXT,
    product TEXT NOT NULL,
    last_seq INTEGER NOT NULL,
    last_msg_cursor INTEGER NOT NULL DEFAULT 0,
    updated_at TEXT NOT NULL,
    PRIMARY KEY (user_id, assistant_id, group_id, product)
)
"""

_SQLITE_ADD_MSG_CURSOR_COLUMN = """
ALTER TABLE fact_extract_counter ADD COLUMN last_msg_cursor INTEGER NOT NULL DEFAULT 0
"""


class SQLiteFactSeqStore:
    def __init__(self, db_path: str):
        self.db_path = db_path
        self.connection = sqlite3.connect(self.db_path, check_same_thread=False)
        self.connection.row_factory = sqlite3.Row
        self._lock = threading.Lock()
        self._create_tables()

    def _create_tables(self) -> None:
        with self._lock:
            self.connection.execute(_SQLITE_CREATE_TABLE)
            # 兼容已有表: 如果表已存在但缺少 last_msg_cursor 列, 尝试追加
            try:
                self.connection.execute(_SQLITE_ADD_MSG_CURSOR_COLUMN)
            except sqlite3.OperationalError:
                pass  # 列已存在, 忽略
            self.connection.commit()

    def get_fact_extract_seq(
        self,
        *,
        user_id: str,
        assistant_id: str,
        group_id: str | None,
        product: str,
    ) -> FactSeqInfo | None:
        normalized_group_id = self._normalize_group_id(group_id)
        with self._lock:
            row = self.connection.execute(
                """
                SELECT last_seq, last_msg_cursor
                FROM fact_extract_counter
                WHERE user_id = ? AND assistant_id = ? AND group_id = ? AND product = ?
                """,
                (user_id, assistant_id, normalized_group_id, product),
            ).fetchone()
        if row is None:
            return None
        return FactSeqInfo(seq=int(row["last_seq"]), msg_cursor=int(row["last_msg_cursor"]))

    def next_fact_extract_seq(
        self,
        *,
        user_id: str,
        assistant_id: str,
        group_id: str | None,
        product: str,
        initial_seq: int,
        msg_count: int,
        updated_at: str,
    ) -> FactSeqInfo:
        normalized_group_id = self._normalize_group_id(group_id)
        with self._lock:
            row = self.connection.execute(
                """
                SELECT last_seq, last_msg_cursor
                FROM fact_extract_counter
                WHERE user_id = ? AND assistant_id = ? AND group_id = ? AND product = ?
                """,
                (user_id, assistant_id, normalized_group_id, product),
            ).fetchone()
            if row is None:
                next_seq = initial_seq
                next_msg_cursor = msg_count
                self.connection.execute(
                    """
                    INSERT INTO fact_extract_counter (
                        user_id, assistant_id, group_id, product, last_seq, last_msg_cursor, updated_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?)
                    """,
                    (user_id, assistant_id, normalized_group_id, product, next_seq, next_msg_cursor, updated_at),
                )
            else:
                next_seq = int(row["last_seq"]) + 1
                next_msg_cursor = int(row["last_msg_cursor"]) + msg_count
                self.connection.execute(
                    """
                    UPDATE fact_extract_counter
                    SET last_seq = ?, last_msg_cursor = ?, updated_at = ?
                    WHERE user_id = ? AND assistant_id = ? AND group_id = ? AND product = ?
                    """,
                    (next_seq, next_msg_cursor, updated_at, user_id, assistant_id, normalized_group_id, product),
                )
            self.connection.commit()
        return FactSeqInfo(seq=next_seq, msg_cursor=next_msg_cursor)

    def close(self) -> None:
        with self._lock:
            if self.connection is not None:
                self.connection.close()
                self.connection = None

    @staticmethod
    def _normalize_group_id(group_id: str | None) -> str:
        return group_id or ""


# ---------------------------------------------------------------------------
# MySQL 实现
# ---------------------------------------------------------------------------

_MYSQL_CREATE_TABLE = """
CREATE TABLE IF NOT EXISTS fact_extract_counter (
    user_id VARCHAR(128) NOT NULL,
    assistant_id VARCHAR(128) NOT NULL,
    group_id VARCHAR(128) NOT NULL DEFAULT '',
    product VARCHAR(128) NOT NULL,
    last_seq BIGINT NOT NULL,
    last_msg_cursor BIGINT NOT NULL DEFAULT 0,
    updated_at VARCHAR(64) NOT NULL,
    PRIMARY KEY (user_id, assistant_id, group_id, product)
) CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci
"""

_MYSQL_ADD_MSG_CURSOR_COLUMN = """
ALTER TABLE fact_extract_counter ADD COLUMN last_msg_cursor BIGINT NOT NULL DEFAULT 0
"""


class AsyncMySQLFactSeqStore:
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
                await conn.execute(text(_MYSQL_CREATE_TABLE))
                # 兼容已有表: 尝试追加 last_msg_cursor 列
                try:
                    await conn.execute(text(_MYSQL_ADD_MSG_CURSOR_COLUMN))
                except Exception:
                    pass  # 列已存在
            self._schema_ready = True

    async def _execute_write(self, query: str, params: dict[str, Any]) -> int:
        await self._ensure_schema()
        async with self.master_session_factory() as session:
            result = await session.execute(text(query), params)
            await session.commit()
            return int(result.rowcount or 0)

    async def _fetch_one(self, query: str, params: dict[str, Any]) -> dict[str, Any] | None:
        await self._ensure_schema()
        async with self.slave_session_factory() as session:
            result = await session.execute(text(query), params)
            row = result.mappings().first()
            if row is None:
                return None
            return dict(row)

    async def get_fact_extract_seq(
        self,
        *,
        user_id: str,
        assistant_id: str,
        group_id: str | None,
        product: str,
    ) -> FactSeqInfo | None:
        row = await self._fetch_one(
            """
            SELECT last_seq, last_msg_cursor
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
        return FactSeqInfo(seq=int(row["last_seq"]), msg_cursor=int(row.get("last_msg_cursor", 0)))

    async def next_fact_extract_seq(
        self,
        *,
        user_id: str,
        assistant_id: str,
        group_id: str | None,
        product: str,
        initial_seq: int,
        msg_count: int,
        updated_at: str,
    ) -> FactSeqInfo:
        current = await self.get_fact_extract_seq(
            user_id=user_id,
            assistant_id=assistant_id,
            group_id=group_id,
            product=product,
        )
        if current is None:
            next_seq = initial_seq
            next_msg_cursor = msg_count
            await self._execute_write(
                """
                INSERT INTO fact_extract_counter (
                    user_id, assistant_id, group_id, product, last_seq, last_msg_cursor, updated_at
                ) VALUES (:user_id, :assistant_id, :group_id, :product, :last_seq, :last_msg_cursor, :updated_at)
                """,
                {
                    "user_id": user_id,
                    "assistant_id": assistant_id,
                    "group_id": self._normalize_group_id(group_id),
                    "product": product,
                    "last_seq": next_seq,
                    "last_msg_cursor": next_msg_cursor,
                    "updated_at": updated_at,
                },
            )
            return FactSeqInfo(seq=next_seq, msg_cursor=next_msg_cursor)

        next_seq = current.seq + 1
        next_msg_cursor = current.msg_cursor + msg_count
        await self._execute_write(
            """
            UPDATE fact_extract_counter
            SET last_seq = :last_seq, last_msg_cursor = :last_msg_cursor, updated_at = :updated_at
            WHERE user_id = :user_id AND assistant_id = :assistant_id AND group_id = :group_id AND product = :product
            """,
            {
                "last_seq": next_seq,
                "last_msg_cursor": next_msg_cursor,
                "updated_at": updated_at,
                "user_id": user_id,
                "assistant_id": assistant_id,
                "group_id": self._normalize_group_id(group_id),
                "product": product,
            },
        )
        return FactSeqInfo(seq=next_seq, msg_cursor=next_msg_cursor)

    async def close(self) -> None:
        await self.master_engine.dispose()
        await self.slave_engine.dispose()

    @staticmethod
    def _normalize_group_id(group_id: str | None) -> str:
        return group_id or ""


# ---------------------------------------------------------------------------
# 门面类
# ---------------------------------------------------------------------------

class FactSeqStore:
    """统一的 fact seq 计数器门面, 代理 sqlite 或 mysql 实现。"""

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
                raise ValueError("fact_seq sqlite 模式必须提供 sqlite_db_path。")
            self._sqlite_impl = SQLiteFactSeqStore(sqlite_db_path)
            self._mysql_impl = None
        elif normalized_provider == "mysql":
            if mysql_conf is None:
                raise ValueError("fact_seq mysql 模式必须提供 mysql_conf。")
            self._sqlite_impl = None
            self._mysql_impl = AsyncMySQLFactSeqStore(mysql_conf)
        else:
            raise ValueError(f"unsupported fact_seq store provider: {provider}")

    async def get_fact_extract_seq(self, **kwargs) -> FactSeqInfo | None:
        if self._mysql_impl is not None:
            return await self._mysql_impl.get_fact_extract_seq(**kwargs)
        return await asyncio.to_thread(self._sqlite_impl.get_fact_extract_seq, **kwargs)

    async def next_fact_extract_seq(self, **kwargs) -> FactSeqInfo:
        if self._mysql_impl is not None:
            return await self._mysql_impl.next_fact_extract_seq(**kwargs)
        return await asyncio.to_thread(self._sqlite_impl.next_fact_extract_seq, **kwargs)

    async def close(self) -> None:
        if self._mysql_impl is not None:
            await self._mysql_impl.close()
            return
        await asyncio.to_thread(self._sqlite_impl.close)
