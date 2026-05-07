from __future__ import annotations

import difflib
import json
import re
import tarfile
from collections import Counter, defaultdict
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import streamlit as st


DEFAULT_ARCHIVE_PATH = Path("/data/shi/sync/mem0.tgz")
ADD_PATTERN = re.compile(r"mem0/memory/(?P<user_id>\d+)\.add\.json$")
UPDATE_PATTERN = re.compile(r"mem0/memory/mem_id\.(?P<user_id>\d+)\.batch(?P<batch_index>\d+)\.update\.json$")
SNAPSHOT_PATTERN = re.compile(r"mem0/memory/mem_id\.(?P<user_id>\d+)\.json$")


@dataclass(frozen=True)
class MemoryEvent:
    event_type: str
    memory_id: str
    memory_text: str
    created_at: str
    updated_at: str
    batch_index: int | None
    version: int | None
    belong_role: str
    agent_id: str
    user_id: str
    belong_id: str
    run_id: str
    metadata: dict[str, Any]
    raw: dict[str, Any]


def build_file_snapshot(path: Path) -> str:
    stat = path.stat()
    return f"{stat.st_size}:{stat.st_mtime_ns}"


@st.cache_data(show_spinner=False)
def cached_load_archive(archive_path: str, snapshot: str) -> dict[str, Any]:
    del snapshot
    return load_archive(Path(archive_path))


def load_archive(archive_path: Path) -> dict[str, Any]:
    readme_text = ""
    user_buckets: dict[str, dict[str, Any]] = defaultdict(
        lambda: {
            "add_events": [],
            "update_events": [],
            "snapshot_ids": [],
            "snapshot_file": "",
            "add_file": "",
            "update_files": [],
        }
    )

    with tarfile.open(archive_path, "r:gz") as tar:
        for member in tar.getmembers():
            if not member.isfile():
                continue
            name = member.name
            raw_text = tar.extractfile(member).read().decode("utf-8")

            if name.endswith("readme.md"):
                readme_text = raw_text
                continue

            add_match = ADD_PATTERN.match(name)
            if add_match:
                user_id = add_match.group("user_id")
                user_buckets[user_id]["add_file"] = name
                for row in _safe_load_json_rows(raw_text):
                    user_buckets[user_id]["add_events"].append(_build_event("add", row, batch_index=None))
                continue

            update_match = UPDATE_PATTERN.match(name)
            if update_match:
                user_id = update_match.group("user_id")
                batch_index = int(update_match.group("batch_index"))
                user_buckets[user_id]["update_files"].append(name)
                for row in _safe_load_json_rows(raw_text):
                    user_buckets[user_id]["update_events"].append(_build_event("update", row, batch_index=batch_index))
                continue

            snapshot_match = SNAPSHOT_PATTERN.match(name)
            if snapshot_match:
                user_id = snapshot_match.group("user_id")
                user_buckets[user_id]["snapshot_file"] = name
                user_buckets[user_id]["snapshot_ids"] = _parse_snapshot_ids(raw_text)

    users: dict[str, Any] = {}
    for user_id, bucket in sorted(user_buckets.items()):
        add_events = sorted(bucket["add_events"], key=lambda item: (item.created_at, item.memory_id))
        update_events = sorted(
            bucket["update_events"],
            key=lambda item: (
                item.batch_index if item.batch_index is not None else -1,
                item.version if item.version is not None else -1,
                item.updated_at,
                item.memory_id,
            ),
        )
        memory_histories = _build_memory_histories(add_events, update_events, bucket["snapshot_ids"])
        users[user_id] = {
            "user_id": user_id,
            "add_events": add_events,
            "update_events": update_events,
            "snapshot_ids": list(bucket["snapshot_ids"]),
            "snapshot_file": bucket["snapshot_file"],
            "add_file": bucket["add_file"],
            "update_files": sorted(bucket["update_files"]),
            "memory_histories": memory_histories,
            "summary": _build_user_summary(user_id, add_events, update_events, bucket["snapshot_ids"], memory_histories),
            "batch_summary": _build_batch_summary(update_events),
        }

    archive_summary = _build_archive_summary(users)
    return {
        "archive_path": archive_path.as_posix(),
        "readme_text": readme_text,
        "users": users,
        "archive_summary": archive_summary,
    }


