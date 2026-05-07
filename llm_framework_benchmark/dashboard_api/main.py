import argparse
from pathlib import Path

from aiohttp import web

from benchmark_core.analysis.dashboard_snapshot import (
    load_dashboard_snapshot,
    write_dashboard_snapshot,
)

OUTPUTS_DIR_KEY = web.AppKey("outputs_dir", Path)
SNAPSHOT_PATH_KEY = web.AppKey("snapshot_path", Path)


def resolve_snapshot_path(outputs_dir: Path, snapshot_path: str | Path | None) -> Path:
    if snapshot_path is not None:
        return Path(snapshot_path)
    return outputs_dir / "dashboard_data" / "latest_snapshot.json"


def load_or_build_snapshot(outputs_dir: Path, snapshot_path: Path) -> dict:
    if snapshot_path.exists():
        return load_dashboard_snapshot(snapshot_path)
    write_dashboard_snapshot(outputs_dir, snapshot_path)
    return load_dashboard_snapshot(snapshot_path)


async def handle_snapshot(request: web.Request) -> web.Response:
    snapshot = load_or_build_snapshot(
        request.app[OUTPUTS_DIR_KEY], request.app[SNAPSHOT_PATH_KEY]
    )
    return web.json_response(snapshot)


async def handle_rescan(request: web.Request) -> web.Response:
    snapshot_path = write_dashboard_snapshot(
        request.app[OUTPUTS_DIR_KEY], request.app[SNAPSHOT_PATH_KEY]
    )
    snapshot = load_dashboard_snapshot(snapshot_path)
    return web.json_response(
        {
            "snapshot_path": str(snapshot_path),
            "snapshot": snapshot,
        }
    )


async def handle_matrices(request: web.Request) -> web.Response:
    snapshot = load_or_build_snapshot(
        request.app[OUTPUTS_DIR_KEY], request.app[SNAPSHOT_PATH_KEY]
    )
    return web.json_response({"items": snapshot["matrices"]})


async def handle_matrix_detail(request: web.Request) -> web.Response:
    snapshot = load_or_build_snapshot(
        request.app[OUTPUTS_DIR_KEY], request.app[SNAPSHOT_PATH_KEY]
    )
    matrix_id = request.match_info["matrix_id"]
    matrix = next(
        (item for item in snapshot["matrices"] if item["matrix_id"] == matrix_id),
        None,
    )
    if matrix is None:
        raise web.HTTPNotFound(text=f"matrix not found: {matrix_id}")

    case_id_set = set(matrix.get("case_ids", []))
    cases = [case for case in snapshot["cases"] if case["case_id"] in case_id_set]
    return web.json_response({"matrix": matrix, "cases": cases})


async def handle_run_detail(request: web.Request) -> web.Response:
    snapshot = load_or_build_snapshot(
        request.app[OUTPUTS_DIR_KEY], request.app[SNAPSHOT_PATH_KEY]
    )
    run_id = request.match_info["run_id"]
    run = next((item for item in snapshot["runs"] if item["run_id"] == run_id), None)
    if run is None:
        raise web.HTTPNotFound(text=f"run not found: {run_id}")
    return web.json_response({"run": run})


def create_app(
    *,
    outputs_dir: str | Path = "outputs",
    snapshot_path: str | Path | None = None,
) -> web.Application:
    app = web.Application()
    app[OUTPUTS_DIR_KEY] = Path(outputs_dir)
    app[SNAPSHOT_PATH_KEY] = resolve_snapshot_path(app[OUTPUTS_DIR_KEY], snapshot_path)
    app.add_routes(
        [
            web.get("/api/snapshot", handle_snapshot),
            web.post("/api/rescan", handle_rescan),
            web.get("/api/matrices", handle_matrices),
            web.get("/api/matrix/{matrix_id}", handle_matrix_detail),
            web.get("/api/run/{run_id}", handle_run_detail),
        ]
    )
    return app


def main() -> int:
    parser = argparse.ArgumentParser(description="启动 dashboard 本地 API。")
    parser.add_argument(
        "--outputs-dir",
        default="outputs",
        help="实验输出目录，默认 outputs。",
    )
    parser.add_argument(
        "--snapshot-path",
        help="可选，自定义快照路径。",
    )
    parser.add_argument(
        "--host",
        default="127.0.0.1",
        help="监听地址，默认 127.0.0.1。",
    )
    parser.add_argument(
        "--port",
        type=int,
        default=18080,
        help="监听端口，默认 18080。",
    )
    args = parser.parse_args()
    web.run_app(
        create_app(outputs_dir=args.outputs_dir, snapshot_path=args.snapshot_path),
        host=args.host,
        port=args.port,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
