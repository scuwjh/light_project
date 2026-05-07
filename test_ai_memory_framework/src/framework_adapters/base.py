from __future__ import annotations

from abc import ABC, abstractmethod
from pathlib import Path
from typing import Any

from src.experiment_protocol.ids import build_experiment_unit


class BaseBenchmarkAdapter(ABC):
    def __init__(self, framework: str, model_name: str, ingest_mode: str) -> None:
        self.framework = framework
        self.model_name = model_name
        self.ingest_mode = ingest_mode

    @property
    def experiment_unit(self) -> str:
        return build_experiment_unit(self.framework, self.model_name, self.ingest_mode)

    @abstractmethod
    def check_ready(self) -> None:
        raise NotImplementedError

    def prepare_write(self) -> None:
        return None

    @abstractmethod
    def write_conversation(self, conversation: dict[str, Any]) -> dict[str, Any]:
        raise NotImplementedError

    @abstractmethod
    def retrieve(self, runtime_record: dict[str, Any], request_payload: dict[str, Any]) -> dict[str, Any]:
        raise NotImplementedError

    @abstractmethod
    def export_raw_storage(self, runtime_records: list[dict[str, Any]], output_dir: Path) -> Path:
        raise NotImplementedError


BaseWriteAdapter = BaseBenchmarkAdapter