def _safe_load_json_rows(raw_text: str) -> list[dict[str, Any]]:
    text = raw_text.strip()
    if not text or text in {"null", "None"}:
        return []
    payload = json.loads(text)
    if isinstance(payload, list):
        return [row for row in payload if isinstance(row, dict)]
    return []


def _parse_snapshot_ids(raw_text: str) -> list[str]:
    text = raw_text.strip()
    if not text or text in {"null", "None"}:
        return []
    if text.startswith("["):
        payload = json.loads(text)
        return [str(item).strip() for item in payload if str(item).strip()]
    return [line.strip().strip('"') for line in raw_text.splitlines() if line.strip()]


def _build_event(event_type: str, row: dict[str, Any], *, batch_index: int | None) -> MemoryEvent:
    metadata = _safe_load_metadata(row.get("metadata"))
    return MemoryEvent(
        event_type=event_type,
        memory_id=str(row.get("memory_id", "")).strip(),
        memory_text=str(row.get("memory", "")).strip(),
        created_at=str(row.get("created_at", "")).strip(),
        updated_at=str(row.get("updated_at", "")).strip(),
        batch_index=batch_index,
        version=int(row.get("version")) if row.get("version") is not None else None,
        belong_role=_normalize_role(row.get("belong_role"), metadata.get("belong_role")),
        agent_id=str(row.get("agent_id", metadata.get("agent_id", ""))).strip(),
        user_id=str(row.get("user_id", metadata.get("user_id", ""))).strip(),
        belong_id=str(row.get("belong_id", metadata.get("belong_id", ""))).strip(),
        run_id=str(row.get("run_id", metadata.get("run_id", ""))).strip(),
        metadata=metadata,
        raw=row,
    )


def _safe_load_metadata(value: Any) -> dict[str, Any]:
    if isinstance(value, dict):
        return value
    if not isinstance(value, str) or not value.strip():
        return {}
    try:
        payload = json.loads(value)
    except json.JSONDecodeError:
        return {}
    return payload if isinstance(payload, dict) else {}


def _normalize_role(*values: Any) -> str:
    for value in values:
        if value in {0, "0", "user"}:
            return "user"
        if value in {1, "1", "assistant"}:
            return "assistant"
        text = str(value).strip().lower()
        if text in {"user", "assistant"}:
            return text
    return "unknown"


def _build_memory_histories(
    add_events: list[MemoryEvent],
    update_events: list[MemoryEvent],
    snapshot_ids: list[str],
) -> dict[str, dict[str, Any]]:
    histories: dict[str, dict[str, Any]] = {}
    for event in add_events:
        entry = histories.setdefault(
            event.memory_id,
            {"memory_id": event.memory_id, "add_event": None, "update_events": [], "is_active": False},
        )
        entry["add_event"] = event
    for event in update_events:
        entry = histories.setdefault(
            event.memory_id,
            {"memory_id": event.memory_id, "add_event": None, "update_events": [], "is_active": False},
        )
        entry["update_events"].append(event)
    snapshot_set = set(snapshot_ids)
    for memory_id, entry in histories.items():
        updates = sorted(
            entry["update_events"],
            key=lambda item: (
                item.version if item.version is not None else -1,
                item.batch_index if item.batch_index is not None else -1,
                item.updated_at,
            ),
        )
        add_event = entry["add_event"]
        timeline = ([add_event] if add_event is not None else []) + updates
        latest_event = updates[-1] if updates else add_event
        entry["update_events"] = updates
        entry["timeline"] = [item for item in timeline if item is not None]
        entry["latest_event"] = latest_event
        entry["initial_text"] = add_event.memory_text if add_event is not None else (timeline[0].memory_text if timeline else "")
        entry["latest_text"] = latest_event.memory_text if latest_event is not None else ""
        entry["is_active"] = memory_id in snapshot_set
        entry["update_count"] = len(updates)
        entry["belong_role"] = latest_event.belong_role if latest_event is not None else "unknown"
        entry["message_count"] = len(latest_event.metadata.get("message_ids", [])) if latest_event is not None else 0
        entry["last_updated_at"] = latest_event.updated_at if latest_event is not None else ""
    return histories


