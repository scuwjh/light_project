#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.runners.write_runner import prepare_and_run  # noqa: E402
from src.shared_env import ROOT_ENV_FILE, read_env_file  # noqa: E402


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="运行统一的记忆写入矩阵")
    parser.add_argument("input_jsonl", type=Path, help="输入 JSONL")
    parser.add_argument("--output-dir", type=Path, required=True, help="输出目录")
    parser.add_argument("--llm-model-variants", nargs="+", default=["gpt-4o-mini", "gpt-5-mini"])
    parser.add_argument("--seed", type=int, default=7)
    parser.add_argument("--query-ratio", type=float, default=0.3)

    parser.add_argument("--mem0-embedding-model", default="Qwen/Qwen3-Embedding-8B")
    parser.add_argument("--mem0-reranker-model", default="gpt-4o-mini")
    parser.add_argument("--mem0-reranker-top-k", type=int, default=5)
    parser.add_argument("--mem0-reranker-max-tokens", type=int, default=60)
    parser.add_argument("--mem0-pg-host", default="localhost")
    parser.add_argument("--mem0-pg-port", type=int, default=8432)
    parser.add_argument("--mem0-pg-dbname", default="postgres")
    parser.add_argument("--mem0-pg-user", default="postgres")
    parser.add_argument("--mem0-pg-password", default="postgres")
    parser.add_argument("--mem0-collection-name", default="memories")

    parser.add_argument("--ever-api-port", type=int, default=1995)
    parser.set_defaults(ever_force_restart=True)
    parser.add_argument("--ever-force-restart", dest="ever_force_restart", action="store_true")
    parser.add_argument("--ever-no-force-restart", dest="ever_force_restart", action="store_false")
    parser.add_argument("--ever-hard-message-limit", dest="ever_boundary_hard_message_limit", type=int, default=10)
    parser.add_argument("--ever-hard-token-limit", dest="ever_boundary_hard_token_limit", type=int, default=4096)
    parser.add_argument("--ever-fallback-history-limit", type=int, default=6)
    parser.add_argument("--ever-fallback-time-gap-sec", type=int, default=3600)
    parser.add_argument("--ever-llm-request-retries", type=int, default=3)
    parser.add_argument("--ever-llm-timeout-sec", type=int, default=45)
    parser.add_argument("--ever-episode-llm-retries", type=int, default=3)
    parser.add_argument("--ever-start-timeout-sec", type=int, default=220)
    parser.add_argument("--ever-wait-episodic-timeout-sec", type=int, default=150)
    parser.add_argument("--ever-post-sleep-sec", type=float, default=0.3)
    parser.add_argument("--ever-milvus-port", type=int, default=29530)
    return parser.parse_args()


def load_root_env_map(path: Path = ROOT_ENV_FILE) -> dict[str, str]:
    return read_env_file(path)


def main() -> int:
    args = parse_args()
    args.output_dir.mkdir(parents=True, exist_ok=True)
    env_map = load_root_env_map()
    result = prepare_and_run(args.input_jsonl, args.output_dir, args, env_map)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
