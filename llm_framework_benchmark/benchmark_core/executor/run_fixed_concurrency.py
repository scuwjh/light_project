import argparse
import asyncio
import uuid
from datetime import datetime, timezone
from pathlib import Path

import aiohttp

from benchmark_core.executor.artifacts import RunArtifactsWriter
from benchmark_core.executor.client import execute_planned_request
from benchmark_core.executor.fixed_concurrency import run_fixed_concurrency
from benchmark_core.executor.gpu_metrics import GPUMetricsMonitor
from benchmark_core.executor.models import RunMetadata
from benchmark_core.executor.progress import TerminalProgressBar
from benchmark_core.executor.run_config import parse_server_config_json
from benchmark_core.executor.server_probe import fetch_models, wait_for_health
from benchmark_core.executor.summary import compute_summary
from benchmark_core.plan.io import (
    load_plan_json,
    read_dataset_jsonl,
    read_requests_jsonl,
)


async def _execute(args) -> Path:
    plan_dir = Path(args.plan_dir)
    plan = load_plan_json(plan_dir / "plan.json")
    if args.dataset_jsonl:
        dataset_path = Path(args.dataset_jsonl)
        planned_requests = list(read_dataset_jsonl(dataset_path))
        dataset_id = dataset_path.parent.name
    elif plan.request_file:
        planned_requests = list(read_requests_jsonl(plan_dir / plan.request_file))
        dataset_id = plan.dataset_id or plan_dir.name
    else:
        raise ValueError(
            "dataset-jsonl is required when plan does not define request_file"
        )

    wait_for_health(args.server_base_url)
    model_info = fetch_models(args.server_base_url)

    run_id = args.run_id or uuid.uuid4().hex[:12]
    started_at = datetime.now(timezone.utc).isoformat()
    writer = RunArtifactsWriter(base_dir=args.output_dir, run_id=run_id)
    metadata = RunMetadata(
        run_id=run_id,
        plan_id=plan.plan_id,
        plan_version=plan.plan_version,
        dataset_id=dataset_id,
        started_at=started_at,
        finished_at=None,
        server_base_url=args.server_base_url,
        model_info=model_info,
        mode=plan.mode,
        output_files={},
        tags={},
        server_config=parse_server_config_json(args.server_config_json),
    )
    writer.initialize(metadata)
    progress_bar = TerminalProgressBar(
        total=len(planned_requests),
        label="fixed_concurrency",
    )
    gpu_monitor = GPUMetricsMonitor(writer.gpu_metrics_jsonl_path)
    gpu_monitor.start()
    results = []
    gpu_summary = None

    try:
        async with aiohttp.ClientSession() as session:
            async def _runner(planned_request):
                profile = plan.request_profiles[planned_request.profile_id]
                return await execute_planned_request(
                    session=session,
                    server_base_url=args.server_base_url,
                    planned_request=planned_request,
                    scheduled_at=0,
                    profile=profile,
                    timeout_seconds=args.timeout_seconds,
                )

            results = await run_fixed_concurrency(
                items=planned_requests,
                concurrency=int(plan.schedule_config["concurrency"]),
                runner=_runner,
                on_progress=progress_bar.update,
            )
    finally:
        progress_bar.close()
        gpu_summary = gpu_monitor.stop()

    for result in results:
        writer.append_result(result)
        if not result.success:
            writer.append_error(result)

    finished_at = datetime.now(timezone.utc).isoformat()
    metadata.finished_at = finished_at
    writer.write_run_metadata(metadata)
    writer.write_summary(compute_summary(results, gpu_summary=gpu_summary))
    return writer.run_dir


def main() -> None:
    parser = argparse.ArgumentParser(
        description="执行 fixed_concurrency 模式的计划"
    )
    parser.add_argument(
        "--server-base-url", required=True, help="已启动服务的 /v1 地址"
    )
    parser.add_argument("--plan-dir", required=True, help="计划目录路径")
    parser.add_argument(
        "--dataset-jsonl",
        default=None,
        help="数据集 JSONL 路径；推荐与轻量 plan 搭配使用",
    )
    parser.add_argument("--output-dir", default="outputs", help="运行输出根目录")
    parser.add_argument(
        "--timeout-seconds", type=int, default=600, help="单请求超时时间"
    )
    parser.add_argument("--run-id", default=None, help="可选的运行 ID")
    parser.add_argument(
        "--server-config-json",
        default=None,
        help="服务启动参数的 JSON 字符串",
    )
    args = parser.parse_args()

    run_dir = asyncio.run(_execute(args))
    print(run_dir)


if __name__ == "__main__":
    main()
