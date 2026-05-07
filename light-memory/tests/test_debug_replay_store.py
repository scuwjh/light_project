from datetime import datetime, timezone
from pathlib import Path
from tempfile import TemporaryDirectory

from debug_replay_store import AnchorVersionRecord, DebugReplayStore, FactVersionRecord


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def test_fact_versions_snapshot() -> None:
    with TemporaryDirectory() as tmp_dir:
        db_path = Path(tmp_dir) / "debug_replay.db"
        store = DebugReplayStore(str(db_path))
        created_at = _now_iso()

        store.add_fact_versions(
            [
                FactVersionRecord(
                    logical_memory_id="m1",
                    event="ADD",
                    content="alpha",
                    embedding=[1.0, 0.0],
                    user_id="u1",
                    assistant_id="a1",
                    group_id="g1",
                    product="hibae",
                    memory_layer="fact",
                    memory_type="default",
                    fact_extract_seq=1,
                    extract_msg_cursor=10,
                    source_log_id="log-1",
                    created_at=created_at,
                ),
                FactVersionRecord(
                    logical_memory_id="m2",
                    event="ADD",
                    content="beta",
                    embedding=[0.0, 1.0],
                    user_id="u1",
                    assistant_id="a1",
                    group_id="g1",
                    product="hibae",
                    memory_layer="fact",
                    memory_type="default",
                    fact_extract_seq=1,
                    extract_msg_cursor=10,
                    source_log_id="log-1",
                    created_at=created_at,
                ),
                FactVersionRecord(
                    logical_memory_id="m1",
                    event="UPDATE",
                    content="alpha-new",
                    embedding=[0.8, 0.2],
                    user_id="u1",
                    assistant_id="a1",
                    group_id="g1",
                    product="hibae",
                    memory_layer="fact",
                    memory_type="default",
                    fact_extract_seq=2,
                    extract_msg_cursor=20,
                    source_log_id="log-2",
                    created_at=created_at,
                ),
                FactVersionRecord(
                    logical_memory_id="m2",
                    event="DELETE",
                    content=None,
                    embedding=None,
                    user_id="u1",
                    assistant_id="a1",
                    group_id="g1",
                    product="hibae",
                    memory_layer="fact",
                    memory_type="default",
                    fact_extract_seq=3,
                    extract_msg_cursor=30,
                    source_log_id="log-3",
                    created_at=created_at,
                ),
            ]
        )

        cursor_15 = store.list_active_fact_versions(
            user_id="u1",
            assistant_id="a1",
            group_id="g1",
            product="hibae",
            max_extract_msg_cursor=15,
        )
        assert {item["logical_memory_id"] for item in cursor_15} == {"m1", "m2"}

        cursor_25 = store.list_active_fact_versions(
            user_id="u1",
            assistant_id="a1",
            group_id="g1",
            product="hibae",
            max_extract_msg_cursor=25,
        )
        m1 = next(item for item in cursor_25 if item["logical_memory_id"] == "m1")
        assert m1["content"] == "alpha-new"
        assert {item["logical_memory_id"] for item in cursor_25} == {"m1", "m2"}

        cursor_35 = store.list_active_fact_versions(
            user_id="u1",
            assistant_id="a1",
            group_id="g1",
            product="hibae",
            max_extract_msg_cursor=35,
        )
        assert {item["logical_memory_id"] for item in cursor_35} == {"m1"}

        seq_limited = store.list_active_fact_versions(
            user_id="u1",
            assistant_id="a1",
            group_id="g1",
            product="hibae",
            max_extract_msg_cursor=35,
            max_fact_extract_seq=1,
        )
        assert {item["logical_memory_id"] for item in seq_limited} == {"m1", "m2"}

        store.close()


def test_fact_versions_without_product_filter() -> None:
    with TemporaryDirectory() as tmp_dir:
        db_path = Path(tmp_dir) / "debug_replay.db"
        store = DebugReplayStore(str(db_path))
        created_at = _now_iso()

        store.add_fact_versions(
            [
                FactVersionRecord(
                    logical_memory_id="m1",
                    event="ADD",
                    content="alpha",
                    embedding=[1.0, 0.0],
                    user_id="u1",
                    assistant_id="a1",
                    group_id="g1",
                    product="p1",
                    memory_layer="fact",
                    memory_type="default",
                    fact_extract_seq=1,
                    extract_msg_cursor=10,
                    source_log_id="log-1",
                    created_at=created_at,
                ),
                FactVersionRecord(
                    logical_memory_id="m2",
                    event="ADD",
                    content="beta",
                    embedding=[0.0, 1.0],
                    user_id="u1",
                    assistant_id="a1",
                    group_id="g1",
                    product="p2",
                    memory_layer="fact",
                    memory_type="default",
                    fact_extract_seq=1,
                    extract_msg_cursor=10,
                    source_log_id="log-1",
                    created_at=created_at,
                ),
            ]
        )

        no_product_filtered = store.list_active_fact_versions(
            user_id="u1",
            assistant_id="a1",
            group_id="g1",
            max_extract_msg_cursor=10,
        )
        assert {item["logical_memory_id"] for item in no_product_filtered} == {"m1", "m2"}

        product_filtered = store.list_active_fact_versions(
            user_id="u1",
            assistant_id="a1",
            group_id="g1",
            product="p1",
            max_extract_msg_cursor=10,
        )
        assert {item["logical_memory_id"] for item in product_filtered} == {"m1"}

        store.close()


