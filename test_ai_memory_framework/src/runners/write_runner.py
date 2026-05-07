from __future__ import annotations
from pathlib import Path
from typing import Any

from src.data_prep.build_dataset import build_dataset_bundle
from src.experiment_protocol.ids import build_experiment_unit
from src.experiment_protocol.io import write_json
from src.experiment_protocol.models import WriteRunRecord
from src.framework_adapters.base import BaseWriteAdapter
from src.framework_adapters.evermemos_adapter import EverMemOSAdapter
from src.framework_adapters.mem0_adapter import Mem0Adapter


def list_experiment_units(model_names: list[str]) -> list[str]:
    return [
        build_experiment_unit(framework, model_name, ingest_mode)
        for framework in ("mem0", "evermemos")
        for model_name in model_names
        for ingest_mode in ("user_only", "pair_slice", "window_10")
    ]


def _collect_errors(conversation_results: list[dict[str, Any]]) -> list[dict[str, Any]]:
    errors: list[dict[str, Any]] = []
    for item in conversation_results:
        if item.get("error_count"):
            errors.append(
                {
                    "conversation_id": item.get("conversation_id"),
                    "row_index": item.get("row_index"),
                    "errors": item.get("errors", []),
                }
            )
        if item.get("post_error_count"):
            errors.append(
                {
                    "conversation_id": item.get("conversation_id"),
                    "row_index": item.get("row_index"),
                    "errors": item.get("post_errors", []),
                }
            )
    return errors


def run_write_matrix(
    dataset_manifest: dict[str, Any],
    conversation_splits: dict[str, Any],
    output_dir: Path,
    adapters: list[BaseWriteAdapter],
    dataset_manifest_path: Path,
) -> dict[str, Any]:
    write_runs_dir = output_dir / "write_runs"
    write_runs_dir.mkdir(parents=True, exist_ok=True)
    conversations = conversation_splits.get("conversations", [])
    write_runs: list[str] = []
    ever_runtime: dict[str, tuple[EverMemOSAdapter, Any]] = {}

    try:
        for adapter in adapters:
            if isinstance(adapter, EverMemOSAdapter) and adapter.model_name not in ever_runtime:
                process = adapter.start_if_needed(output_dir / f"evermemos_server_{adapter.model_name}.log")
                ever_runtime[adapter.model_name] = (adapter, process)

            conversation_results = [adapter.write_conversation(conversation) for conversation in conversations]
            raw_storage_path = adapter.export_raw_storage(output_dir)
            record = WriteRunRecord(
                experiment_unit=adapter.experiment_unit,
                framework=adapter.framework,
                model_name=adapter.model_name,
                ingest_mode=adapter.ingest_mode,
                dataset_manifest_path=str(dataset_manifest_path),
                conversation_count=len(conversations),
                raw_storage_path=str(raw_storage_path),
                conversation_results=conversation_results,
                errors=_collect_errors(conversation_results),
            )
            target = write_runs_dir / f"{adapter.experiment_unit}.json"
            write_json(target, record.model_dump(mode="json"))
            write_runs.append(str(target))
    finally:
        for controller, process in ever_runtime.values():
            controller.stop(process)

    return {
        "source_file": dataset_manifest.get("source_file"),
        "write_runs": write_runs,
    }


def build_default_adapters(
    args: Any,
    env_map: dict[str, str],
    source_file: str,
) -> list[BaseWriteAdapter]:
    adapters: list[BaseWriteAdapter] = []
    for model_name in args.llm_model_variants:
        for ingest_mode in ("user_only", "pair_slice", "window_10"):
            adapters.append(
                Mem0Adapter(
                    args=args,
                    env_map=env_map,
                    model_name=model_name,
                    ingest_mode=ingest_mode,
                    source_file=source_file,
                )
            )
            adapters.append(
                EverMemOSAdapter(
                    args=args,
                    model_name=model_name,
                    ingest_mode=ingest_mode,
                    source_file=source_file,
                    root_dir=Path(__file__).resolve().parents[2],
                )
            )
    return adapters


def prepare_and_run(
    input_jsonl: Path,
    output_dir: Path,
    args: Any,
    env_map: dict[str, str],
) -> dict[str, Any]:
    bundle = build_dataset_bundle(input_jsonl, seed=args.seed, query_ratio=args.query_ratio)
    dataset_manifest_path = output_dir / "dataset_manifest.json"
    conversation_splits_path = output_dir / "conversation_splits.json"
    write_json(dataset_manifest_path, bundle["dataset_manifest"])
    write_json(conversation_splits_path, bundle["conversation_splits"])
    result = run_write_matrix(
        dataset_manifest=bundle["dataset_manifest"],
        conversation_splits=bundle["conversation_splits"],
        output_dir=output_dir,
        adapters=build_default_adapters(args, env_map, str(input_jsonl)),
        dataset_manifest_path=dataset_manifest_path,
    )
    summary_path = output_dir / "framework_test_report.json"
    write_json(
        summary_path,
        {
            "source_file": str(input_jsonl),
            "generated_files": {
                "dataset_manifest": str(dataset_manifest_path),
                "conversation_splits": str(conversation_splits_path),
                "write_runs": result["write_runs"],
            },
        },
    )
    return {
        **result,
        "dataset_manifest_path": str(dataset_manifest_path),
        "conversation_splits_path": str(conversation_splits_path),
        "report_path": str(summary_path),
    }
