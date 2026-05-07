"""pipeline.py — mock_full_chat 批处理流水线统一入口

完整流水线：
  retrieve  →  eval  →  follow run  →  follow export

各步产物：
  retrieve               → batch_retrieve_results.jsonl
  eval batch             → batch_eval_{model}_{version}.jsonl
  follow run             → memory_follow_run_{render}_{model}_{version}.jsonl
  follow export          → memory_follow_run_...txt

用法示例：
  python pipeline.py retrieve --max-size 5
  python pipeline.py eval batch --model gemini-... --max-size 5
  python pipeline.py eval preview -n 10
  python pipeline.py follow run --input batch_eval_xxx.jsonl --render v0 --n 3
  python pipeline.py follow export --input memory_follow_run_xxx.jsonl --with-history
"""

from __future__ import annotations

import sys
from pathlib import Path

# 允许直接 import 同目录模块
MOCK_DIR = Path(__file__).parent
if str(MOCK_DIR) not in sys.path:
    sys.path.insert(0, str(MOCK_DIR))

import argparse
import batch_retrieve
import prompts_debug
import memory_follow


def main() -> None:
    parser = argparse.ArgumentParser(
        prog="pipeline",
        description="mock_full_chat 批处理流水线",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
流水线顺序：
  1. retrieve   批量检索所有 session 的 user 消息
                → batch_retrieve_results.jsonl
  2. eval       LLM 评估检索结果是否与对话相关
                preview  随机抽样预览 prompt
                batch    → batch_eval_{model}_{version}.jsonl
  3. follow     生成有记忆 vs 无记忆的回复对比
                run      → memory_follow_run_{render}_{model}_{version}.jsonl
                export   → .txt 报告（可直接给 AI 分析）
""",
    )
    sub = parser.add_subparsers(dest="stage", required=True)

    # ── retrieve ──────────────────────────────────────────────────────────────
    ret_p = sub.add_parser(
        "retrieve",
        help="批量检索所有 session 的 user 消息 → batch_retrieve_results.jsonl",
    )
    ret_p.add_argument("--modes", nargs="+",
                       default=["single"],
                       choices=["single", "prefixed", "window_generic", "window_named"],
                       help="检索模式（可多选），默认 single")
    ret_p.add_argument("--workers", type=int, default=4, help="并发线程数，默认 4")
    ret_p.add_argument("--no-resume", action="store_false", dest="resume", default=True,
                       help="强制重跑已完成的检索点（默认自动跳过）")
    ret_p.add_argument("--limit", type=int, default=0,
                       help="每个 session 最多处理前 N 个 user 消息（0=不限）")
    ret_p.add_argument("--max-size", type=int, default=0, dest="max_size",
                       help="最多处理前 N 个 session（0=不限）")

    # ── eval ─────────────────────────────────────────────────────────────────
    eval_p = sub.add_parser(
        "eval",
        help="LLM 评估检索结果 → batch_eval_{model}_{version}.jsonl",
    )
    eval_sub = eval_p.add_subparsers(dest="eval_cmd", required=True)

    eval_preview = eval_sub.add_parser("preview", help="随机抽样，写到 /tmp/prompt_debug.txt")
    eval_preview.add_argument("-n", type=int, default=10, help="抽样条数，默认 10")

    eval_batch = eval_sub.add_parser("batch", help="批量跑 LLM 评估")
    eval_batch.add_argument("--model", default=None, help="覆盖模型名称（默认读 config1.py）")
    eval_batch.add_argument("--workers", type=int, default=4, help="并发线程数，默认 4")
    eval_batch.add_argument("--max-size", type=int, default=0, dest="max_size",
                            help="最多处理前 N 组（0=不限）")
    eval_batch.add_argument("--no-resume", action="store_false", dest="resume", default=True,
                            help="强制重跑已完成的组（默认自动跳过）")

    # ── follow ────────────────────────────────────────────────────────────────
    follow_p = sub.add_parser(
        "follow",
        help="生成有/无记忆对比回复 → memory_follow_run_*.jsonl / .txt",
    )
    follow_sub = follow_p.add_subparsers(dest="follow_cmd", required=True)

    follow_run = follow_sub.add_parser("run", help="批量生成有记忆/无记忆回复")
    follow_run.add_argument("--input", required=True, help="batch_eval_*.jsonl 文件路径")
    follow_run.add_argument("--render", required=True,
                            help=f"render 函数名，可选：{', '.join(memory_follow.RENDER_REGISTRY)}")
    follow_run.add_argument("--n", type=int, default=3, help="每种模式下的回复次数，默认 3")
    follow_run.add_argument("--model", default=None, help="覆盖模型名称（默认读 config1.py）")
    follow_run.add_argument("--workers", type=int, default=4, help="并发线程数，默认 4")
    follow_run.add_argument("--no-resume", action="store_false", dest="resume", default=True,
                            help="强制重跑已完成的记录（默认自动跳过）")
    follow_run.add_argument("--max-size", type=int, default=0, dest="max_size",
                            help="最多处理前 N 条记录（0=不限）")

    follow_exp = follow_sub.add_parser("export", help="将 run 结果导出为 txt 报告")
    follow_exp.add_argument("--input", required=True, help="memory_follow_run_*.jsonl 文件路径")
    follow_exp.add_argument("--with-history", action="store_true", help="在报告中包含对话历史")
    follow_exp.add_argument("--output", default=None, help="输出 txt 路径，默认与 input 同名换扩展名")
    follow_exp.add_argument("--max-size", type=int, default=0, dest="max_size",
                            help="最多导出前 N 条记录（0=不限）")

    # ── dispatch ──────────────────────────────────────────────────────────────
    args = parser.parse_args()

    if args.stage == "retrieve":
        batch_retrieve.run(
            modes=args.modes,
            workers=args.workers,
            resume=args.resume,
            limit=args.limit,
            max_size=args.max_size,
        )

    elif args.stage == "eval":
        if args.eval_cmd == "preview":
            prompts_debug.cmd_preview(args.n)
        else:
            prompts_debug.cmd_batch(
                model_override=args.model,
                workers=args.workers,
                max_size=args.max_size,
                resume=args.resume,
            )

    elif args.stage == "follow":
        if args.follow_cmd == "run":
            input_file = MOCK_DIR / args.input if not Path(args.input).is_absolute() else Path(args.input)
            memory_follow.cmd_run(input_file, args.render, args.n, args.model,
                                  args.workers, args.resume, args.max_size)
        else:
            input_file = MOCK_DIR / args.input if not Path(args.input).is_absolute() else Path(args.input)
            output_file = (
                Path(args.output) if args.output and Path(args.output).is_absolute()
                else MOCK_DIR / args.output if args.output
                else input_file.with_suffix(".txt")
            )
            memory_follow.cmd_export(input_file, args.with_history, output_file, args.max_size)


if __name__ == "__main__":
    main()