def _build_user_summary(
    user_id: str,
    add_events: list[MemoryEvent],
    update_events: list[MemoryEvent],
    snapshot_ids: list[str],
    memory_histories: dict[str, dict[str, Any]],
) -> dict[str, Any]:
    active_histories = [item for item in memory_histories.values() if item["is_active"]]
    role_counter = Counter(item["belong_role"] for item in memory_histories.values())
    return {
        "user_id": user_id,
        "add_count": len(add_events),
        "update_count": len(update_events),
        "memory_id_count": len(memory_histories),
        "active_count": len(snapshot_ids),
        "inactive_count": max(len(memory_histories) - len(snapshot_ids), 0),
        "user_memory_count": role_counter.get("user", 0),
        "assistant_memory_count": role_counter.get("assistant", 0),
        "latest_updated_at": max((item["last_updated_at"] for item in active_histories if item["last_updated_at"]), default=""),
    }


def _build_batch_summary(update_events: list[MemoryEvent]) -> list[dict[str, Any]]:
    counters: dict[int, dict[str, Any]] = {}
    for event in update_events:
        if event.batch_index is None:
            continue
        entry = counters.setdefault(
            event.batch_index,
            {"batch_index": event.batch_index, "row_count": 0, "memory_id_count": set(), "max_version": 0},
        )
        entry["row_count"] += 1
        entry["memory_id_count"].add(event.memory_id)
        entry["max_version"] = max(entry["max_version"], event.version or 0)
    results = []
    for batch_index in sorted(counters):
        item = counters[batch_index]
        results.append(
            {
                "batch_index": batch_index,
                "row_count": item["row_count"],
                "memory_id_count": len(item["memory_id_count"]),
                "max_version": item["max_version"],
            }
        )
    return results


def _build_archive_summary(users: dict[str, Any]) -> dict[str, Any]:
    return {
        "user_count": len(users),
        "add_count": sum(user["summary"]["add_count"] for user in users.values()),
        "update_count": sum(user["summary"]["update_count"] for user in users.values()),
        "memory_id_count": sum(user["summary"]["memory_id_count"] for user in users.values()),
        "active_count": sum(user["summary"]["active_count"] for user in users.values()),
    }


def _build_user_table(users: dict[str, Any]) -> list[dict[str, Any]]:
    rows = []
    for user_id, payload in sorted(users.items()):
        summary = payload["summary"]
        rows.append(
            {
                "user_id": user_id,
                "memory_count": summary["memory_id_count"],
                "active_count": summary["active_count"],
                "update_count": summary["update_count"],
                "user_memory_count": summary["user_memory_count"],
                "assistant_memory_count": summary["assistant_memory_count"],
                "latest_updated_at": summary["latest_updated_at"],
            }
        )
    return rows


def _build_merged_memory_sections(memory_rows: list[dict[str, Any]]) -> dict[str, str]:
    grouped: dict[str, list[str]] = {"user": [], "assistant": [], "unknown": []}
    for row in memory_rows:
        role = str(row["role"])
        grouped.setdefault(role, [])
        grouped[role].append(f"- [{row['memory_id']}] {row['latest_text']}")
    return {role: "\n".join(items).strip() for role, items in grouped.items()}


