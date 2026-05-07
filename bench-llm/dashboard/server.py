#!/usr/bin/env python3
"""
Dashboard Server — Lightweight HTTP server for benchmark analysis.

Serves the dashboard HTML and provides REST API to discover/load results
from server-side paths. No external dependencies beyond Python stdlib.

Usage:
    python dashboard/server.py                              # default: results/ directory, port 8088
    python dashboard/server.py --results-dir /path/to/results --port 9090
    python dashboard/server.py --results-dir results/,/other/results  # multiple dirs
"""

import argparse
import json
import mimetypes
import os
import sys
from http.server import HTTPServer, BaseHTTPRequestHandler
from pathlib import Path
from urllib.parse import urlparse, parse_qs

DASHBOARD_DIR = Path(__file__).parent
DEFAULT_RESULTS_DIRS = [str(Path(__file__).parent.parent / "results")]


class DashboardHandler(BaseHTTPRequestHandler):
    results_dirs: list[str] = DEFAULT_RESULTS_DIRS

    def log_message(self, format, *args):
        sys.stderr.write(f"[dashboard] {args[0]}\n")

    def _send_json(self, data, status=200):
        body = json.dumps(data, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Access-Control-Allow-Origin", "*")
        self.end_headers()
        self.wfile.write(body)

    def _send_file(self, filepath, content_type=None):
        path = Path(filepath)
        if not path.exists():
            self.send_error(404)
            return
        data = path.read_bytes()
        if not content_type:
            content_type = mimetypes.guess_type(str(path))[0] or "application/octet-stream"
        self.send_response(200)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Access-Control-Allow-Origin", "*")
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        parsed = urlparse(self.path)
        path = parsed.path
        qs = parse_qs(parsed.query)

        # API endpoints
        if path == "/api/results":
            self._handle_list_results()
        elif path == "/api/summary":
            self._handle_load_file(qs, "summary.jsonl")
        elif path == "/api/samples":
            self._handle_load_file(qs, None)
        elif path == "/api/outputs":
            self._handle_load_file(qs, None)
        elif path == "/" or path == "/index.html":
            self._send_file(DASHBOARD_DIR / "index.html", "text/html; charset=utf-8")
        else:
            # static file serving from dashboard dir
            safe_path = DASHBOARD_DIR / path.lstrip("/")
            if safe_path.exists() and safe_path.is_file():
                self._send_file(safe_path)
            else:
                self.send_error(404)

    def _handle_list_results(self):
        """Scan results directories for summary.jsonl files and return metadata."""
        results = []
        for rdir in self.results_dirs:
            rpath = Path(rdir)
            if not rpath.exists():
                continue
            for summary_file in sorted(rpath.rglob("summary.jsonl")):
                rel = str(summary_file.relative_to(rpath))
                plan_dir = summary_file.parent.name

                # peek at first and last line for metadata
                meta = {"plan_name": plan_dir, "path": str(summary_file), "rel_path": rel, "base_dir": str(rpath)}
                print(f'load {meta}')
                try:
                    lines = summary_file.read_text().strip().splitlines()
                    meta["num_rows"] = len(lines)
                    if lines:
                        first = json.loads(lines[0])
                        meta["timestamp"] = first.get("timestamp", "")
                        meta["engine"] = first.get("config", {}).get("engine", "")
                        meta["gpu_model"] = first.get("env", {}).get("gpu_model", "")

                        # collect unique configs and workloads
                        configs = set()
                        workloads = set()
                        for l in lines:
                            try:
                                d = json.loads(l)
                                configs.add(d.get("config", {}).get("config_id", ""))
                                workloads.add(d.get("workload", {}).get("workload_id", ""))
                            except Exception:
                                pass
                        meta["configs"] = sorted(configs - {""})
                        meta["workloads"] = sorted(workloads - {""})
                except Exception:
                    meta["num_rows"] = 0

                # check for env snapshot
                env_path = summary_file.parent / "environment.yaml"
                meta["has_env"] = env_path.exists()

                # list available sample files
                samples_dir = summary_file.parent / "samples"
                if samples_dir.exists():
                    meta["sample_files"] = sorted([str(f) for f in samples_dir.glob("*.jsonl")])[:20]
                else:
                    meta["sample_files"] = []

                # list available output sample files
                outputs_dir = summary_file.parent / "outputs"
                if outputs_dir.exists():
                    meta["output_files"] = sorted([str(f) for f in outputs_dir.glob("*_outputs.jsonl")])
                else:
                    meta["output_files"] = []

                results.append(meta)

        self._send_json({"results": results})

    def _handle_load_file(self, qs, default_name):
        """Load a JSONL file and return its contents as JSON array."""
        filepath = qs.get("path", [None])[0]
        if not filepath:
            self._send_json({"error": "missing path parameter"}, 400)
            return

        path = Path(filepath)
        # security: ensure path is within a results dir
        allowed = False
        for rdir in self.results_dirs:
            try:
                path.resolve().relative_to(Path(rdir).resolve())
                allowed = True
                break
            except ValueError:
                continue

        if not allowed:
            self._send_json({"error": "path outside allowed directories"}, 403)
            return

        if not path.exists():
            self._send_json({"error": f"file not found: {filepath}"}, 404)
            return

        rows = []
        try:
            with open(path, encoding="utf-8") as f:
                for line in f:
                    line = line.strip()
                    if line:
                        rows.append(json.loads(line))
        except Exception as e:
            self._send_json({"error": str(e)}, 500)
            return

        self._send_json({"path": str(path), "count": len(rows), "data": rows})


def main():
    parser = argparse.ArgumentParser(description="LLM Benchmark Dashboard Server")
    parser.add_argument("--port", type=int, default=8088)
    parser.add_argument("--host", default="0.0.0.0")
    parser.add_argument(
        "--results-dir",
        default=None,
        help="Comma-separated list of results directories to scan (default: ./results/)",
    )
    args = parser.parse_args()

    if args.results_dir:
        DashboardHandler.results_dirs = [d.strip() for d in args.results_dir.split(",")]
    else:
        # auto-detect: look for results/ relative to project root
        project_root = DASHBOARD_DIR.parent
        DashboardHandler.results_dirs = [str(project_root / "results")]

    print(f"[dashboard] Scanning results dirs: {DashboardHandler.results_dirs}")
    print(f"[dashboard] Starting server at http://{args.host}:{args.port}")
    print(f"[dashboard] Open http://localhost:{args.port} in your browser")

    server = HTTPServer((args.host, args.port), DashboardHandler)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\n[dashboard] Shutting down.")
        server.server_close()


if __name__ == "__main__":
    main()
