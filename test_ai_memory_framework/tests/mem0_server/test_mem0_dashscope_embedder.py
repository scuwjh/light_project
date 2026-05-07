from __future__ import annotations

from mem0.configs.embeddings.base import BaseEmbedderConfig


class FakeResponse:
    def __init__(self, payload: dict, status_code: int = 200) -> None:
        self._payload = payload
        self.status_code = status_code

    def raise_for_status(self) -> None:
        if self.status_code >= 400:
            raise RuntimeError(f"http {self.status_code}")

    def json(self) -> dict:
        return self._payload


def test_dashscope_embedder_posts_dashscope_payload(monkeypatch) -> None:
    from mem0.embeddings.dashscope import DashScopeEmbedding

    recorded: dict = {}

    def fake_post(url, headers=None, json=None, timeout=None):  # noqa: ANN001,A002
        recorded["url"] = url
        recorded["headers"] = headers
        recorded["json"] = json
        recorded["timeout"] = timeout
        return FakeResponse({"output": {"embeddings": [{"embedding": [0.1, 0.2, 0.3]}]}})

    monkeypatch.setattr("requests.post", fake_post)

    embedder = DashScopeEmbedding(
        BaseEmbedderConfig(
            model="text-embedding-v4",
            api_key="dash-key",
            base_url="https://dashscope.aliyuncs.com/api/v1/services/embeddings/text-embedding/text-embedding",
        )
    )

    vector = embedder.embed("hello\nworld", "add")

    assert vector == [0.1, 0.2, 0.3]
    assert recorded["url"] == "https://dashscope.aliyuncs.com/api/v1/services/embeddings/text-embedding/text-embedding"
    assert recorded["headers"]["Authorization"] == "Bearer dash-key"
    assert recorded["json"]["model"] == "text-embedding-v4"
    assert recorded["json"]["input"]["texts"] == ["hello world"]