def test_anchor_versions_and_state_read() -> None:
    with TemporaryDirectory() as tmp_dir:
        db_path = Path(tmp_dir) / "debug_replay.db"
        store = DebugReplayStore(str(db_path))
        created_at = _now_iso()

        store.connection.execute(
            """
            CREATE TABLE IF NOT EXISTS memory_anchor_state (
                user_id TEXT NOT NULL,
                agent_id TEXT NOT NULL,
                run_id TEXT NOT NULL,
                anchor_content TEXT NOT NULL,
                word_count INTEGER NOT NULL DEFAULT 0,
                created_at DATETIME NOT NULL,
                updated_at DATETIME NOT NULL,
                PRIMARY KEY (user_id, agent_id, run_id)
            )
            """
        )
        store.connection.execute(
            """
            INSERT INTO memory_anchor_state (
                user_id, agent_id, run_id, anchor_content, word_count, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            ("u1", "a1", "g1", "anchor-v1", 2, created_at, created_at),
        )
        store.connection.commit()

        anchor_state = store.get_memory_anchor_state(user_id="u1", assistant_id="a1", group_id="g1")
        assert anchor_state is not None
        assert anchor_state["anchor_content"] == "anchor-v1"
        assert anchor_state["word_count"] == 2

        store.add_anchor_version(
            AnchorVersionRecord(
                user_id="u1",
                assistant_id="a1",
                group_id="g1",
                product="hibae",
                anchor_content="anchor-v2",
                word_count=2,
                fact_extract_seq=5,
                extract_msg_cursor=100,
                source_log_id="log-a",
                created_at=created_at,
            )
        )
        row = store.connection.execute("SELECT COUNT(*) FROM debug_anchor_versions").fetchone()
        assert row is not None
        assert int(row[0]) == 1

        # get_anchor_version_at_cursor: cursor 命中
        result = store.get_anchor_version_at_cursor(
            user_id="u1",
            assistant_id="a1",
            group_id="g1",
            product="hibae",
            max_extract_msg_cursor=100,
        )
        assert result is not None
        assert result["anchor_content"] == "anchor-v2"
        assert result["extract_msg_cursor"] == 100

        # get_anchor_version_at_cursor: cursor 过小，应返回 None
        result_none = store.get_anchor_version_at_cursor(
            user_id="u1",
            assistant_id="a1",
            group_id="g1",
            product="hibae",
            max_extract_msg_cursor=50,
        )
        assert result_none is None

        store.close()


def test_anchor_state_legacy_null_run_id() -> None:
    with TemporaryDirectory() as tmp_dir:
        db_path = Path(tmp_dir) / "debug_replay.db"
        store = DebugReplayStore(str(db_path))
        created_at = _now_iso()

        store.connection.execute(
            """
            CREATE TABLE IF NOT EXISTS memory_anchor_state (
                user_id TEXT NOT NULL,
                agent_id TEXT NOT NULL,
                run_id TEXT,
                anchor_content TEXT NOT NULL,
                word_count INTEGER NOT NULL DEFAULT 0,
                created_at DATETIME NOT NULL,
                updated_at DATETIME NOT NULL
            )
            """
        )
        store.connection.execute(
            """
            INSERT INTO memory_anchor_state (
                user_id, agent_id, run_id, anchor_content, word_count, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            ("u1", "a1", None, "anchor-null", 2, created_at, created_at),
        )
        store.connection.commit()

        anchor_state = store.get_memory_anchor_state(user_id="u1", assistant_id="a1", group_id=None)
        assert anchor_state is not None
        assert anchor_state["anchor_content"] == "anchor-null"

        store.close()


def main() -> None:
    test_fact_versions_snapshot()
    test_fact_versions_without_product_filter()
    test_anchor_versions_and_state_read()
    test_anchor_state_legacy_null_run_id()
    print("debug replay store tests passed")


if __name__ == "__main__":
    main()
