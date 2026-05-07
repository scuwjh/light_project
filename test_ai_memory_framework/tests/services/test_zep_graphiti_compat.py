from __future__ import annotations

import importlib.util
from pathlib import Path
from types import SimpleNamespace


def load_module(path: Path, module_name: str):
    spec = importlib.util.spec_from_file_location(module_name, path)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class FakeConfig:
    def __init__(self) -> None:
        self.base_url = None
        self.api_key = None
        self.embedding_model = "text-embedding-3-small"


class FakeLLMConfig:
    def __init__(self) -> None:
        self.base_url = None
        self.api_key = None


class FakeClient:
    def __init__(self) -> None:
        self.llm_client = SimpleNamespace(config=FakeLLMConfig(), model="gpt-4o", client="old-llm-client")
        self.embedder = SimpleNamespace(config=FakeConfig(), client="old-embed-client")


def test_apply_settings_to_graphiti_overrides_llm_and_embedding_clients() -> None:
    module = load_module(Path("run/zep_graphiti_compat/zep_graphiti.py"), "zep_graphiti_compat_test")
    client = FakeClient()
    settings = SimpleNamespace(
        openai_base_url="http://llm-gateway.local/v1",
        openai_api_key="llm-key",
        model_name="gpt-4o-mini",
        embedding_base_url="https://api.siliconflow.cn/v1",
        embedding_api_key="embedding-key",
        embedding_model_name="Qwen/Qwen3-Embedding-8B",
    )

    module.apply_settings_to_graphiti(client, settings)

    assert client.llm_client.config.base_url == "http://llm-gateway.local/v1"
    assert client.llm_client.config.api_key == "llm-key"
    assert client.llm_client.model == "gpt-4o-mini"
    assert client.embedder.config.base_url == "https://api.siliconflow.cn/v1"
    assert client.embedder.config.api_key == "embedding-key"
    assert client.embedder.config.embedding_model == "Qwen/Qwen3-Embedding-8B"


def test_apply_settings_to_graphiti_falls_back_to_llm_credentials_for_embeddings() -> None:
    module = load_module(Path("run/zep_graphiti_compat/zep_graphiti.py"), "zep_graphiti_compat_test_fallback")
    client = FakeClient()
    settings = SimpleNamespace(
        openai_base_url="http://llm-gateway.local/v1",
        openai_api_key="llm-key",
        model_name="gpt-4o-mini",
        embedding_base_url=None,
        embedding_api_key=None,
        embedding_model_name=None,
    )

    module.apply_settings_to_graphiti(client, settings)

    assert client.embedder.config.base_url == "http://llm-gateway.local/v1"
    assert client.embedder.config.api_key == "llm-key"
    assert client.embedder.config.embedding_model == "text-embedding-3-small"


def test_apply_settings_to_graphiti_rebuilds_openai_clients(monkeypatch) -> None:
    module = load_module(Path("run/zep_graphiti_compat/zep_graphiti.py"), "zep_graphiti_compat_test_rebuild")
    created: list[tuple[str | None, str | None]] = []

    class FakeAsyncOpenAI:
        def __init__(self, api_key=None, base_url=None) -> None:  # noqa: ANN001
            created.append((api_key, base_url))
            self.api_key = api_key
            self.base_url = base_url

    monkeypatch.setattr(module, "AsyncOpenAI", FakeAsyncOpenAI)
    client = FakeClient()
    settings = SimpleNamespace(
        openai_base_url="http://llm-gateway.local/v1",
        openai_api_key="llm-key",
        model_name="gpt-4o-mini",
        embedding_base_url="https://api.siliconflow.cn/v1",
        embedding_api_key="embedding-key",
        embedding_model_name="Qwen/Qwen3-Embedding-8B",
    )

    module.apply_settings_to_graphiti(client, settings)

    assert created == [
        ("llm-key", "http://llm-gateway.local/v1"),
        ("embedding-key", "https://api.siliconflow.cn/v1"),
    ]
    assert client.llm_client.client.base_url == "http://llm-gateway.local/v1"
    assert client.embedder.client.base_url == "https://api.siliconflow.cn/v1"
