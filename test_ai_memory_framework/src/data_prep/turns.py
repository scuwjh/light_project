from __future__ import annotations

from typing import Any


def merge_consecutive_messages(messages: list[dict[str, Any]]) -> list[dict[str, Any]]:
    merged: list[dict[str, Any]] = []
    for message in messages:
        if not merged or merged[-1]["role"] != message["role"]:
            merged.append(dict(message))
            continue
        merged[-1]["content"] = f'{merged[-1]["content"]}\n\n{message["content"]}'.strip()
        merged[-1]["end_idx"] = message["idx"]
        merged[-1]["end_ts_ms"] = message.get("ts_ms")
        merged[-1]["is_del"] = bool(merged[-1].get("is_del", False) or message.get("is_del", False))
        merged[-1]["is_fold"] = bool(merged[-1].get("is_fold", False) or message.get("is_fold", False))
        merged[-1]["is_easy"] = bool(merged[-1].get("is_easy", False) and message.get("is_easy", False))
    for item in merged:
        item.setdefault("end_idx", item["idx"])
        item.setdefault("end_ts_ms", item.get("ts_ms"))
        item.setdefault("is_del", False)
        item.setdefault("is_fold", False)
        item.setdefault("is_easy", False)
    return merged
