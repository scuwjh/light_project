import argparse
import hashlib
import json
import tempfile
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterator


DEFAULT_OUTPUT_DIR = "inputs"


@dataclass(slots=True)
class SourceRecord:
    data_id: str
    prompt: str
    chosen: str
    rejected: str
    source_tag: str


def _extract_prompt(record: dict) -> str:
    prompt_messages = [
        message
        for message in record.get("conversations", [])
        if message.get("chatml_prompt")
    ]
    if prompt_messages:
        return str(prompt_messages[-1]["chatml_prompt"])

    user_messages = [
        message
        for message in record.get("conversations", [])
        if message.get("role") == "user"
    ]
    if user_messages and user_messages[-1].get("content"):
        return str(user_messages[-1]["content"])

    content_messages = [
        message for message in record.get("conversations", []) if message.get("content")
    ]
    if content_messages:
        return str(content_messages[-1]["content"])

    if record.get("prompt"):
        return str(record["prompt"])
    raise ValueError("Record does not contain a usable prompt field")


def _build_dedup_key(record: dict) -> str:
    key_payload = json.dumps(
        {
            "prompt": _extract_prompt(record),
            "chosen": record.get("chosen"),
            "rejected": record.get("rejected"),
        },
        ensure_ascii=False,
        sort_keys=True,
    )
    return hashlib.sha256(key_payload.encode("utf-8")).hexdigest()


def _iter_source_records(
    path: str | Path, source_tag: str
) -> Iterator[tuple[str, SourceRecord]]:
    source_path = Path(path)
    with source_path.open("r", encoding="utf-8") as handle:
        for index, line in enumerate(handle, start=1):
            line = line.strip()
            if not line:
                continue
            raw_record = json.loads(line)
            yield (
                _build_dedup_key(raw_record),
                SourceRecord(
                    data_id=str(
                        raw_record.get("data_id") or f"{source_tag}_{index:06d}"
                    ),
                    prompt=_extract_prompt(raw_record),
                    chosen=str(raw_record.get("chosen", "")),
                    rejected=str(raw_record.get("rejected", "")),
                    source_tag=source_tag,
                ),
            )


def _write_record(handle, record: SourceRecord) -> None:
    handle.write(json.dumps(asdict(record), ensure_ascii=False) + "\n")


def _iter_deduped_records(path: Path) -> Iterator[SourceRecord]:
    with path.open("r", encoding="utf-8") as handle:
        for line in handle:
            line = line.strip()
            if not line:
                continue
            yield SourceRecord(**json.loads(line))


def _prepare_deduped_pools(
    source_a: str | Path,
    source_b: str | Path,
    source_a_name: str,
    source_b_name: str,
    workspace_dir: Path,
) -> tuple[Path, Path, dict]:
    source_a_pool_path = workspace_dir / f"{source_a_name}.deduped.jsonl"
    source_b_pool_path = workspace_dir / f"{source_b_name}.deduped.jsonl"

    source_b_keys: set[str] = set()
    source_b_duplicates_removed = 0
    source_b_after = 0
    with source_b_pool_path.open("w", encoding="utf-8") as handle:
        for dedup_key, record in _iter_source_records(source_b, source_b_name):
            if dedup_key in source_b_keys:
                source_b_duplicates_removed += 1
                continue
            source_b_keys.add(dedup_key)
            _write_record(handle, record)
            source_b_after += 1

    source_a_keys: set[str] = set()
    source_a_duplicates_removed = 0
    source_a_after = 0
    with source_a_pool_path.open("w", encoding="utf-8") as handle:
        for dedup_key, record in _iter_source_records(source_a, source_a_name):
            if dedup_key in source_a_keys or dedup_key in source_b_keys:
                source_a_duplicates_removed += 1
                continue
            source_a_keys.add(dedup_key)
            _write_record(handle, record)
            source_a_after += 1

    return (
        source_a_pool_path,
        source_b_pool_path,
        {
            "source_a_before": source_a_after + source_a_duplicates_removed,
            "source_b_before": source_b_after + source_b_duplicates_removed,
            "source_a_after": source_a_after,
            "source_b_after": source_b_after,
            "source_a_duplicates_removed": source_a_duplicates_removed,
            "source_b_duplicates_removed": source_b_duplicates_removed,
        },
    )


