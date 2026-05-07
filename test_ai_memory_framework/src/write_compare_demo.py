from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any


@dataclass(frozen=True)
class RunFileSummary:
    file_key: str
    file_name: str
    path: Path
    framework: str
    model_name: str
    ingest_mode: str
    run_label: str
    run_prefix: str
    conversation_count: int


@dataclass(frozen=True)
class MemoryItem:
    title: str
    content: str
    previous_content: str | None
    kind: str
    raw: dict[str, Any]


@dataclass(frozen=True)
class EventView:
    event_index: int
    label: str
    status: str
    start_turn_index: int | None
    end_turn_index: int | None
    messages: list[dict[str, Any]]
    memory_items: list[MemoryItem]
    raw_event: dict[str, Any]


@dataclass(frozen=True)
class ConversationRunView:
    file_key: str
    file_name: str
    path: Path
    framework: str
    model_name: str
    ingest_mode: str
    run_label: str
    run_prefix: str
    conversation_id: str
    record: dict[str, Any]
    train_turns: list[dict[str, Any]]
    events: list[EventView]
    snapshot_items: list[MemoryItem]


@dataclass(frozen=True)
class BucketFileView:
    file_key: str
    file_name: str
    framework: str
    model_name: str
    ingest_mode: str
    run_label: str
    event_count: int
    events: list[EventView]
    memory_items: list[MemoryItem]
    snapshot_items: list[MemoryItem]


@dataclass(frozen=True)
class ComparisonBucket:
    bucket_index: int
    label: str
    start_turn_index: int
    end_turn_index: int
    context_turns: list[dict[str, Any]]
    anchor_file_key: str
    anchor_event_indices: list[int]
    per_file: dict[str, BucketFileView]


def discover_write_run_files(write_runs_dir: Path) -> list[RunFileSummary]:
    results: list[RunFileSummary] = []
    for path in sorted(write_runs_dir.glob("*.json")):
        payload = json.loads(path.read_text(encoding="utf-8"))
        results.append(
            RunFileSummary(
                file_key=path.as_posix(),
                file_name=path.name,
                path=path,
                framework=str(payload.get("framework", "")),
                model_name=str(payload.get("model_name", "")),
                ingest_mode=str(payload.get("ingest_mode", "")),
                run_label=str(payload.get("run_label", "")),
                run_prefix=str(payload.get("run_prefix", "")),
                conversation_count=len(payload.get("conversation_results", [])),
            )
        )
    return results


def load_prepared_cases(prepared_file: Path) -> dict[str, dict[str, Any]]:
    payload = json.loads(prepared_file.read_text(encoding="utf-8"))
    return {case["conversation_id"]: case for case in payload.get("cases", []) if case.get("conversation_id")}


