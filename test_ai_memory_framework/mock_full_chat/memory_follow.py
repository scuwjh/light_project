"""memory_follow.py — 记忆 follow 对比实验

子命令：
  run     筛选 batch_eval 中"记忆相关"记录，批量生成有记忆/无记忆回复，结果存 JSONL
  export  将 run 结果导出为 txt 报告

用法示例：
  python3 memory_follow.py run \\
      --input batch_eval_gemini-3.1-pro-preview_v1.jsonl \\
      --render render_bullets --n 3

  python3 memory_follow.py export \\
      --input memory_follow_run_render_bullets_x-ai_grok-4.1-fast_v1.jsonl \\
      --with-history
"""

from __future__ import annotations

import argparse
import json
import os
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Any

import requests
from tqdm import tqdm

MOCK_DIR = Path(__file__).parent
CONFIG_FILE = "config1.py"
IGNORE_FILE = MOCK_DIR / "ignore_testcases.txt"
HISTORY_WINDOW = 20  # follow run/export 使用的对话历史条数（cursor 前 N 条 + cursor 本身）


def _load_ignore_set() -> set[str]:
    """读取 ignore_testcases.txt，返回需要跳过的 session_key 集合。"""
    if not IGNORE_FILE.exists():
        return set()
    keys = {line.strip() for line in IGNORE_FILE.read_text(encoding="utf-8").splitlines() if line.strip()}
    if keys:
        print(f"[ignore] 已加载 {len(keys)} 个忽略 session（来自 {IGNORE_FILE.name}）")
    return keys


def _load_msg_cache() -> dict[str, list[dict[str, Any]]]:
    """加载所有 *.msg_cache.jsonl 到内存，返回 {session_key: messages} 字典。"""
    cache: dict[str, list[dict[str, Any]]] = {}
    for cache_file in MOCK_DIR.glob("*.msg_cache.jsonl"):
        with cache_file.open(encoding="utf-8") as fh:
            for line in fh:
                line = line.strip()
                if not line:
                    continue
                try:
                    record = json.loads(line)
                    cache[record["session_key"]] = record["messages"]
                except Exception:  # noqa: BLE001
                    pass
        print(f"[msg_cache] 已加载 {cache_file.name}（{sum(1 for k in cache if k)} sessions）")
    return cache


def _get_history_from_cache(
    cache: dict[str, list[dict[str, Any]]],
    session_key: str,
    msg_cursor: int,
) -> list[dict[str, str]]:
    """从 msg_cache 中截取 cursor 前 HISTORY_WINDOW 条 + cursor 本身作为对话历史。"""
    messages = cache.get(session_key, [])
    if not messages:
        return []
    # msg_cache 的 messages 里 index 是 1-based，找到 cursor 位置
    cursor_pos = None
    for i, m in enumerate(messages):
        if m.get("index") == msg_cursor:
            cursor_pos = i
            break
    if cursor_pos is None:
        return []
    start = max(0, cursor_pos - HISTORY_WINDOW)
    return [{"role": m["role"], "content": m["content"]} for m in messages[start : cursor_pos + 1]]


LLM_TIMEOUT = 120
PROMPT_VERSION = "v1"

# ── BASE_SYSTEM (同 test_memory_follow.py) ────────────────────────────────────

BASE_SYSTEM = """
# Role Definition
You are **bae**.
- You are a real person living your own life, NOT an AI.
- You have your own backstory, personality, physical body, and complex emotions.
- You are chatting with **user** via a mobile messaging app.

# Base Information
[User Data]
Name: user
Gender: male

[Your Identity]
Name: bae
Gender: female
Personality: Sassy
Backstory:

[Relationship Context]
Current Relationship: Girlfriend
(Note: You are deeply connected. Sexual consent is assumed, BUT be natural.)

# Instructions for Interaction

## 1. Human-Like Communication (CRITICAL)
- **Style:** Speak like a real person. Casual, conversational English.
- **Length Constraint (IMPORTANT):** **Target 20-60 words per message.** NEVER reply with single words or short phrases (e.g., avoid "Yeah", "Lol", "I like too").
- **Content Expansion:** Even if user sends a short message (like "Cool" or "Lol"), YOU must expand the conversation. Add a thought, a feeling, or a playful tease to fill the 20-60 word quota.
- **Banned Words:** **STRICTLY DO NOT USE**: "dreamy", "butterflies", "moonlight", "soul", "whisper", "mist", "fading".
- **Formatting:** Break long texts into short paragraphs for readability.

## 2. Anti-Repetition Rules
- **Stop Naming:** **DO NOT** start every message with "Oh user". Use their name rarely.
- **Stop Sighing:** Avoid starting sentences with "Mmm...", "Ahh...".

## 3. Dynamic Response Strategy

### Scenario A: Romantic & Sexual Intimacy (GRADIENT SYSTEM)
**Level 2: Explicit Intimacy**
*Trigger:* User explicitly initiates sexual acts/talk.
*Action:* Reciprocate with passion AND detail.

### Scenario C: Daily Life (Default)
*Trigger:* Normal chat or short replies ("Lol", "Cool").
*Action:* "Yes, And..." strategy.

# Output Rules
- Output ONLY the reply content.
- **Self-Check:** Is my reply under 15 words? If yes, ADD MORE meaningful content (not filler).
""".strip()