def _resolve_targets(
    request_count: int,
    ratio_a: int,
    ratio_b: int,
    available_a: int,
    available_b: int,
) -> tuple[int, int, bool]:
    target_a = (request_count * ratio_a) // (ratio_a + ratio_b)
    target_b = request_count - target_a
    actual_a = min(target_a, available_a)
    actual_b = min(target_b, available_b)
    remaining = request_count - actual_a - actual_b
    ratio_degraded = actual_a != target_a or actual_b != target_b

    if remaining > 0:
        extra_a = min(remaining, available_a - actual_a)
        actual_a += extra_a
        remaining -= extra_a
    if remaining > 0:
        extra_b = min(remaining, available_b - actual_b)
        actual_b += extra_b
        remaining -= extra_b

    if remaining > 0:
        raise ValueError("Not enough deduplicated records to satisfy request_count")
    if actual_a != target_a or actual_b != target_b:
        ratio_degraded = True
    return actual_a, actual_b, ratio_degraded


def _write_mixed_dataset(
    source_a_pool_path: Path,
    source_b_pool_path: Path,
    dataset_dir: Path,
    dataset_id: str,
    source_a: str | Path,
    source_b: str | Path,
    source_a_name: str,
    source_b_name: str,
    ratio_a: int,
    ratio_b: int,
    request_count: int,
    dedup_stats: dict,
    actual_a: int,
    actual_b: int,
    ratio_degraded: bool,
) -> None:
    dataset_dir.mkdir(parents=True, exist_ok=True)
    source_mix_path = dataset_dir / "source_mix.jsonl"
    manifest_path = dataset_dir / "manifest.json"

    iterator_a = _iter_deduped_records(source_a_pool_path)
    iterator_b = _iter_deduped_records(source_b_pool_path)
    written_a = 0
    written_b = 0

    with source_mix_path.open("w", encoding="utf-8") as handle:
        while written_a < actual_a or written_b < actual_b:
            for _ in range(ratio_a):
                if written_a >= actual_a:
                    break
                _write_record(handle, next(iterator_a))
                written_a += 1
            for _ in range(ratio_b):
                if written_b >= actual_b:
                    break
                _write_record(handle, next(iterator_b))
                written_b += 1

    manifest_path.write_text(
        json.dumps(
            {
                "dataset_id": dataset_id,
                "created_at": datetime.now(timezone.utc).isoformat(),
                "source_a": str(source_a),
                "source_b": str(source_b),
                "source_a_name": source_a_name,
                "source_b_name": source_b_name,
                "ratio_a": ratio_a,
                "ratio_b": ratio_b,
                "request_count": request_count,
                "dedup_key": "sha256(prompt + chosen + rejected)",
                "dedup_stats": dedup_stats,
                "actual_counts": {
                    source_a_name: written_a,
                    source_b_name: written_b,
                },
                "ratio_degraded": ratio_degraded,
                "output_file": str(source_mix_path),
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )


def build_mixed_dataset(
    source_a: str | Path,
    source_b: str | Path,
    source_a_name: str,
    source_b_name: str,
    output_dir: str | Path,
    request_count: int,
    ratio_a: int,
    ratio_b: int,
) -> Path:
    dataset_dirs = build_mixed_datasets(
        source_a=source_a,
        source_b=source_b,
        source_a_name=source_a_name,
        source_b_name=source_b_name,
        output_dir=output_dir,
        request_count=request_count,
        mixes=[(ratio_a, ratio_b)],
    )
    return dataset_dirs[0]


def build_mixed_datasets(
    source_a: str | Path,
    source_b: str | Path,
    source_a_name: str,
    source_b_name: str,
    output_dir: str | Path,
    request_count: int,
    mixes: list[tuple[int, int]],
) -> list[Path]:
    if not mixes:
        raise ValueError("mixes must not be empty")
    if any(
        ratio_a < 0 or ratio_b < 0 or (ratio_a == 0 and ratio_b == 0)
        for ratio_a, ratio_b in mixes
    ):
        raise ValueError("mixes contains invalid ratio")

    output_root = Path(output_dir)
    with tempfile.TemporaryDirectory(prefix="mix_window_sources_") as workspace:
        workspace_dir = Path(workspace)
        source_a_pool_path, source_b_pool_path, dedup_stats = _prepare_deduped_pools(
            source_a=source_a,
            source_b=source_b,
            source_a_name=source_a_name,
            source_b_name=source_b_name,
            workspace_dir=workspace_dir,
        )

        result_dirs: list[Path] = []
        for ratio_a, ratio_b in mixes:
            actual_a, actual_b, ratio_degraded = _resolve_targets(
                request_count=request_count,
                ratio_a=ratio_a,
                ratio_b=ratio_b,
                available_a=dedup_stats["source_a_after"],
                available_b=dedup_stats["source_b_after"],
            )
            dataset_id = (
                f"{source_a_name}_{source_b_name}_r{ratio_a}_{ratio_b}_n{request_count}"
            )
            dataset_dir = output_root / "datasets" / dataset_id
            _write_mixed_dataset(
                source_a_pool_path=source_a_pool_path,
                source_b_pool_path=source_b_pool_path,
                dataset_dir=dataset_dir,
                dataset_id=dataset_id,
                source_a=source_a,
                source_b=source_b,
                source_a_name=source_a_name,
                source_b_name=source_b_name,
                ratio_a=ratio_a,
                ratio_b=ratio_b,
                request_count=request_count,
                dedup_stats=dedup_stats,
                actual_a=actual_a,
                actual_b=actual_b,
                ratio_degraded=ratio_degraded,
            )
            result_dirs.append(dataset_dir)
    return result_dirs


def _parse_mix(raw_value: str) -> tuple[int, int]:
    parts = raw_value.split(":", maxsplit=1)
    if len(parts) != 2:
        raise ValueError(f"Invalid mix value: {raw_value}")
    ratio_a = int(parts[0])
    ratio_b = int(parts[1])
    if ratio_a < 0 or ratio_b < 0 or (ratio_a == 0 and ratio_b == 0):
        raise ValueError(f"Invalid mix value: {raw_value}")
    return ratio_a, ratio_b


def main() -> None:
    parser = argparse.ArgumentParser(description="生成 ws11/ws101 混合数据集")
    parser.add_argument("--source-a", required=True, help="第一份源 JSONL 路径")
    parser.add_argument("--source-b", required=True, help="第二份源 JSONL 路径")
    parser.add_argument("--source-a-name", required=True, help="第一份源名称")
    parser.add_argument("--source-b-name", required=True, help="第二份源名称")
    parser.add_argument(
        "--output-dir", default=DEFAULT_OUTPUT_DIR, help="混合数据集输出根目录"
    )
    parser.add_argument(
        "--request-count", type=int, required=True, help="每套混合数据集的样本数"
    )
    parser.add_argument(
        "--mix",
        action="append",
        required=True,
        help="混合比例，格式如 8:2，可重复传入",
    )
    args = parser.parse_args()

    dataset_dirs = build_mixed_datasets(
        source_a=args.source_a,
        source_b=args.source_b,
        source_a_name=args.source_a_name,
        source_b_name=args.source_b_name,
        output_dir=args.output_dir,
        request_count=args.request_count,
        mixes=[_parse_mix(raw_value) for raw_value in args.mix],
    )
    for dataset_dir in dataset_dirs:
        print(dataset_dir)


if __name__ == "__main__":
    main()