def load_run_payload(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def build_conversation_run_view(
    *,
    source_path: Path,
    run_payload: dict[str, Any],
    case: dict[str, Any],
) -> ConversationRunView:
    framework = str(run_payload.get("framework", ""))
    conversation_id = str(case.get("conversation_id", ""))
    record = _find_conversation_record(run_payload, conversation_id)
    train_turns = list(case.get("train_turns", []))
    raw_events = list(record.get("write_events", []))
    events = _build_event_views(framework=framework, raw_events=raw_events, train_turns=train_turns)
    snapshot_items = _extract_snapshot_items(framework, record.get("stored_memory_snapshot"))
    return ConversationRunView(
        file_key=source_path.as_posix(),
        file_name=source_path.name,
        path=source_path,
        framework=framework,
        model_name=str(run_payload.get("model_name", "")),
        ingest_mode=str(run_payload.get("ingest_mode", "")),
        run_label=str(run_payload.get("run_label", "")),
        run_prefix=str(run_payload.get("run_prefix", "")),
        conversation_id=conversation_id,
        record=record,
        train_turns=train_turns,
        events=events,
        snapshot_items=snapshot_items,
    )


def build_comparison_buckets(
    *,
    run_views: list[ConversationRunView],
    anchor_file_key: str,
    group_size: int,
) -> list[ComparisonBucket]:
    if group_size < 1:
        raise ValueError("group_size must be >= 1")
    view_by_key = {view.file_key: view for view in run_views}
    anchor_view = view_by_key[anchor_file_key]
    anchor_events = [event for event in anchor_view.events if event.start_turn_index is not None and event.end_turn_index is not None]
    buckets: list[ComparisonBucket] = []
    for bucket_index, start in enumerate(range(0, len(anchor_events), group_size), start=1):
        bucket_events = anchor_events[start : start + group_size]
        start_turn_index = min(event.start_turn_index for event in bucket_events if event.start_turn_index is not None)
        end_turn_index = max(event.end_turn_index for event in bucket_events if event.end_turn_index is not None)
        context_turns = anchor_view.train_turns[start_turn_index : end_turn_index + 1]
        per_file: dict[str, BucketFileView] = {}
        for view in run_views:
            overlap_events = [event for event in view.events if _event_overlaps(event, start_turn_index, end_turn_index)]
            per_file[view.file_key] = BucketFileView(
                file_key=view.file_key,
                file_name=view.file_name,
                framework=view.framework,
                model_name=view.model_name,
                ingest_mode=view.ingest_mode,
                run_label=view.run_label,
                event_count=len(overlap_events),
                events=overlap_events,
                memory_items=_dedupe_memory_items(_collect_event_memory_items(overlap_events)),
                snapshot_items=view.snapshot_items,
            )
        buckets.append(
            ComparisonBucket(
                bucket_index=bucket_index,
                label=f"Group {bucket_index}",
                start_turn_index=start_turn_index,
                end_turn_index=end_turn_index,
                context_turns=context_turns,
                anchor_file_key=anchor_file_key,
                anchor_event_indices=[event.event_index for event in bucket_events],
                per_file=per_file,
            )
        )
    return buckets


def _find_conversation_record(run_payload: dict[str, Any], conversation_id: str) -> dict[str, Any]:
    for record in run_payload.get("conversation_results", []):
        if record.get("conversation_id") == conversation_id:
            return record
    raise KeyError(f"conversation not found in run payload: {conversation_id}")


def _build_event_views(
    *,
    framework: str,
    raw_events: list[dict[str, Any]],
    train_turns: list[dict[str, Any]],
) -> list[EventView]:
    events: list[EventView] = []
    cursor = 0
    for index, raw_event in enumerate(raw_events, start=1):
        messages = _extract_event_messages(framework, raw_event)
        start_turn_index, end_turn_index, cursor = _locate_event_span(train_turns, messages, cursor)
        events.append(
            EventView(
                event_index=index,
                label=_event_label(framework, raw_event, index),
                status=str(raw_event.get("status") or raw_event.get("final_status") or "unknown"),
                start_turn_index=start_turn_index,
                end_turn_index=end_turn_index,
                messages=messages,
                memory_items=_extract_event_memory_items(framework, raw_event),
                raw_event=raw_event,
            )
        )
    return events


def _extract_event_messages(framework: str, raw_event: dict[str, Any]) -> list[dict[str, Any]]:
    if framework == "evermemos":
        role = str(raw_event.get("role", "")).strip()
        content = str(raw_event.get("content", "")).strip()
        if role or content:
            return [{"role": role, "content": content, "chat_time": raw_event.get("create_time")}]
        return []
    return [dict(item) for item in raw_event.get("messages", []) if isinstance(item, dict)]


def _locate_event_span(
    train_turns: list[dict[str, Any]],
    messages: list[dict[str, Any]],
    cursor: int,
) -> tuple[int | None, int | None, int]:
    if not messages:
        return None, None, cursor

    first_index: int | None = None
    last_index: int | None = None
    search_index = cursor
    for message in messages:
        matched_index = _find_next_turn_index(train_turns, message, search_index)
        if matched_index is None:
            break
        if first_index is None:
            first_index = matched_index
        last_index = matched_index
        search_index = matched_index + 1

    if first_index is None or last_index is None:
        return None, None, cursor
    return first_index, last_index, search_index


def _find_next_turn_index(
    train_turns: list[dict[str, Any]],
    message: dict[str, Any],
    start_index: int,
) -> int | None:
    expected_role = str(message.get("role", "")).strip().lower()
    expected_content = _normalize_text(message.get("content", ""))
    for index in range(start_index, len(train_turns)):
        turn = train_turns[index]
        if str(turn.get("role", "")).strip().lower() != expected_role:
            continue
        if _normalize_text(turn.get("content", "")) != expected_content:
            continue
        return index
    return None


def _extract_event_memory_items(framework: str, raw_event: dict[str, Any]) -> list[MemoryItem]:
    if framework == "mem0":
        return [
            MemoryItem(
                title=str(item.get("event", "memory")).strip() or "memory",
                content=str(item.get("memory", "")).strip(),
                previous_content=str(item.get("previous_memory", "")).strip() or None,
                kind="event_memory",
                raw=item,
            )
            for item in raw_event.get("response", {}).get("results", [])
            if str(item.get("memory", "")).strip()
        ]
    if framework == "memos":
        return [
            MemoryItem(
                title=str(item.get("memory_type", "memory")).strip() or "memory",
                content=str(item.get("memory", "")).strip(),
                previous_content=None,
                kind="event_memory",
                raw=item,
            )
            for item in raw_event.get("response", {}).get("data", [])
            if str(item.get("memory", "")).strip()
        ]
    return []


def _extract_snapshot_items(framework: str, snapshot: Any) -> list[MemoryItem]:
    if framework == "mem0":
        return [
            MemoryItem(
                title="memory",
                content=str(item.get("memory", "")).strip(),
                previous_content=None,
                kind="snapshot_memory",
                raw=item,
            )
            for item in snapshot or []
            if isinstance(item, dict) and str(item.get("memory", "")).strip()
        ]
    if framework == "evermemos":
        memories = []
        if isinstance(snapshot, dict):
            result = snapshot.get("result", {})
            if isinstance(result, dict):
                memories = result.get("memories", [])
        return [
            MemoryItem(
                title=str(item.get("title", "")).strip() or "memory",
                content=str(item.get("summary", "")).strip() or str(item.get("episode", "")).strip(),
                previous_content=None,
                kind=str(item.get("metadata", {}).get("memory_type", "snapshot_memory")),
                raw=item,
            )
            for item in memories
            if isinstance(item, dict)
        ]
    if framework == "memos":
        items: list[MemoryItem] = []
        for cube in snapshot or []:
            if not isinstance(cube, dict):
                continue
            for memory_group in cube.get("memories", []):
                if not isinstance(memory_group, dict):
                    continue
                for node in memory_group.get("nodes", []):
                    if not isinstance(node, dict):
                        continue
                    content = str(node.get("memory", "")).strip()
                    if content:
                        items.append(
                            MemoryItem(
                                title="LongTermMemory",
                                content=content,
                                previous_content=None,
                                kind="snapshot_memory",
                                raw=node,
                            )
                        )
        return items
    if framework == "memu":
        categories = snapshot.get("categories", []) if isinstance(snapshot, dict) else []
        return [
            MemoryItem(
                title=str(item.get("name", "")).strip() or "category",
                content=str(item.get("summary", "")).strip(),
                previous_content=None,
                kind="category_summary",
                raw=item,
            )
            for item in categories
            if isinstance(item, dict)
        ]
    return []


def _event_label(framework: str, raw_event: dict[str, Any], default_index: int) -> str:
    if framework == "mem0":
        return f"sequence={raw_event.get('sequence', default_index)}"
    if framework == "evermemos":
        return f"sequence={raw_event.get('sequence', default_index)}"
    if framework in {"memos", "memu"}:
        return f"batch={raw_event.get('batch_index', default_index)}"
    return f"event={default_index}"


def _event_overlaps(event: EventView, start_turn_index: int, end_turn_index: int) -> bool:
    if event.start_turn_index is None or event.end_turn_index is None:
        return False
    return event.start_turn_index <= end_turn_index and event.end_turn_index >= start_turn_index


def _collect_event_memory_items(events: list[EventView]) -> list[MemoryItem]:
    items: list[MemoryItem] = []
    for event in events:
        items.extend(event.memory_items)
    return items


def _dedupe_memory_items(items: list[MemoryItem]) -> list[MemoryItem]:
    deduped: list[MemoryItem] = []
    seen: set[tuple[str, str, str]] = set()
    for item in items:
        key = (item.title, item.content, item.kind)
        if key in seen:
            continue
        seen.add(key)
        deduped.append(item)
    return deduped


def _normalize_text(value: Any) -> str:
    return " ".join(str(value).split())
