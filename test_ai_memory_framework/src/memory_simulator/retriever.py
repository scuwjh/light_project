from __future__ import annotations

import math
from typing import Any


def cosine_similarity(left: list[float], right: list[float]) -> float:
    if not left or not right or len(left) != len(right):
        return 0.0
    numerator = sum(a * b for a, b in zip(left, right, strict=False))
    left_norm = math.sqrt(sum(a * a for a in left))
    right_norm = math.sqrt(sum(b * b for b in right))
    if left_norm == 0 or right_norm == 0:
        return 0.0
    return numerator / (left_norm * right_norm)


def retrieve_top_memories(
    *,
    query_embedding: list[float],
    memories: list[dict[str, Any]],
    top_k: int = 5,
) -> list[dict[str, Any]]:
    scored: list[dict[str, Any]] = []
    for memory in memories:
        embedding = [float(item) for item in memory.get("embedding", [])]
        score = cosine_similarity(query_embedding, embedding)
        enriched = dict(memory)
        enriched["score"] = round(score, 6)
        scored.append(enriched)
    scored.sort(key=lambda item: item["score"], reverse=True)
    return scored[: max(1, top_k)]