def _build_user_update_rows(
    memory_histories: dict[str, dict[str, Any]],
    *,
    visible_memory_ids: set[str] | None = None,
) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for memory_id, history in memory_histories.items():
        if visible_memory_ids is not None and memory_id not in visible_memory_ids:
            continue
        previous_text = history["initial_text"]
        for event in history["update_events"]:
            rows.append(
                {
                    "memory_id": memory_id,
                    "active": history["is_active"],
                    "role": event.belong_role,
                    "batch_index": event.batch_index or 0,
                    "version": event.version or 0,
                    "updated_at": event.updated_at,
                    "message_count": len(event.metadata.get("message_ids", [])),
                    "before_text": previous_text,
                    "after_text": event.memory_text,
                    "diff_text": _build_diff(previous_text, event.memory_text),
                    "metadata": event.metadata,
                    "raw": event.raw,
                }
            )
            previous_text = event.memory_text
    return sorted(rows, key=lambda item: (item["batch_index"], item["version"], item["updated_at"], item["memory_id"]))


def _build_batch_update_groups(update_rows: list[dict[str, Any]]) -> dict[int, list[dict[str, Any]]]:
    grouped: dict[int, list[dict[str, Any]]] = defaultdict(list)
    for row in update_rows:
        grouped[int(row["batch_index"])].append(row)
    for batch_index, rows in grouped.items():
        grouped[batch_index] = sorted(rows, key=lambda item: (item["memory_id"], item["version"], item["updated_at"]))
    return dict(sorted(grouped.items()))


def _build_diff(before_text: str, after_text: str) -> str:
    before_lines = before_text.splitlines() or [before_text]
    after_lines = after_text.splitlines() or [after_text]
    return "\n".join(
        difflib.unified_diff(
            before_lines,
            after_lines,
            fromfile="before",
            tofile="after",
            lineterm="",
        )
    ).strip()