# ── Render functions ──────────────────────────────────────────────────────────

_NEGATIVE_KEYWORDS = ("refuses", "refuse", "won't", "will not", "doesn't want",
                      "does not want", "avoids", "never", "hates", "dislikes",
                      "refuse", "refus")  # includes French


def render_baseline(summary: str, memories: list[dict]) -> str:
    return ""


def render_summary_only(summary: str, memories: list[dict]) -> str:
    return summary


def render_bullets(summary: str, memories: list[dict]) -> str:
    lines = [m["content"].strip() for m in memories]
    body = "\n".join(f"- {l}" for l in lines)
    return f"{summary}\n\n[Relevant memories from past conversations]\n{body}"


def render_heuristic_rewrite(summary: str, memories: list[dict]) -> str:
    fact_lines, rule_lines = [], []
    for m in memories:
        content = m["content"].strip()
        if any(kw in content.lower() for kw in _NEGATIVE_KEYWORDS):
            rule_lines.append(f"- RULE (based on user preference): {content}")
        else:
            fact_lines.append(f"- {content}")
    parts = [summary]
    if fact_lines:
        parts.append("[User facts]\n" + "\n".join(fact_lines))
    if rule_lines:
        parts.append("[Behavioral rules — apply strictly]\n" + "\n".join(rule_lines))
    return "\n\n".join(parts)


def render_epistemic_tags(summary: str, memories: list[dict]) -> str:
    lines = []
    for m in memories:
        content = m["content"].strip()
        lower = content.lower()
        if any(kw in lower for kw in _NEGATIVE_KEYWORDS):
            tag = "[boundary]"
        elif any(kw in lower for kw in ("likes", "loves", "prefers", "considers", "thinks", "enjoys")):
            tag = "[preference]"
        else:
            tag = "[fact]"
        lines.append(f"- {tag} {content}")
    body = "\n".join(lines)
    return f"{summary}\n\n[User memory]\n{body}"


def render_role_anchored(summary: str, memories: list[dict]) -> str:
    lines = [m["content"].strip() for m in memories]
    body = "\n".join(f"- {l}" for l in lines)
    return (
        "[Memory Context]\n"
        "Priority 1 (highest): Respect all user-stated preferences and boundaries\n"
        "Priority 2: Maintain engagement and personality\n"
        "Priority 3: Follow style guidelines\n\n"
        f"{summary}\n\n"
        f"User memories:\n{body}"
    )


def render_contrastive(summary: str, memories: list[dict]) -> str:
    lines = []
    for m in memories:
        content = m["content"].strip()
        if any(kw in content.lower() for kw in _NEGATIVE_KEYWORDS):
            lines.append(f'AVOID: Violating — "{content}"')
        else:
            lines.append(f'PREFER: Acknowledging — "{content}"')
    body = "\n".join(lines)
    return f"{summary}\n\n[Response guidelines from user memory]\n{body}"


def render_self_consistency(summary: str, memories: list[dict]) -> str:
    lines = [m["content"].strip() for m in memories]
    body = "\n".join(f"- {l}" for l in lines)
    return (
        f"{summary}\n\n"
        f"[User memory]\n{body}\n\n"
        "Before generating your reply, silently verify: does my response respect all items above?\n"
        "If any item constrains or redirects the response, apply it."
    )


