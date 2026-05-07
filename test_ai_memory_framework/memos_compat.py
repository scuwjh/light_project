from __future__ import annotations

import json

from typing import Any


_PATCHED = False


def _is_neo4j_scalar(value: Any) -> bool:
    return value is None or isinstance(value, (str, int, float, bool))


def sanitize_neo4j_metadata(metadata: dict[str, Any]) -> dict[str, Any]:
    sanitized: dict[str, Any] = {}
    for key, value in metadata.items():
        if _is_neo4j_scalar(value):
            sanitized[key] = value
            continue
        if isinstance(value, list) and all(_is_neo4j_scalar(item) for item in value):
            sanitized[key] = value
            continue
        sanitized[key] = json.dumps(value, ensure_ascii=False, default=str)
    return sanitized


def patch_memos_neo4j_metadata() -> None:
    global _PATCHED
    if _PATCHED:
        return

    from memos.graph_dbs import neo4j as neo4j_module

    original_flatten = neo4j_module._flatten_info_fields

    def patched_flatten(metadata: dict[str, Any]) -> dict[str, Any]:
        flattened = original_flatten(metadata)
        return sanitize_neo4j_metadata(flattened)

    neo4j_module._flatten_info_fields = patched_flatten

    try:
        from memos.graph_dbs import neo4j_community as neo4j_community_module

        neo4j_community_module._flatten_info_fields = patched_flatten
    except Exception:
        pass

    _PATCHED = True
