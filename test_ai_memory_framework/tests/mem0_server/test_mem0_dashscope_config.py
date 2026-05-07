from __future__ import annotations

import importlib


def test_mem0_server_default_config_uses_dashscope_embedder(monkeypatch) -> None:
    monkeypatch.setenv("DASHSCOPE_API_KEY", "dash-key")
    monkeypatch.setenv(
        "DASHSCOPE_EMBEDDING_BASE_URL",
        "https://dashscope.aliyuncs.com/api/v1/services/embeddings/text-embedding/text-embedding",
    )
    monkeypatch.setenv("EMBEDDING_MODEL", "text-embedding-v4")

    import mem0_server.main as server_main

    server_main = importlib.reload(server_main)

    assert server_main.DEFAULT_CONFIG["embedder"]["provider"] == "dashscope"
    assert server_main.DEFAULT_CONFIG["embedder"]["config"]["api_key"] == "dash-key"
    assert server_main.DEFAULT_CONFIG["embedder"]["config"]["model"] == "text-embedding-v4"
    assert server_main.DEFAULT_CONFIG["vector_store"]["config"]["embedding_model_dims"] == 1024
    assert "graph_store" not in server_main.DEFAULT_CONFIG
