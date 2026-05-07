#!/usr/bin/env python3
from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.data_prep.build_dataset import build_dataset_bundle
from src.experiment_protocol.io import write_json


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="构建 conversation split 协议文件")
    parser.add_argument("input_jsonl", type=Path, help="原始 JSONL 文件")
    parser.add_argument("--output-dir", type=Path, required=True, help="输出目录")
    parser.add_argument("--seed", type=int, default=7)
    parser.add_argument("--query-ratio", type=float, default=0.3)
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    bundle = build_dataset_bundle(args.input_jsonl, seed=args.seed, query_ratio=args.query_ratio)
    write_json(args.output_dir / "dataset_manifest.json", bundle["dataset_manifest"])
    write_json(args.output_dir / "conversation_splits.json", bundle["conversation_splits"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
