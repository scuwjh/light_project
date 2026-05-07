import argparse
import json
from datetime import datetime, timezone
from pathlib import Path

from benchmark_core.plan.io import write_plan_json, write_requests_jsonl
from benchmark_core.plan.models import PlanMetadata, PlannedRequest, RequestProfile


DEFAULT_PROFILE_ID = "default"
DEFAULT_TIMELINE_BATCH_SIZE = 10
DEFAULT_TIMELINE_BATCH_INTERVAL_MS = 1000
DEFAULT_FIXED_CONCURRENCY = 16
DEFAULT_OUTPUT_DIR = "inputs"
DEFAULT_REQUEST_COUNT = 256


def _build_dataset_slug(source_path: Path) -> str:
    if source_path.name == "source_mix.jsonl":
        return source_path.parent.name
    return source_path.stem.replace(".", "_")


def _build_default_profile() -> RequestProfile:
    return RequestProfile(
        max_tokens=64,
        temperature=1.0,
        top_p=0.9,
        top_k=50,
        min_p=0.05,
        repetition_penalty=1.0,
        stop=["<|im_end|>"],
        stream=False,
        skip_special_tokens=False,
    )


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

    user_prompts = [
        message["chatml_prompt"]
        for message in record.get("conversations", [])
        if message.get("role") == "user" and message.get("chatml_prompt")
    ]
    if user_prompts:
        return str(user_prompts[-1])

    content_messages = [
        message["content"]
        for message in record.get("conversations", [])
        if message.get("content")
    ]
    if content_messages:
        return str(content_messages[-1])

    raise ValueError("Record does not contain a usable prompt")


def _iter_source_records(source_jsonl: Path):
    with source_jsonl.open("r", encoding="utf-8") as handle:
        for line in handle:
            line = line.strip()
            if not line:
                continue
            yield json.loads(line)


def build_minimal_plan(
    source_jsonl: str | Path,
    output_dir: str | Path,
    request_count: int,
    mode: str,
    fixed_concurrency: int = DEFAULT_FIXED_CONCURRENCY,
    timeline_batch_size: int = DEFAULT_TIMELINE_BATCH_SIZE,
    timeline_batch_interval_ms: int = DEFAULT_TIMELINE_BATCH_INTERVAL_MS,
) -> Path:
    source_path = Path(source_jsonl)
    base_output_dir = Path(output_dir)
    dataset_slug = _build_dataset_slug(source_path)

    if mode == "fixed_concurrency":
        plan_id = (
            f"{dataset_slug}_fixed_concurrency_c{fixed_concurrency}_{request_count}"
        )
    else:
        plan_id = f"{dataset_slug}_timeline_{request_count}"
    plan_dir = base_output_dir / "plans" / plan_id
    plan_dir.mkdir(parents=True, exist_ok=True)

    planned_requests: list[PlannedRequest] = []
    for index, record in enumerate(_iter_source_records(source_path)):
        if index >= request_count:
            break
        prompt = _extract_prompt(record)
        item_number = index + 1
        planned_requests.append(
            PlannedRequest(
                request_id=f"req_{item_number:06d}",
                profile_id=DEFAULT_PROFILE_ID,
                data_id=str(record.get("data_id") or f"data_{item_number:06d}"),
                prompt=prompt,
            )
        )

    if len(planned_requests) != request_count:
        raise ValueError(
            "Expected "
            f"{request_count} requests, got {len(planned_requests)} "
            f"from {source_path}"
        )

    plan = PlanMetadata(
        plan_id=plan_id,
        plan_version="v1",
        dataset_id=dataset_slug,
        created_at=datetime.now(timezone.utc).isoformat(),
        mode=mode,
        request_file="requests.jsonl",
        schedule_config=(
            {"concurrency": fixed_concurrency}
            if mode == "fixed_concurrency"
            else {
                "batch_size": timeline_batch_size,
                "interval_ms": timeline_batch_interval_ms,
            }
        ),
        request_profiles={DEFAULT_PROFILE_ID: _build_default_profile()},
    )

    write_plan_json(plan_dir / "plan.json", plan)
    write_requests_jsonl(plan_dir / "requests.jsonl", planned_requests)
    return plan_dir


def main() -> None:
    parser = argparse.ArgumentParser(
        description="生成最小可运行的 ws101 基准测试计划"
    )
    parser.add_argument(
        "--source-jsonl", required=True, help="ws101 输入 JSONL 文件路径"
    )
    parser.add_argument(
        "--output-dir",
        default=DEFAULT_OUTPUT_DIR,
        help="生成计划文件的输出根目录",
    )
    parser.add_argument(
        "--request-count",
        type=int,
        default=DEFAULT_REQUEST_COUNT,
        help="计划中生成的请求数量",
    )
    parser.add_argument(
        "--mode",
        choices=["fixed_concurrency", "timeline"],
        required=True,
        help="计划调度模式",
    )
    parser.add_argument(
        "--timeline-batch-size",
        type=int,
        default=DEFAULT_TIMELINE_BATCH_SIZE,
        help="timeline 模式下每批并发发送的请求数",
    )
    parser.add_argument(
        "--fixed-concurrency",
        type=int,
        default=DEFAULT_FIXED_CONCURRENCY,
        help="fixed_concurrency 模式下的固定并发数",
    )
    parser.add_argument(
        "--timeline-batch-interval-ms",
        type=int,
        default=DEFAULT_TIMELINE_BATCH_INTERVAL_MS,
        help="timeline 模式下批次之间的时间间隔（毫秒）",
    )
    args = parser.parse_args()

    plan_dir = build_minimal_plan(
        source_jsonl=args.source_jsonl,
        output_dir=args.output_dir,
        request_count=args.request_count,
        mode=args.mode,
        fixed_concurrency=args.fixed_concurrency,
        timeline_batch_size=args.timeline_batch_size,
        timeline_batch_interval_ms=args.timeline_batch_interval_ms,
    )
    print(plan_dir)


if __name__ == "__main__":
    main()