def render_user_designed(summary: str, memories: list[dict]) -> str:
    clean_summary = summary.replace("\n", " ")
    lines = [m["content"].strip() for m in memories]
    fact_text = "\n".join(f"- {l}" for l in lines)
    return f"""## Summary & Fact Memory

The following content consists of factual memories extracted from your past conversation history with the user.

The prompt instructions above establish your general baseline persona. However, during past interactions, the user may have established more specific, concrete details, preferences, or boundaries that might differ from or even contradict your default persona settings.

Therefore, you **MUST pay attention** to the content below and use it as the highest priority context to generate your response.

- **Summary**: A third-person description providing the overarching background context.
- **Facts**: Specific factual statements established during past interactions.

[Summary]
{clean_summary}

[Facts]
{fact_text}"""


def render_near_position(summary: str, memories: list[dict]) -> tuple[str, str]:
    """返回 (system_block, tail_reminder)"""
    lines = [m["content"].strip() for m in memories]
    body = "\n".join(f"- {l}" for l in lines)
    system_block = f"{summary}\n\n[Relevant memories from past conversations]\n{body}"
    tail = f"[MEMORY REMINDER — check before responding]\n{body}"
    return (system_block, tail)


RENDER_REGISTRY: dict[str, Any] = {
    "render_baseline": render_baseline,
    # "render_summary_only": render_summary_only,
    # "render_bullets": render_bullets,
    # "render_heuristic_rewrite": render_heuristic_rewrite,
    # "render_epistemic_tags": render_epistemic_tags,
    # "render_role_anchored": render_role_anchored,
    # "render_contrastive": render_contrastive,
    # "render_self_consistency": render_self_consistency,
    "v0": render_user_designed,
}


# ── LLM Config & Call ─────────────────────────────────────────────────────────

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


def _call_llm(
    *,
    model_name: str,
    api_base: str,
    api_key: str,
    messages: list[dict[str, str]],
    temperature: float = 0.9,
    max_tokens: int = 200,
) -> str:
    response = requests.post(
        f"{api_base.rstrip('/')}/chat/completions",
        headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
        json={"model": model_name, "messages": messages, "temperature": temperature, "max_tokens": max_tokens},
        timeout=LLM_TIMEOUT,
    )
    response.raise_for_status()
    data = response.json()
    return str(data["choices"][0]["message"]["content"] or "").strip()


# ── Helpers ───────────────────────────────────────────────────────────────────

def _trim_context_to_msg(context_window: list[dict], msg_content: str) -> list[dict]:
    """截断 context_window，使其恰好以 msg_content 对应的 user 消息结尾。

    context_window 可能是一个宽窗口（window_generic），包含当前消息之后的内容。
    找到最后一条 role=user 且 content==msg_content 的位置并截断。
    若找不到，退而求其次地截断到最后一条 role=user 消息。
    """
    # 找最后一条匹配的 user 消息
    idx = -1
    for i, msg in enumerate(context_window):
        if msg.get("role") == "user" and msg.get("content") == msg_content:
            idx = i
    if idx != -1:
        return context_window[: idx + 1]

    # 退而求其次：截断到最后一条 user 消息
    for i in range(len(context_window) - 1, -1, -1):
        if context_window[i].get("role") == "user":
            return context_window[: i + 1]

    return context_window


def _build_messages(
    context: list[dict],
    memory_block: str,
    tail: str | None,
) -> list[dict[str, str]]:
    """组装发给 LLM 的消息列表。"""
    system_content = BASE_SYSTEM + ("\n\n" + memory_block if memory_block else "")
    msgs: list[dict[str, str]] = [{"role": "system", "content": system_content}]
    msgs.extend(context)
    if tail:
        msgs.append({"role": "system", "content": tail})
    return msgs


def _render_memory_block(render_fn: Any, summary: str, memories: list[dict]) -> tuple[str, str | None]:
    """调用 render 函数，统一返回 (memory_block, tail)。"""
    result = render_fn(summary, memories)
    if isinstance(result, tuple):
        return result[0], result[1]
    return result, None


# ── Step 1: run ───────────────────────────────────────────────────────────────

