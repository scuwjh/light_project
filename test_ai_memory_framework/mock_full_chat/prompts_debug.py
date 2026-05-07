from __future__ import annotations

import argparse
import json
import os
import random
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Any

import requests
from tqdm import tqdm

# ── Paths ──────────────────────────────────────────────────────────────────────
MOCK_DIR = Path(__file__).parent
INPUT_FILE = MOCK_DIR / "batch_retrieve_results.jsonl"
CONFIG_FILE = "config1.py"
IGNORE_FILE = MOCK_DIR / "ignore_testcases.txt"


def _load_ignore_set() -> set[str]:
    """读取 ignore_testcases.txt，返回需要跳过的 session_key 集合。"""
    if not IGNORE_FILE.exists():
        return set()
    keys = {line.strip() for line in IGNORE_FILE.read_text(encoding="utf-8").splitlines() if line.strip()}
    if keys:
        print(f"[ignore] 已加载 {len(keys)} 个忽略 session（来自 {IGNORE_FILE.name}）")
    return keys

# ── Constants ──────────────────────────────────────────────────────────────────
GROUP_SIZE = 10
LLM_TIMEOUT = 120

# Bump this when you edit the templates below; shows up in output filename.
PROMPT_VERSION = "v1"

# ── Templates ──────────────────────────────────────────────────────────────────

detect_valid_memory_template = """
我正在评估记忆检索系统的检索效果，
你需要帮我评估, 当前检索出来的内容中是否可能会跟上下文有强相关联性，并且会对后续的回复有影响。

为了让你更好的了解全貌，我会给你10个一组的结果，你需要帮我以10个一组进行评估。

{group_prompt}

输出格式:
{{
    "res": [
        {{"item_index": int, "contain_related_memory": bool, "reason": str}}
        ...
    ]
}}
"""

group_item_prompt_template = """
## context
{}

## retrieve summary and fact
### summary
{}

## fact
{}
"""


# ── Data Loading ───────────────────────────────────────────────────────────────

