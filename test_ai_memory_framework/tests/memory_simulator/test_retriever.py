from __future__ import annotations

from src.memory_simulator.retriever import retrieve_top_memories


def test_retrieve_top_memories_returns_top_k_by_cosine_similarity() -> None:
    memories = [
        {"id": "m1", "text": "alpha", "embedding": [1.0, 0.0]},
        {"id": "m2", "text": "beta", "embedding": [0.0, 1.0]},
        {"id": "m3", "text": "gamma", "embedding": [0.8, 0.2]},
    ]

    results = retrieve_top_memories(query_embedding=[1.0, 0.0], memories=memories, top_k=2)

    assert [item["id"] for item in results] == ["m1", "m3"]
    assert results[0]["score"] >= results[1]["score"]
