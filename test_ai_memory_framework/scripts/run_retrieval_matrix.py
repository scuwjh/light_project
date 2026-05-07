#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.retrieval_strategies import (  # noqa: E402
    AssistantTurnProbeStrategy,
    ContextPlusQueryStrategy,
    RawUserTurnStrategy,
)
from src.runners.retrieval_runner import run_retrieval_matrix  # noqa: E402


def build_sample_conversation_splits(
    source_path: Path,
    output_path: Path,
    conversation_limit: int | None,
    query_limit: int | None,
) -> Path:
    payload = json.loads(source_path.read_text(encoding="utf-8"))
    conversations = payload.get("conversations", [])
    if conversation_limit is not None and conversation_limit > 0:
        conversations = conversations[:conversation_limit]
    sampled = []
    for conversation in conversations:
        cloned = dict(conversation)
        if query_limit is not None and query_limit > 0:
            cloned["query_turns"] = list((conversation.get("query_turns") or [])[:query_limit])
        sampled.append(cloned)
    payload["conversations"] = sampled
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return output_path


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="运行统一的 retrieval 矩阵")
    parser.add_argument("--conversation-splits", type=Path, required=True, help="conversation_splits.json 路径")
    parser.add_argument("--write-runs-dir", type=Path, required=True, help="write_runs 目录")
    parser.add_argument("--output-dir", type=Path, required=True, help="输出目录")
    parser.add_argument("--limit", type=int, default=5, help="每次检索返回条数")
    parser.add_argument("--conversation-limit", type=int, default=0, help="只取前 N 条会话做 smoke run")
    parser.add_argument("--query-limit", type=int, default=0, help="每条会话只取前 N 个 query")
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    args.output_dir.mkdir(parents=True, exist_ok=True)
    conversation_splits_path = args.conversation_splits
    if args.conversation_limit > 0 or args.query_limit > 0:
        conversation_splits_path = build_sample_conversation_splits(
            source_path=args.conversation_splits,
            output_path=args.output_dir / "sample_conversation_splits.json",
            conversation_limit=args.conversation_limit or None,
            query_limit=args.query_limit or None,
        )
    result = run_retrieval_matrix(
        conversation_splits_path=conversation_splits_path,
        write_runs_dir=args.write_runs_dir,
        output_dir=args.output_dir,
        strategies=[
            RawUserTurnStrategy(),
            ContextPlusQueryStrategy(),
            AssistantTurnProbeStrategy(),
        ],
        limit=args.limit,
    )
    result["conversation_splits_path"] = str(conversation_splits_path)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
