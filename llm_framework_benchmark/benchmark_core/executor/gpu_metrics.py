import json
import shutil
import subprocess
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


NVIDIA_SMI_QUERY = [
    "nvidia-smi",
    "--query-gpu=index,uuid,name,utilization.gpu,utilization.memory,memory.used,memory.total",
    "--format=csv,noheader,nounits",
]


def _to_float(raw_value: str) -> float:
    value = raw_value.strip()
    if not value or value == "[N/A]":
        return 0.0
    return float(value)


def parse_nvidia_smi_csv(output: str) -> list[dict[str, Any]]:
    records: list[dict[str, Any]] = []
    for line in output.splitlines():
        line = line.strip()
        if not line:
            continue
        parts = [part.strip() for part in line.split(",", maxsplit=6)]
        if len(parts) != 7:
            continue
        memory_total_mb = _to_float(parts[6])
        memory_used_mb = _to_float(parts[5])
        memory_utilization = (
            (memory_used_mb / memory_total_mb) * 100.0 if memory_total_mb else 0.0
        )
        records.append(
            {
                "index": int(parts[0]),
                "uuid": parts[1],
                "name": parts[2],
                "utilization_gpu": _to_float(parts[3]),
                "utilization_memory": _to_float(parts[4]),
                "memory_used_mb": memory_used_mb,
                "memory_total_mb": memory_total_mb,
                "memory_utilization": memory_utilization,
            }
        )
    return records


def load_gpu_metrics_jsonl(path: str | Path) -> list[dict[str, Any]]:
    metrics_path = Path(path)
    if not metrics_path.exists():
        return []

    records: list[dict[str, Any]] = []
    with metrics_path.open("r", encoding="utf-8") as handle:
        for line in handle:
            line = line.strip()
            if not line:
                continue
            records.append(json.loads(line))
    return records


def aggregate_gpu_metrics(records: list[dict[str, Any]]) -> dict[str, Any]:
    if not records:
        return {
            "available": False,
            "sample_count": 0,
            "overall": {},
            "per_gpu": [],
        }

    def _build_stats(items: list[dict[str, Any]]) -> dict[str, float]:
        gpu_utils = [float(item.get("utilization_gpu", 0.0)) for item in items]
        memory_used = [float(item.get("memory_used_mb", 0.0)) for item in items]
        memory_utils = []
        memory_used_ratios = []
        for item in items:
            memory_total = float(item.get("memory_total_mb", 0.0))
            if item.get("utilization_memory") is not None:
                memory_utils.append(float(item["utilization_memory"]))
            elif item.get("memory_utilization") is not None:
                memory_utils.append(float(item["memory_utilization"]))
            elif memory_total:
                memory_utils.append(
                    (float(item.get("memory_used_mb", 0.0)) / memory_total) * 100.0
                )
            else:
                memory_utils.append(0.0)

            if item.get("memory_utilization") is not None:
                memory_used_ratios.append(float(item["memory_utilization"]))
                continue

            if memory_total:
                memory_used_ratios.append(
                    (float(item.get("memory_used_mb", 0.0)) / memory_total) * 100.0
                )
            else:
                memory_used_ratios.append(0.0)
        return {
            "avg_gpu_utilization": sum(gpu_utils) / len(gpu_utils),
            "max_gpu_utilization": max(gpu_utils),
            "avg_memory_utilization": sum(memory_utils) / len(memory_utils),
            "max_memory_utilization": max(memory_utils),
            "avg_memory_used_ratio": sum(memory_used_ratios)
            / len(memory_used_ratios),
            "max_memory_used_ratio": max(memory_used_ratios),
            "avg_memory_used_mb": sum(memory_used) / len(memory_used),
            "max_memory_used_mb": max(memory_used),
        }

    grouped: dict[tuple[int, str], list[dict[str, Any]]] = {}
    for record in records:
        key = (int(record["index"]), str(record["uuid"]))
        grouped.setdefault(key, []).append(record)

    per_gpu = []
    for (_, _), gpu_records in sorted(grouped.items(), key=lambda item: item[0][0]):
        first = gpu_records[0]
        gpu_summary = {
            "index": first["index"],
            "uuid": first["uuid"],
            "name": first["name"],
            "sample_count": len(gpu_records),
        }
        gpu_summary.update(_build_stats(gpu_records))
        per_gpu.append(gpu_summary)

    return {
        "available": True,
        "sample_count": len(records),
        "overall": _build_stats(records),
        "per_gpu": per_gpu,
    }


class GPUMetricsMonitor:
    def __init__(self, output_path: str | Path, interval_seconds: float = 1.0):
        self.output_path = Path(output_path)
        self.interval_seconds = interval_seconds
        self._records: list[dict[str, Any]] = []
        self._stop_event = threading.Event()
        self._thread: threading.Thread | None = None
        self._error_message: str | None = None

    def start(self) -> None:
        self.output_path.parent.mkdir(parents=True, exist_ok=True)
        self.output_path.write_text("", encoding="utf-8")
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()

    def stop(self) -> dict[str, Any]:
        self._stop_event.set()
        if self._thread is not None:
            self._thread.join(timeout=self.interval_seconds + 1.0)
        summary = aggregate_gpu_metrics(self._records)
        if self._error_message:
            summary["error_message"] = self._error_message
        return summary

    def _run(self) -> None:
        while not self._stop_event.is_set():
            self._collect_once()
            if self._stop_event.wait(self.interval_seconds):
                break

    def _collect_once(self) -> None:
        if shutil.which("nvidia-smi") is None:
            self._error_message = "nvidia-smi not found"
            self._stop_event.set()
            return

        try:
            result = subprocess.run(
                NVIDIA_SMI_QUERY,
                check=True,
                capture_output=True,
                text=True,
            )
        except (OSError, subprocess.CalledProcessError) as exc:
            self._error_message = str(exc)
            self._stop_event.set()
            return

        sampled_at = datetime.now(timezone.utc).isoformat()
        records = parse_nvidia_smi_csv(result.stdout)
        for record in records:
            record["sampled_at"] = sampled_at
            self._records.append(record)
            with self.output_path.open("a", encoding="utf-8") as handle:
                handle.write(json.dumps(record, ensure_ascii=False) + "\n")
