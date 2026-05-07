from __future__ import annotations

import json
from pathlib import Path

from src.framework_adapters.base import BaseWriteAdapter
from src.runners.write_runner import list_experiment_units, run_write_matrix


class FakeAdapter(BaseWriteAdapter):
    def __init__(self, framework: str, model_name: str, ingest_mode: str) -> None:
        super().__init__(framework=framework, model_name=model_name, ingest_mode=ingest_mode)
        self._written = []

    def write_conversation(self, conversation):  # type: ignore[override]
        self._written.append(conversation["conversation_id"])
        return {"conversation_id": conversation["conversation_id"], "error_count": 0}

    def export_raw_storage(self, output_dir: Path):  # type: ignore[override]
        path = output_dir / f"{self.experiment_unit}.raw.json"
        path.write_text("[]", encoding="utf-8")
        return path

    def check_ready(self) -> None:
        return None

    def retrieve(self, write_result, query: dict[str, str]) -> dict:
        return {"results": []}


def test_list_experiment_units_returns_eight_units() -> None:
    units = list_experiment_units(["gpt-4o-mini", "gpt-5-mini"])

    assert len(units) == 12
    assert "mem0__gpt-4o-mini__user_only" in units
    assert "evermemos__gpt-5-mini__pair_slice" in units


def test_run_write_matrix_exports_one_write_run_per_experiment_unit(tmp_path) -> None:
    dataset_manifest = {"source_file": "sample.jsonl"}
    conversation_splits = {
        "conversations": [
            {"conversation_id": "conv-1", "train_turns": [{"role": "user", "content": "hello"}]},
            {"conversation_id": "conv-2", "train_turns": [{"role": "user", "content": "world"}]},
        ]
    }
    adapters = [
        FakeAdapter("mem0", "gpt-4o-mini", "user_only"),
        FakeAdapter("evermemos", "gpt-4o-mini", "user_only"),
    ]

    result = run_write_matrix(
        dataset_manifest=dataset_manifest,
        conversation_splits=conversation_splits,
        output_dir=tmp_path,
        adapters=adapters,
        dataset_manifest_path=tmp_path / "dataset_manifest.json",
    )

    assert len(result["write_runs"]) == 2
    payload = json.loads((tmp_path / "write_runs" / "mem0__gpt-4o-mini__user_only.json").read_text(encoding="utf-8"))
    assert payload["conversation_count"] == 2