def _load_records() -> list[dict[str, Any]]:
    """Load records from INPUT_FILE, keeping only those with memory_count > 0.
    自动跳过 ignore_testcases.txt 中列出的 session。
    """
    ignore = _load_ignore_set()
    records: list[dict[str, Any]] = []
    ignored_count = 0
    if not INPUT_FILE.exists():
        return records
    with INPUT_FILE.open(encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if not line:
                continue
            try:
                r = json.loads(line)
                if r.get("session_key") in ignore:
                    ignored_count += 1
                    continue
                if r.get("memory_count", 0) > 0:
                    records.append(r)
            except Exception:  # noqa: BLE001
                pass
    if ignored_count:
        print(f"[ignore] 跳过 {ignored_count} 条记录（session 在忽略列表中）")
    return records


# ── Formatting ─────────────────────────────────────────────────────────────────

def _format_memories(memories: list[dict[str, Any]]) -> str:
    if not memories:
        return "(none)"
    lines = [
        f"- {m.get('content', '')} (score={m.get('score', 0):.3f})"
        for m in memories
    ]
    return "\n".join(lines)


def _format_group_item(record: dict[str, Any]) -> str:
    context = record.get("query", "")
    summary = record.get("summary") or "(none)"
    fact = _format_memories(record.get("memories", []))
    return group_item_prompt_template.format(context, summary, fact)


def _assemble_prompt(records: list[dict[str, Any]]) -> str:
    sections = [
        f"### Item {i + 1}\n{_format_group_item(r)}"
        for i, r in enumerate(records)
    ]
    group_prompt = "\n\n---\n\n".join(sections)
    return detect_valid_memory_template.format(group_prompt=group_prompt)


# ── Mode 1: Preview ────────────────────────────────────────────────────────────

def cmd_preview(n: int) -> None:
    """Randomly sample N records, assemble prompt, write to /tmp/prompt_debug.txt."""
    records = _load_records()
    if not records:
        print(f"No records with memories found in {INPUT_FILE}")
        return

    sample = random.sample(records, min(n, len(records)))
    prompt = _assemble_prompt(sample)

    out_path = Path("/tmp/prompt_debug.txt")
    out_path.write_text(prompt, encoding="utf-8")
    print(f"Sampled {len(sample)}/{len(records)} records → {out_path}")


# ── LLM Config & Call ──────────────────────────────────────────────────────────

def _load_llm_config(model_override: str | None) -> dict[str, Any]:
    config_path = MOCK_DIR / CONFIG_FILE
    config_vars: dict[str, Any] = {}
    exec(config_path.read_text(encoding="utf-8"), config_vars)  # noqa: S102
    model_name = model_override or str(config_vars["model_name"])
    api_key_env = str(config_vars["model_api_key_env_name"])
    api_key = os.environ.get(api_key_env, "")
    api_base = str(config_vars.get("model_api_base") or "")
    if not api_base:
        raise RuntimeError("model_api_base is not set in config file")
    return {"model_name": model_name, "api_key": api_key, "api_base": api_base}


def _call_llm(*, model_name: str, api_base: str, api_key: str, prompt: str) -> str:
    messages = [{"role": "user", "content": prompt}]
    t0 = time.perf_counter()
    response = requests.post(
        f"{api_base.rstrip('/')}/chat/completions",
        headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
        json={"model": model_name, "messages": messages},
        timeout=LLM_TIMEOUT,
    )
    response.raise_for_status()
    data = response.json()
    _ = round((time.perf_counter() - t0) * 1000, 1)  # duration_ms available if needed
    return str(data["choices"][0]["message"]["content"] or "")


# ── Mode 2: Batch ──────────────────────────────────────────────────────────────

def _record_key_fields(r: dict[str, Any]) -> dict[str, Any]:
    return {
        "session_key": r["session_key"],
        "msg_cursor": r["msg_cursor"],
        "query_mode": r["query_mode"],
        "msg_content": r.get("msg_content", ""),
        "query": r.get("query", ""),
        "memory_count": r.get("memory_count", 0),
        "memories": r.get("memories", []),
        "summary": r.get("summary"),
    }


def cmd_batch(
    model_override: str | None,
    workers: int,
    max_size: int,
    resume: bool,
) -> None:
    llm_config = _load_llm_config(model_override)
    model_name = llm_config["model_name"]

    safe_model = model_name.replace("/", "_").replace(":", "_")
    output_file = MOCK_DIR / f"batch_eval_{safe_model}_{PROMPT_VERSION}.jsonl"

    records = _load_records()
    groups = [records[i : i + GROUP_SIZE] for i in range(0, len(records), GROUP_SIZE)]

    if max_size > 0:
        groups = groups[:max_size]

    # Resume: 记录已完成组中所有记录的 key，而非只看第一条。
    # 这样当新记录被追加到文件末尾、混入旧组时，含新记录的组仍会被重跑。
    done_record_keys: set[tuple[str, int, str]] = set()
    if resume and output_file.exists():
        with output_file.open(encoding="utf-8") as fh:
            for line in fh:
                line = line.strip()
                if not line:
                    continue
                try:
                    r = json.loads(line)
                    for rec in r["group_records"]:
                        done_record_keys.add((rec["session_key"], rec["msg_cursor"], rec["query_mode"]))
                except Exception:  # noqa: BLE001
                    pass
        print(f"[resume] 已完成记录 {len(done_record_keys)} 条，跳过全部已处理的组")

    def _group_done(g: list) -> bool:
        return all(
            (rec["session_key"], rec["msg_cursor"], rec["query_mode"]) in done_record_keys
            for rec in g
        )

    pending = [g for g in groups if not _group_done(g)]

    total = len(pending)
    print(f"共 {total} 组（每组 ≤{GROUP_SIZE} 条），workers={workers}")
    print(f"model: {model_name}  prompt_version: {PROMPT_VERSION}")
    print(f"结果写入：{output_file}\n")

    if total == 0:
        print("没有待处理任务。")
        return

    _write_lock = threading.Lock()
    error_count = 0

    def _run_group(group: list[dict[str, Any]]) -> dict[str, Any]:
        prompt = _assemble_prompt(group)
        llm_response = ""
        error: str | None = None
        try:
            llm_response = _call_llm(
                model_name=llm_config["model_name"],
                api_base=llm_config["api_base"],
                api_key=llm_config["api_key"],
                prompt=prompt,
            )
        except Exception as exc:  # noqa: BLE001
            error = str(exc)
        return {
            "group_records": [_record_key_fields(r) for r in group],
            "llm_response": llm_response,
            "error": error,
        }

    def _append(record: dict[str, Any]) -> None:
        with _write_lock:
            with output_file.open("a", encoding="utf-8") as fh:
                fh.write(json.dumps(record, ensure_ascii=False) + "\n")

    with ThreadPoolExecutor(max_workers=workers) as executor:
        futures = {executor.submit(_run_group, g): g for g in pending}
        with tqdm(total=total, desc="batch eval", unit="组") as pbar:
            for future in as_completed(futures):
                result = future.result()
                _append(result)
                if result.get("error"):
                    error_count += 1
                    pbar.set_postfix(errors=error_count)
                pbar.update(1)

    print(f"\n✅ 完成！共 {total} 组，错误 {error_count} 组")
    print(f"结果文件：{output_file}")


# ── Entry Point ────────────────────────────────────────────────────────────────

def main() -> None:
    parser = argparse.ArgumentParser(description="检索结果 prompt 调试工具")
    subparsers = parser.add_subparsers(dest="cmd", required=True)

    # preview
    preview_p = subparsers.add_parser("preview", help="随机抽样，写到 /tmp/prompt_debug.txt")
    preview_p.add_argument("-n", type=int, default=10, help="抽样条数，默认 10")

    # batch
    batch_p = subparsers.add_parser("batch", help="批量跑 LLM 评估")
    batch_p.add_argument("--model", type=str, default=None, dest="model",
                         help="覆盖模型名称（默认读 config1.py）")
    batch_p.add_argument("--workers", type=int, default=4,
                         help="并发线程数，默认 4")
    batch_p.add_argument("--max-size", type=int, default=0, dest="max_size",
                         help="最多处理前 N 组（0=不限）")
    batch_p.add_argument("--no-resume", action="store_false", dest="resume", default=True,
                         help="强制重跑已完成的组（默认自动跳过）")

    args = parser.parse_args()

    if args.cmd == "preview":
        cmd_preview(args.n)
    elif args.cmd == "batch":
        cmd_batch(args.model, args.workers, args.max_size, args.resume)


if __name__ == "__main__":
    main()