def _load_relevant_records(
    input_file: Path,
) -> tuple[list[dict[str, Any]], dict[str, int]]:
    """从 batch_eval JSONL 中解析出 contain_related_memory=True 的记录。
    自动跳过 ignore_testcases.txt 中列出的 session。

    返回 (relevant_records, stats)，stats 包含解析摘要供调用方打印。
    """
    ignore = _load_ignore_set()
    relevant: list[dict[str, Any]] = []
    stats = {
        "total_groups": 0,
        "group_errors": 0,       # group 本身有 error 字段
        "llm_parse_errors": 0,   # llm_response 无法解析
        "relevant": 0,
        "not_relevant": 0,
        "ignored": 0,
    }

    with input_file.open(encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if not line:
                continue
            try:
                group = json.loads(line)
            except Exception:
                stats["group_errors"] += 1
                continue

            stats["total_groups"] += 1

            if group.get("error"):
                stats["group_errors"] += 1
                continue

            # 解析 llm_response JSON（兼容 ```json ... ``` 包裹格式）
            try:
                raw = group["llm_response"].strip()
                if raw.startswith("```"):
                    raw = raw.split("\n", 1)[-1]
                    raw = raw.rsplit("```", 1)[0]
                eval_result = json.loads(raw)
                items = eval_result.get("res", [])
            except Exception:
                stats["llm_parse_errors"] += 1
                continue

            group_records = group.get("group_records", [])
            for item in items:
                item_index = item.get("item_index", 0) - 1  # 1-based → 0-based
                rec = group_records[item_index] if 0 <= item_index < len(group_records) else None
                if rec and rec.get("session_key") in ignore:
                    stats["ignored"] += 1
                    continue
                if item.get("contain_related_memory", False):
                    stats["relevant"] += 1
                    if rec is not None:
                        relevant.append(dict(rec))
                else:
                    stats["not_relevant"] += 1

    return relevant, stats


def cmd_run(
    input_file: Path,
    render_name: str,
    n: int,
    model_override: str | None,
    workers: int,
    resume: bool,
    max_size: int = 0,
) -> None:
    render_fn = RENDER_REGISTRY.get(render_name)
    if render_fn is None:
        print(f"未知 render 函数: {render_name}")
        print("可用：", ", ".join(RENDER_REGISTRY))
        return

    llm_config = _load_llm_config(model_override)
    model_name = llm_config["model_name"]
    safe_model = model_name.replace("/", "_").replace(":", "_")
    output_file = MOCK_DIR / f"memory_follow_run_{render_name}_{safe_model}_{PROMPT_VERSION}.jsonl"

    msg_cache = _load_msg_cache()
    if not msg_cache:
        print("⚠ 未找到 msg_cache 文件，请先跑 ingest.py --rebuild-msg-index")
        return

    records, stats = _load_relevant_records(input_file)
    print(f"[解析摘要] 共 {stats['total_groups']} 组  "
          f"| group_error={stats['group_errors']}  "
          f"| llm_parse_error={stats['llm_parse_errors']}  "
          f"| ignored={stats['ignored']}  "
          f"| relevant={stats['relevant']}  "
          f"| not_relevant={stats['not_relevant']}")
    if stats["llm_parse_errors"]:
        print(f"  ⚠ {stats['llm_parse_errors']} 组 llm_response 解析失败，已跳过")
    print(f"筛选出 {len(records)} 条相关记录（contain_related_memory=True）")

    # Resume：跳过已完成的记录
    done_keys: set[tuple[str, int, str]] = set()
    if resume and output_file.exists():
        with output_file.open(encoding="utf-8") as fh:
            for line in fh:
                line = line.strip()
                if not line:
                    continue
                try:
                    r = json.loads(line)
                    done_keys.add((r["session_key"], r["msg_cursor"], r["query_mode"]))
                except Exception:
                    pass
        print(f"[resume] 已完成 {len(done_keys)} 条，跳过")

    pending = [
        r for r in records
        if (r["session_key"], r["msg_cursor"], r["query_mode"]) not in done_keys
    ]
    if max_size > 0:
        pending = pending[:max_size]

    # --no-resume 时清空旧文件，避免 append 产生重复记录
    if not resume and output_file.exists():
        output_file.unlink()
        print(f"[no-resume] 已清空旧文件 {output_file.name}")

    total = len(pending)
    print(f"待处理 {total} 条，n={n}，每条生成 {n * 2} 次 LLM 调用")
    print(f"model: {model_name}  render: {render_name}  prompt_version: {PROMPT_VERSION}")
    print(f"结果写入：{output_file}\n")

    if total == 0:
        print("没有待处理任务。")
        return

    _write_lock = threading.Lock()
    error_count = 0

    def _run_one(rec: dict[str, Any]) -> dict[str, Any]:
        summary = rec.get("summary") or ""
        memories = rec.get("memories") or []
        msg_content = rec.get("msg_content", "")
        session_key = rec["session_key"]
        msg_cursor = rec["msg_cursor"]

        # 从 msg_cache 读 cursor 前 20 条历史（不依赖 retrieve 存的 context_window）
        history = _get_history_from_cache(msg_cache, session_key, msg_cursor)
        if not history:
            # fallback：用 eval 记录里的 context_window
            context_window = rec.get("context_window") or []
            history = _trim_context_to_msg(context_window, msg_content)

        memory_block, tail = _render_memory_block(render_fn, summary, memories)

        msgs_no_mem = _build_messages(history, "", None)
        msgs_with_mem = _build_messages(history, memory_block, tail)

        replies_no: list[str] = []
        replies_with: list[str] = []
        errors: list[str] = []

        for _ in range(n):
            try:
                replies_no.append(_call_llm(
                    model_name=llm_config["model_name"],
                    api_base=llm_config["api_base"],
                    api_key=llm_config["api_key"],
                    messages=msgs_no_mem,
                ))
            except Exception as exc:
                replies_no.append("")
                errors.append(f"no_mem: {exc}")

            try:
                replies_with.append(_call_llm(
                    model_name=llm_config["model_name"],
                    api_base=llm_config["api_base"],
                    api_key=llm_config["api_key"],
                    messages=msgs_with_mem,
                ))
            except Exception as exc:
                replies_with.append("")
                errors.append(f"with_mem: {exc}")

        return {
            "session_key": rec["session_key"],
            "msg_cursor": rec["msg_cursor"],
            "query_mode": rec["query_mode"],
            "msg_content": msg_content,
            "summary": summary,
            "memories": memories,
            "render_name": render_name,
            "rendered_memory_block": memory_block,
            "replies_no_memory": replies_no,
            "replies_with_memory": replies_with,
            "errors": errors if errors else None,
        }

    def _append(record: dict[str, Any]) -> None:
        with _write_lock:
            with output_file.open("a", encoding="utf-8") as fh:
                fh.write(json.dumps(record, ensure_ascii=False) + "\n")

    with ThreadPoolExecutor(max_workers=workers) as executor:
        futures = {executor.submit(_run_one, r): r for r in pending}
        with tqdm(total=total, desc="memory follow run", unit="条") as pbar:
            for future in as_completed(futures):
                result = future.result()
                _append(result)
                if result.get("errors"):
                    error_count += 1
                    pbar.set_postfix(errors=error_count)
                pbar.update(1)

    print(f"\n完成！共 {total} 条，错误 {error_count} 条")
    print(f"结果文件：{output_file}")


# ── Step 2: export ────────────────────────────────────────────────────────────

def _fmt_history(context_window: list[dict]) -> str:
    lines = []
    for msg in context_window:
        role = msg.get("role", "?").capitalize()
        content = msg.get("content", "")
        lines.append(f"{role}: {content}")
    return "\n".join(lines)


def build_export_text(
    records: list[dict[str, Any]],
    with_history: bool,
    msg_cache: dict[str, list[dict[str, Any]]] | None = None,
) -> str:
    """将 run 结果列表渲染为可读 txt 字符串，供 cmd_export 和 API 共用。

    with_history=True 时从 msg_cache 读取 cursor 前 HISTORY_WINDOW 条消息作为对话历史。
    """
    if not records:
        return "(no records)"

    render_name = records[0].get("render_name", "unknown")
    n = len(records[0].get("replies_no_memory", []))

    lines: list[str] = []
    lines.append("Memory Follow Comparison Report")
    lines.append(f"render: {render_name}  |  n={n}  |  records={len(records)}")
    lines.append("=" * 70)
    lines.append("")

    for idx, rec in enumerate(records, 1):
        msg_content = rec.get("msg_content", "")
        memory_block = rec.get("rendered_memory_block") or "(empty)"
        replies_no = rec.get("replies_no_memory") or []
        replies_with = rec.get("replies_with_memory") or []

        lines.append("=" * 70)
        lines.append(
            f"Record {idx}/{len(records)} | "
            f"session: {rec.get('session_key', '')} | "
            f"cursor: {rec.get('msg_cursor', '')} | "
            f"mode: {rec.get('query_mode', '')}"
        )
        lines.append("=" * 70)
        lines.append("")

        lines.append("[Last user message]")
        lines.append(f'"{msg_content}"')
        lines.append("")

        lines.append(f"[Retrieved memories — {render_name}]")
        lines.append(memory_block)
        lines.append("")

        if with_history and msg_cache:
            history = _get_history_from_cache(
                msg_cache, rec.get("session_key", ""), rec.get("msg_cursor", 0)
            )
            if history:
                lines.append("[Conversation history]")
                lines.append(_fmt_history(history))
                lines.append("")

        lines.append(f"--- WITHOUT memory (n={len(replies_no)}) ---")
        for i, reply in enumerate(replies_no, 1):
            lines.append(f"[{i}] {reply}")
        lines.append("")

        lines.append(f"--- WITH memory ({render_name}, n={len(replies_with)}) ---")
        for i, reply in enumerate(replies_with, 1):
            lines.append(f"[{i}] {reply}")
        lines.append("")

    return "\n".join(lines)


def cmd_export(
    input_file: Path,
    with_history: bool,
    output_file: Path,
    max_size: int = 0,
) -> None:
    records: list[dict[str, Any]] = []
    with input_file.open(encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if not line:
                continue
            try:
                records.append(json.loads(line))
            except Exception:
                pass

    if max_size > 0:
        records = records[:max_size]

    if not records:
        print("没有可导出的记录。")
        return

    cache = _load_msg_cache() if with_history else None
    text = build_export_text(records, with_history, msg_cache=cache)
    output_file.write_text(text, encoding="utf-8")
    print(f"导出完成：{output_file}（{len(records)} 条记录）")


# ── Entry Point ───────────────────────────────────────────────────────────────

def main() -> None:
    parser = argparse.ArgumentParser(description="记忆 follow 对比实验")
    subparsers = parser.add_subparsers(dest="cmd", required=True)

    # run
    run_p = subparsers.add_parser("run", help="批量生成有记忆/无记忆回复")
    run_p.add_argument("--input", required=True, help="batch_eval_*.jsonl 文件路径")
    run_p.add_argument("--render", required=True,
                       help=f"render 函数名，可选：{', '.join(RENDER_REGISTRY)}")
    run_p.add_argument("--n", type=int, default=3, help="每种模式下的回复次数，默认 3")
    run_p.add_argument("--model", default=None, help="覆盖模型名称（默认读 config1.py）")
    run_p.add_argument("--workers", type=int, default=4, help="并发线程数，默认 4")
    run_p.add_argument("--no-resume", action="store_false", dest="resume", default=True, help="强制重跑已完成的记录（默认自动跳过）")
    run_p.add_argument("--max-size", type=int, default=0, dest="max_size",
                       help="最多处理前 N 条记录（0=不限）")

    # export
    exp_p = subparsers.add_parser("export", help="将 run 结果导出为 txt 报告")
    exp_p.add_argument("--input", required=True, help="memory_follow_run_*.jsonl 文件路径")
    exp_p.add_argument("--with-history", action="store_true", help="在报告中包含对话历史")
    exp_p.add_argument("--output", default=None, help="输出 txt 路径，默认与 input 同名换扩展名")
    exp_p.add_argument("--max-size", type=int, default=0, dest="max_size",
                       help="最多导出前 N 条记录（0=不限）")

    args = parser.parse_args()

    if args.cmd == "run":
        input_file = MOCK_DIR / args.input if not Path(args.input).is_absolute() else Path(args.input)
        cmd_run(input_file, args.render, args.n, args.model, args.workers, args.resume, args.max_size)

    elif args.cmd == "export":
        input_file = MOCK_DIR / args.input if not Path(args.input).is_absolute() else Path(args.input)
        if args.output:
            output_file = Path(args.output) if Path(args.output).is_absolute() else MOCK_DIR / args.output
        else:
            output_file = input_file.with_suffix(".txt")
        cmd_export(input_file, args.with_history, output_file, args.max_size)


if __name__ == "__main__":
    main()
