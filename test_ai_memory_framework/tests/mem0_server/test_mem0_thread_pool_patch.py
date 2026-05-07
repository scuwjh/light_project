from __future__ import annotations

import concurrent.futures
import importlib


class FakeExecutor:
    instances: list["FakeExecutor"] = []

    def __init__(self, max_workers=None):  # noqa: ANN001
        self.max_workers = max_workers
        self.shutdown_called = False
        FakeExecutor.instances.append(self)

    def submit(self, fn, *args, **kwargs):  # noqa: ANN001
        future: concurrent.futures.Future = concurrent.futures.Future()
        try:
            future.set_result(fn(*args, **kwargs))
        except Exception as exc:  # noqa: BLE001
            future.set_exception(exc)
        return future

    def shutdown(self, wait=True):  # noqa: ANN001
        self.shutdown_called = True


class DummyEmbedder:
    def embed(self, *_args, **_kwargs):
        return [0.1]


class DummyVectorStore:
    def __init__(self) -> None:
        self.client = None
        self.connection_pool = DummyConnectionPool()

    def list(self, *_args, **_kwargs):
        return []

    def search(self, *_args, **_kwargs):
        return []

    def get(self, *_args, **_kwargs):
        return None

    def update(self, *_args, **_kwargs) -> None:
        return None

    def delete(self, *_args, **_kwargs) -> None:
        return None

    def delete_col(self) -> None:
        return None


class DummyConnectionPool:
    def __init__(self) -> None:
        self.close_called = False

    def close(self) -> None:
        self.close_called = True


class DummyGraphStore:
    def add(self, *_args, **_kwargs):
        return []

    def get_all(self, *_args, **_kwargs):
        return []

    def search(self, *_args, **_kwargs):
        return []


class DummySQLiteManager:
    def __init__(self, *_args, **_kwargs) -> None:
        self.connection = None

    def add_history(self, *_args, **_kwargs) -> None:
        return None


def test_memory_reuses_single_executor_across_operations(monkeypatch) -> None:
    mem0_main = importlib.import_module("mem0.memory.main")
    config_module = importlib.import_module("mem0.configs.base")

    FakeExecutor.instances.clear()

    monkeypatch.setattr(mem0_main.concurrent.futures, "ThreadPoolExecutor", FakeExecutor)
    monkeypatch.setattr(mem0_main.EmbedderFactory, "create", lambda *_args, **_kwargs: DummyEmbedder())
    monkeypatch.setattr(mem0_main.VectorStoreFactory, "create", lambda *_args, **_kwargs: DummyVectorStore())
    monkeypatch.setattr(mem0_main.LlmFactory, "create", lambda *_args, **_kwargs: object())
    monkeypatch.setattr(mem0_main.GraphStoreFactory, "create", lambda *_args, **_kwargs: DummyGraphStore())
    monkeypatch.setattr(mem0_main, "SQLiteManager", DummySQLiteManager)
    monkeypatch.setattr(mem0_main, "capture_event", lambda *_args, **_kwargs: None)
    monkeypatch.setattr(mem0_main, "parse_vision_messages", lambda messages, *_args, **_kwargs: messages)

    config = config_module.MemoryConfig(thread_pool_workers=3)
    memory = mem0_main.Memory(config)
    memory.enable_graph = False
    memory.graph = None
    memory._add_to_vector_store = lambda *_args, **_kwargs: []  # type: ignore[attr-defined]
    memory._add_to_graph = lambda *_args, **_kwargs: []  # type: ignore[attr-defined]
    memory._get_all_from_vector_store = lambda *_args, **_kwargs: []  # type: ignore[attr-defined]
    memory._search_vector_store = lambda *_args, **_kwargs: []  # type: ignore[attr-defined]

    memory.add([{"role": "user", "content": "hello"}], user_id="user-1", infer=False)
    memory.get_all(user_id="user-1")
    memory.search("hello", user_id="user-1")

    assert len(FakeExecutor.instances) == 1
    assert memory.executor is FakeExecutor.instances[0]
    assert FakeExecutor.instances[0].max_workers == 3

    with memory as same_memory:
        assert same_memory is memory

    memory.close()
    assert FakeExecutor.instances[0].shutdown_called is True
    assert memory.vector_store.connection_pool.close_called is True
    assert memory._telemetry_vector_store.connection_pool.close_called is True


def test_set_config_closes_previous_memory_instance(monkeypatch) -> None:
    server_main = importlib.import_module("mem0_server.main")

    class OldMemory:
        def __init__(self) -> None:
            self.close_called = False

        def close(self) -> None:
            self.close_called = True

    old_memory = OldMemory()
    new_memory = object()

    class FakeMemory:
        @staticmethod
        def from_config(_config):  # noqa: ANN001
            return new_memory

    monkeypatch.setattr(server_main, "Memory", FakeMemory)
    monkeypatch.setattr(server_main, "MEMORY_INSTANCE", old_memory)

    result = server_main.set_config({"version": "v1.1"})

    assert result["message"] == "Configuration set successfully"
    assert old_memory.close_called is True
    assert server_main.MEMORY_INSTANCE is new_memory


def test_get_memory_instance_rebuilds_when_executor_was_shutdown(monkeypatch) -> None:
    server_main = importlib.import_module("mem0_server.main")

    class ClosedExecutor:
        _shutdown = True

    class OldMemory:
        def __init__(self) -> None:
            self.executor = ClosedExecutor()
            self.close_called = False

        def close(self) -> None:
            self.close_called = True

    old_memory = OldMemory()
    new_memory = object()

    class FakeMemory:
        @staticmethod
        def from_config(_config):  # noqa: ANN001
            return new_memory

    monkeypatch.setattr(server_main, "Memory", FakeMemory)
    monkeypatch.setattr(server_main, "MEMORY_INSTANCE", old_memory)

    result = server_main.get_memory_instance()

    assert result is new_memory
    assert old_memory.close_called is True
    assert server_main.MEMORY_INSTANCE is new_memory