def main() -> None:
    st.set_page_config(page_title="Mem0 Export Viewer", layout="wide")
    st.title("Mem0 Export Viewer")
    st.caption("查看压缩包里的 ADD / UPDATE / 当前快照，并按 user_id 和 memory_id 下钻记忆演化。")

    if st.sidebar.button("刷新缓存"):
        st.cache_data.clear()

    archive_path = Path(st.sidebar.text_input("压缩包路径", value=DEFAULT_ARCHIVE_PATH.as_posix()).strip())
    if not archive_path.exists():
        st.error(f"文件不存在: {archive_path}")
        return

    archive_payload = cached_load_archive(archive_path.as_posix(), build_file_snapshot(archive_path))
    users = archive_payload["users"]
    if not users:
        st.warning("压缩包里没有可展示的用户数据。")
        return

    archive_summary = archive_payload["archive_summary"]
    st.subheader("全局概览")
    metric_cols = st.columns(5)
    metric_cols[0].metric("用户数", archive_summary["user_count"])
    metric_cols[1].metric("ADD 记录", archive_summary["add_count"])
    metric_cols[2].metric("UPDATE 记录", archive_summary["update_count"])
    metric_cols[3].metric("唯一 memory_id", archive_summary["memory_id_count"])
    metric_cols[4].metric("当前快照 memory", archive_summary["active_count"])

    st.subheader("用户摘要")
    user_table = _build_user_table(users)
    st.dataframe(user_table, use_container_width=True, hide_index=True)

    with st.expander("导出说明", expanded=False):
        st.code(archive_payload["readme_text"] or "未找到 readme。", language="markdown")

    user_ids = sorted(users)
    selected_user_id = st.sidebar.selectbox("user_id", options=user_ids, index=0)
    selected_user = users[selected_user_id]
    summary = selected_user["summary"]

    st.subheader(f"用户概览: {selected_user_id}")
    metric_cols = st.columns(6)
    metric_cols[0].metric("ADD 数", summary["add_count"])
    metric_cols[1].metric("UPDATE 数", summary["update_count"])
    metric_cols[2].metric("唯一 memory_id", summary["memory_id_count"])
    metric_cols[3].metric("当前快照数", summary["active_count"])
    metric_cols[4].metric("用户侧记忆", summary["user_memory_count"])
    metric_cols[5].metric("顾问侧记忆", summary["assistant_memory_count"])
    if summary["latest_updated_at"]:
        st.caption(f"最近更新时间: {summary['latest_updated_at']}")

    with st.expander("原始文件路径", expanded=False):
        st.json(
            {
                "add_file": selected_user["add_file"],
                "update_files": selected_user["update_files"],
                "snapshot_file": selected_user["snapshot_file"],
            },
            expanded=False,
        )

    memory_histories = selected_user["memory_histories"]
    active_only = st.sidebar.checkbox("只看当前快照中的记忆", value=True)
    role_filter = st.sidebar.multiselect("角色", options=["user", "assistant", "unknown"], default=["user", "assistant", "unknown"])
    search_query = st.sidebar.text_input("记忆内容筛选", value="").strip().lower()

    memory_rows = []
    for history in memory_histories.values():
        if active_only and not history["is_active"]:
            continue
        if role_filter and history["belong_role"] not in set(role_filter):
            continue
        latest_text = str(history["latest_text"]).strip()
        initial_text = str(history["initial_text"]).strip()
        if search_query and search_query not in latest_text.lower() and search_query not in initial_text.lower():
            continue
        memory_rows.append(
            {
                "memory_id": history["memory_id"],
                "active": history["is_active"],
                "role": history["belong_role"],
                "updates": history["update_count"],
                "message_count": history["message_count"],
                "last_updated_at": history["last_updated_at"],
                "latest_text": latest_text,
                "initial_text": initial_text,
            }
        )

    st.subheader("当前记忆快照 / 记忆列表")
    if not memory_rows:
        st.info("当前筛选条件下没有记忆。")
        return

    merged_sections = _build_merged_memory_sections(memory_rows)
    merged_cols = st.columns(2)
    with merged_cols[0]:
        st.markdown("**用户侧记忆合并视图**")
        if merged_sections["user"]:
            st.code(merged_sections["user"], language="text")
        else:
            st.info("当前筛选下没有用户侧记忆。")
    with merged_cols[1]:
        st.markdown("**顾问侧记忆合并视图**")
        if merged_sections["assistant"]:
            st.code(merged_sections["assistant"], language="text")
        else:
            st.info("当前筛选下没有顾问侧记忆。")

    with st.expander("展开逐条 memory 列表", expanded=False):
        st.dataframe(memory_rows, use_container_width=True, hide_index=True)

    visible_memory_ids = {row["memory_id"] for row in memory_rows}
    update_rows = _build_user_update_rows(memory_histories, visible_memory_ids=visible_memory_ids)
    st.subheader("Update 批次视图")
    if update_rows:
        batch_groups = _build_batch_update_groups(update_rows)
        st.dataframe(selected_user["batch_summary"], use_container_width=True, hide_index=True)
        selected_batch = st.selectbox(
            "选择 batch",
            options=list(batch_groups),
            index=max(len(batch_groups) - 1, 0),
        )
        batch_rows = batch_groups[int(selected_batch)]
        st.caption(f"当前 batch={selected_batch}，共 {len(batch_rows)} 条 update，涉及 {len({row['memory_id'] for row in batch_rows})} 个 memory_id。")

        batch_memory_summary: list[dict[str, Any]] = []
        memory_to_rows: dict[str, list[dict[str, Any]]] = defaultdict(list)
        for row in batch_rows:
            memory_to_rows[row["memory_id"]].append(row)
        for memory_id, rows in sorted(memory_to_rows.items()):
            versions = [row["version"] for row in rows]
            batch_memory_summary.append(
                {
                    "memory_id": memory_id,
                    "role": rows[-1]["role"],
                    "active": rows[-1]["active"],
                    "update_count_in_batch": len(rows),
                    "versions": versions,
                    "latest_text": rows[-1]["after_text"],
                }
            )
        st.dataframe(batch_memory_summary, use_container_width=True, hide_index=True)

        selected_batch_memory_id = st.selectbox(
            "选择 batch 内 memory_id",
            options=[row["memory_id"] for row in batch_memory_summary],
            index=0,
        )
        selected_batch_rows = memory_to_rows[selected_batch_memory_id]
        st.markdown(f"**Batch {selected_batch} 内的更新链: {selected_batch_memory_id}**")
        for index, row in enumerate(selected_batch_rows, start=1):
            with st.expander(f"{index}. v{row['version']} | {row['updated_at']}", expanded=index == len(selected_batch_rows)):
                meta_cols = st.columns(4)
                meta_cols[0].metric("batch", row["batch_index"])
                meta_cols[1].metric("version", row["version"])
                meta_cols[2].metric("角色", row["role"])
                meta_cols[3].metric("message_ids", row["message_count"])
                diff_cols = st.columns(2)
                with diff_cols[0]:
                    st.markdown("**更新前**")
                    st.code(row["before_text"], language="text")
                with diff_cols[1]:
                    st.markdown("**更新后**")
                    st.code(row["after_text"], language="text")
                if row["diff_text"]:
                    st.code(row["diff_text"], language="diff")
                with st.expander("update metadata", expanded=False):
                    st.json(row["metadata"], expanded=False)
                with st.expander("update raw row", expanded=False):
                    st.json(row["raw"], expanded=False)

        with st.expander("展开全量 update 事件表", expanded=False):
            st.dataframe(
                [
                    {
                        "memory_id": row["memory_id"],
                        "active": row["active"],
                        "role": row["role"],
                        "batch": row["batch_index"],
                        "version": row["version"],
                        "updated_at": row["updated_at"],
                        "message_count": row["message_count"],
                        "after_text": row["after_text"],
                    }
                    for row in update_rows
                ],
                use_container_width=True,
                hide_index=True,
            )
    else:
        st.info("当前筛选下没有 update 事件。")

    selected_memory_id = st.selectbox("memory_id", options=[row["memory_id"] for row in memory_rows], index=0)
    selected_history = memory_histories[selected_memory_id]
    timeline = selected_history["timeline"]

    st.subheader(f"记忆演化: {selected_memory_id}")
    header_cols = st.columns(4)
    header_cols[0].metric("当前状态", "active" if selected_history["is_active"] else "inactive")
    header_cols[1].metric("更新次数", selected_history["update_count"])
    header_cols[2].metric("角色", selected_history["belong_role"])
    header_cols[3].metric("关联消息数", selected_history["message_count"])

    st.markdown("**初始内容**")
    st.code(selected_history["initial_text"], language="text")
    st.markdown("**当前内容**")
    st.code(selected_history["latest_text"], language="text")

    st.markdown("**时间线**")
    previous_text = ""
    for index, event in enumerate(timeline):
        version_label = "ADD" if event.event_type == "add" else f"UPDATE v{event.version}"
        suffix = f" | batch={event.batch_index}" if event.batch_index is not None else ""
        with st.expander(f"{index + 1}. {version_label}{suffix} | {event.updated_at or event.created_at}", expanded=index == 0):
            meta_cols = st.columns(4)
            meta_cols[0].metric("event", event.event_type.upper())
            meta_cols[1].metric("version", event.version if event.version is not None else 0)
            meta_cols[2].metric("role", event.belong_role)
            meta_cols[3].metric("message_ids", len(event.metadata.get("message_ids", [])))
            st.code(event.memory_text, language="text")
            if previous_text:
                diff_text = _build_diff(previous_text, event.memory_text)
                if diff_text:
                    st.code(diff_text, language="diff")
            with st.expander("metadata", expanded=False):
                st.json(event.metadata, expanded=False)
            with st.expander("raw row", expanded=False):
                st.json(event.raw, expanded=False)
        previous_text = event.memory_text

    with st.expander("当前用户所有快照 memory_id", expanded=False):
        st.json(selected_user["snapshot_ids"], expanded=False)


if __name__ == "__main__":
    main()
