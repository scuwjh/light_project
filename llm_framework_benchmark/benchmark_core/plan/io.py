import json
from pathlib import Path
from typing import Iterable, Iterator

from .models import PlanMetadata, PlannedRequest


def write_plan_json(path: str | Path, plan: PlanMetadata) -> None:
    plan_path = Path(path)
    plan_path.parent.mkdir(parents=True, exist_ok=True)
    plan_path.write_text(
        json.dumps(plan.to_dict(), ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


def load_plan_json(path: str | Path) -> PlanMetadata:
    plan_path = Path(path)
    data = json.loads(plan_path.read_text(encoding="utf-8"))
    return PlanMetadata.from_dict(data)


def write_requests_jsonl(
    path: str | Path, requests: Iterable[PlannedRequest]
) -> None:
    requests_path = Path(path)
    requests_path.parent.mkdir(parents=True, exist_ok=True)
    with requests_path.open("w", encoding="utf-8") as handle:
        for request in requests:
            handle.write(json.dumps(request.to_dict(), ensure_ascii=False) + "\n")


def read_requests_jsonl(path: str | Path) -> Iterator[PlannedRequest]:
    requests_path = Path(path)
    with requests_path.open("r", encoding="utf-8") as handle:
        for line in handle:
            line = line.strip()
            if not line:
                continue
            yield PlannedRequest.from_dict(json.loads(line))


def _extract_prompt(record: dict) -> str:
    if record.get("prompt"):
        return str(record["prompt"])

    prompt_messages = [
        message["chatml_prompt"]
        for message in record.get("conversations", [])
        if message.get("chatml_prompt")
    ]
    if prompt_messages:
        return str(prompt_messages[-1])

    content_messages = [
        message["content"]
        for message in record.get("conversations", [])
        if message.get("content")
    ]
    if content_messages:
        return str(content_messages[-1])

    raise ValueError("Record does not contain a usable prompt")


def read_dataset_jsonl(
    path: str | Path, default_profile_id: str = "default"
) -> Iterator[PlannedRequest]:
    dataset_path = Path(path)
    with dataset_path.open("r", encoding="utf-8") as handle:
        for index, line in enumerate(handle, start=1):
            line = line.strip()
            if not line:
                continue
            record = json.loads(line)
            item_number = index
            yield PlannedRequest(
                request_id=str(
                    record.get("request_id") or f"req_{item_number:06d}"
                ),
                profile_id=str(record.get("profile_id") or default_profile_id),
                data_id=str(record.get("data_id") or f"data_{item_number:06d}"),
                prompt=_extract_prompt(record),
            )
