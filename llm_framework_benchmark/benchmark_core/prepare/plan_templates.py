import argparse
from datetime import datetime, timezone
from pathlib import Path

from benchmark_core.plan.io import write_plan_json
from benchmark_core.plan.models import PlanMetadata, RequestProfile


DEFAULT_PROFILE_ID = "default"
DEFAULT_OUTPUT_DIR = "inputs"
DEFAULT_TIMELINE_BATCH_SIZE = 10
DEFAULT_TIMELINE_BATCH_INTERVAL_MS = 1000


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


def build_plan_template(
    output_dir: str | Path,
    plan_id: str,
    mode: str,
    fixed_concurrency: int | None = None,
    timeline_batch_size: int = DEFAULT_TIMELINE_BATCH_SIZE,
    timeline_batch_interval_ms: int = DEFAULT_TIMELINE_BATCH_INTERVAL_MS,
) -> Path:
    plan_dir = Path(output_dir) / "plans" / plan_id
    plan_dir.mkdir(parents=True, exist_ok=True)

    if mode == "fixed_concurrency":
        if fixed_concurrency is None:
            raise ValueError("fixed_concurrency mode requires fixed_concurrency")
        schedule_config = {"concurrency": fixed_concurrency}
    else:
        schedule_config = {
            "batch_size": timeline_batch_size,
            "interval_ms": timeline_batch_interval_ms,
        }

    plan = PlanMetadata(
        plan_id=plan_id,
        plan_version="v1",
        created_at=datetime.now(timezone.utc).isoformat(),
        mode=mode,
        schedule_config=schedule_config,
        request_profiles={DEFAULT_PROFILE_ID: _build_default_profile()},
    )
    write_plan_json(plan_dir / "plan.json", plan)
    return plan_dir


def main() -> None:
    parser = argparse.ArgumentParser(description="生成可复用的轻量 plan 模板")
    parser.add_argument("--output-dir", default=DEFAULT_OUTPUT_DIR, help="输出根目录")
    parser.add_argument("--plan-id", required=True, help="plan 目录名")
    parser.add_argument(
        "--mode",
        choices=["fixed_concurrency", "timeline"],
        required=True,
        help="调度模式",
    )
    parser.add_argument(
        "--fixed-concurrency",
        type=int,
        default=None,
        help="fixed_concurrency 模式下的并发数",
    )
    parser.add_argument(
        "--timeline-batch-size",
        type=int,
        default=DEFAULT_TIMELINE_BATCH_SIZE,
        help="timeline 模式下每批请求数",
    )
    parser.add_argument(
        "--timeline-batch-interval-ms",
        type=int,
        default=DEFAULT_TIMELINE_BATCH_INTERVAL_MS,
        help="timeline 模式下批次间隔毫秒数",
    )
    args = parser.parse_args()

    plan_dir = build_plan_template(
        output_dir=args.output_dir,
        plan_id=args.plan_id,
        mode=args.mode,
        fixed_concurrency=args.fixed_concurrency,
        timeline_batch_size=args.timeline_batch_size,
        timeline_batch_interval_ms=args.timeline_batch_interval_ms,
    )
    print(plan_dir)


if __name__ == "__main__":
    main()
