from __future__ import annotations

import json

from memos_compat import sanitize_neo4j_metadata


def test_sanitize_neo4j_metadata_serializes_nested_values() -> None:
    metadata = {
        "user_id": "user-1",
        "history": [{"version": 1, "memory": "before"}],
        "sources": ['{"type":"chat","content":"hello"}'],
        "info_payload": {},
        "tags": ["alpha", "beta"],
    }

    sanitized = sanitize_neo4j_metadata(metadata)

    assert sanitized["user_id"] == "user-1"
    assert sanitized["tags"] == ["alpha", "beta"]
    assert sanitized["sources"] == ['{"type":"chat","content":"hello"}']
    assert sanitized["info_payload"] == "{}"
    assert json.loads(sanitized["history"]) == [{"version": 1, "memory": "before"}]
