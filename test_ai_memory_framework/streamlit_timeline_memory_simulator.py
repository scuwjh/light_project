from __future__ import annotations

import json
import random
import re
from pathlib import Path
from typing import Any

import streamlit as st


DEFAULT_OUTPUT_DIR = Path("outputs/debug")


def load_json(path: Path) -> dict[str, Any]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    return payload if isinstance(payload, dict) else {}


def load_jsonl(path: Path) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    if not path.exists():
        return rows
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line:
            continue
        payload = json.loads(line)
        if isinstance(payload, dict):
            rows.append(payload)
    return rows


def build_snapshot(path: Path) -> str:
    if not path.exists():
        return "missing"
    stat = path.stat()
    return f"{stat.st_mtime_ns}:{stat.st_size}"


def build_directory_snapshot(path: Path) -> str:
    if not path.exists():
        return "missing"
    parts = []
    for item in sorted(path.glob("timeline_memory_simulator__*__summary.json")):
        stat = item.stat()
        parts.append(f"{item.name}:{stat.st_mtime_ns}:{stat.st_size}")
    return "|".join(parts)


@st.cache_data(show_spinner=False)
def discover_summary_files(summary_dir: str, snapshot: str) -> list[dict[str, Any]]:
    del snapshot
    rows: list[dict[str, Any]] = []
    for path in sorted(Path(summary_dir).glob("timeline_memory_simulator__*__summary.json"), reverse=True):
        payload = load_json(path)
        payload["_path"] = path.as_posix()
        payload["_file_name"] = path.name
        rows.append(payload)
    rows.sort(key=lambda item: str(item.get("generated_at", "")), reverse=True)
    return rows


@st.cache_data(show_spinner=False)
def cached_load_json(path: str, snapshot: str) -> dict[str, Any]:
    del snapshot
    return load_json(Path(path))


@st.cache_data(show_spinner=False)
def cached_load_jsonl(path: str, snapshot: str) -> list[dict[str, Any]]:
    del snapshot
    return load_jsonl(Path(path))


def format_threshold_label(summary: dict[str, Any]) -> str:
    generated_at = str(summary.get("generated_at", "")).replace("T", " ").replace("+00:00", "Z")
    source_run_token = str(summary.get("source_run_token", "")).strip()
    thresholds = ",".join(str(item) for item in summary.get("thresholds", []))
    return f"{generated_at} | {source_run_token} | threshold={thresholds}"


def format_cost(value: Any) -> str:
    return f"{float(value or 0.0):.6f}"


def count_words(text: str) -> int:
    normalized = str(text).strip()
    if not normalized:
        return 0
    tokens = re.findall(r"[\u4e00-\u9fff]|[A-Za-z0-9_]+(?:[-'][A-Za-z0-9_]+)*", normalized)
    return len(tokens)


def render_usage_metric_row(label: str, row: dict[str, Any]) -> None:
    cols = st.columns(4)
    cols[0].metric(f"{label} prompt", f"{int(row.get('prompt_tokens', 0)):,}")
    cols[1].metric(f"{label} completion", f"{int(row.get('completion_tokens', 0)):,}")
    cols[2].metric(f"{label} total", f"{int(row.get('total_tokens', 0)):,}")
    cols[3].metric(f"{label} 估算成本", format_cost(row.get("estimated_cost", 0.0)))


def build_trigger_labels(
    *,
    detail_rows: list[dict[str, Any]],
    conversation_id: str,
) -> dict[int, list[str]]:
    trigger_map: dict[int, list[str]] = {}
    for row in detail_rows:
        if str(row.get("conversation_id", "")).strip() != conversation_id:
            continue
        trigger_round_index = int(row.get("trigger_round_index", 0) or 0)
        if trigger_round_index <= 0:
            continue
        trigger_map.setdefault(trigger_round_index, []).append(
            f"threshold={int(row.get('threshold', 0) or 0)} -> timeline #{int(row.get('timeline_index', 0) or 0)}"
        )
    return trigger_map


def render_source_rounds(
    *,
    rows: list[dict[str, Any]],
    trigger_labels: dict[int, list[str]],
) -> None:
    if not rows:
        st.info("没有找到这个 conversation 的 source rounds。")
        return

    for row in rows:
        round_index = int(row.get("round_index", 0) or 0)
        facts = [str(item).strip() for item in row.get("facts", []) if str(item).strip()]
        usage = row.get("usage") if isinstance(row.get("usage"), dict) else {}
        label_parts = [
            f"Round {round_index}",
            f"facts={len(facts)}",
            f"tokens={int(usage.get('total_tokens', 0) or 0)}",
            f"cost={format_cost(usage.get('cost', 0.0))}",
        ]
        with st.expander(" | ".join(label_parts), expanded=False):
            tags = trigger_labels.get(round_index, [])
            if tags:
                st.caption("本轮触发 timeline: " + " ; ".join(tags))

            usage_cols = st.columns(4)
            usage_cols[0].metric("prompt tokens", f"{int(usage.get('prompt_tokens', 0) or 0):,}")
            usage_cols[1].metric("completion tokens", f"{int(usage.get('completion_tokens', 0) or 0):,}")
            usage_cols[2].metric("total tokens", f"{int(usage.get('total_tokens', 0) or 0):,}")
            usage_cols[3].metric("cost", format_cost(usage.get("cost", 0.0)))

            st.markdown("**输入对话**")
            st.code(str(row.get("input_text", "")).strip() or "(empty)", language="markdown")

            st.markdown("**抽取到的 Facts**")
            if facts:
                for fact in facts:
                    st.markdown(f"- {fact}")
            else:
                st.caption("这一轮没有抽到 fact。")


def render_threshold_summary_cards(rows: list[dict[str, Any]]) -> None:
    if not rows:
        st.info("当前 threshold 过滤下没有汇总数据。")
        return

    columns = st.columns(len(rows))
    for index, row in enumerate(rows):
        container = columns[index]
        threshold = int(row.get("threshold", 0) or 0)
        container.markdown(f"**threshold = {threshold}**")
        metric_cols = container.columns(2)
        metric_cols[0].metric("timeline 次数", f"{int(row.get('scheduled_timeline_call_count', 0)):,}")
        metric_cols[1].metric("error 数", f"{int(row.get('error_count', 0)):,}")
        metric_cols = container.columns(3)
        metric_cols[0].metric("timeline tokens", f"{int(row.get('timeline_total_tokens', 0)):,}")
        metric_cols[1].metric("每用户 timeline 数", f"{(float(row.get('success_timeline_call_count', 0) or 0) / max(int(row.get('conversation_count', 1) or 1), 1)):.2f}")
        metric_cols[2].metric("combined tokens", f"{int(row.get('combined_total_tokens', 0)):,}")
        container.metric("combined 估算成本", format_cost(row.get("combined_estimated_cost", 0.0)))
        container.caption(
            " | ".join(
                [
                    f"consumed_facts={int(row.get('scheduled_consumed_fact_count', 0))}",
                    f"leftover={int(row.get('leftover_fact_count', 0))}",
                ]
            )
        )


def render_conversation_threshold_cards(rows: list[dict[str, Any]]) -> None:
    if not rows:
        st.info("当前 conversation 在所选 threshold 下没有统计。")
        return

    columns = st.columns(len(rows))
    for index, row in enumerate(rows):
        container = columns[index]
        threshold = int(row.get("threshold", 0) or 0)
        container.markdown(f"**threshold = {threshold}**")
        metric_cols = container.columns(2)
        metric_cols[0].metric("timeline 次数", f"{int(row.get('timeline_call_count', 0)):,}")
        metric_cols[1].metric("leftover facts", f"{int(row.get('leftover_fact_count', 0)):,}")
        metric_cols = container.columns(2)
        metric_cols[0].metric("combined tokens", f"{int(row.get('combined_total_tokens', 0)):,}")
        metric_cols[1].metric("combined 估算成本", format_cost(row.get("combined_estimated_cost", 0.0)))


def render_timeline_event(row: dict[str, Any]) -> None:
    error = str(row.get("error", "")).strip()
    if error:
        st.error(error)

    st.markdown("**Summary**")
    st.write(str(row.get("summary_text", "")).strip() or "(empty)")


def build_experiment_baseline(
    *,
    summary_payload: dict[str, Any],
    source_rows: list[dict[str, Any]],
    threshold: int,
) -> dict[str, Any]:
    conversation_ids = sorted({str(row.get("conversation_id", "")).strip() for row in source_rows if str(row.get("conversation_id", "")).strip()})
    conversation_count = len(conversation_ids)
    total_message_count = 0
    user_message_count = 0
    assistant_message_count = 0
    user_word_count = 0
    assistant_word_count = 0
    total_fact_count = 0

    for row in source_rows:
        total_fact_count += len([item for item in row.get("facts", []) if str(item).strip()])
        messages = row.get("messages")
        if not isinstance(messages, list):
            continue
        for message in messages:
            if not isinstance(message, dict):
                continue
            role = str(message.get("role", "")).strip().lower()
            content = str(message.get("content", "")).strip()
            total_message_count += 1
            word_count = count_words(content)
            if role == "user":
                user_message_count += 1
                user_word_count += word_count
            elif role == "assistant":
                assistant_message_count += 1
                assistant_word_count += word_count

    threshold_row = next(
        (row for row in summary_payload.get("threshold_stats", []) if int(row.get("threshold", 0) or 0) == int(threshold)),
        None,
    )
    if threshold_row is None:
        return {}

    timeline_count = int(threshold_row.get("success_timeline_call_count", 0) or 0)
    consumed_fact_count = int(threshold_row.get("scheduled_consumed_fact_count", 0) or 0)
    total_word_count = user_word_count + assistant_word_count
    avg_messages_per_user = total_message_count / conversation_count if conversation_count else 0.0
    avg_facts_per_user = total_fact_count / conversation_count if conversation_count else 0.0
    avg_timeline_per_user = timeline_count / conversation_count if conversation_count else 0.0
    avg_user_words_per_message = user_word_count / user_message_count if user_message_count else 0.0
    avg_assistant_words_per_message = assistant_word_count / assistant_message_count if assistant_message_count else 0.0
    user_message_ratio = user_message_count / total_message_count if total_message_count else 0.5
    assistant_message_ratio = assistant_message_count / total_message_count if total_message_count else 0.5
    avg_facts_per_timeline = consumed_fact_count / timeline_count if timeline_count else 0.0

    return {
        "threshold": threshold,
        "conversation_count": conversation_count,
        "total_message_count": total_message_count,
        "total_fact_count": total_fact_count,
        "user_message_count": user_message_count,
        "assistant_message_count": assistant_message_count,
        "user_word_count": user_word_count,
        "assistant_word_count": assistant_word_count,
        "total_word_count": total_word_count,
        "avg_messages_per_user": avg_messages_per_user,
        "avg_facts_per_user": avg_facts_per_user,
        "avg_timeline_per_user": avg_timeline_per_user,
        "avg_user_words_per_message": avg_user_words_per_message,
        "avg_assistant_words_per_message": avg_assistant_words_per_message,
        "user_message_ratio": user_message_ratio,
        "assistant_message_ratio": assistant_message_ratio,
        "avg_facts_per_timeline": avg_facts_per_timeline,
        "base_prompt_tokens": int(threshold_row.get("base_prompt_tokens", 0) or 0),
        "base_completion_tokens": int(threshold_row.get("base_completion_tokens", 0) or 0),
        "base_total_tokens": int(threshold_row.get("base_total_tokens", 0) or 0),
        "base_estimated_cost": float(threshold_row.get("base_estimated_cost", 0.0) or 0.0),
        "timeline_prompt_tokens": int(threshold_row.get("timeline_prompt_tokens", 0) or 0),
        "timeline_completion_tokens": int(threshold_row.get("timeline_completion_tokens", 0) or 0),
        "timeline_total_tokens": int(threshold_row.get("timeline_total_tokens", 0) or 0),
        "timeline_estimated_cost": float(threshold_row.get("timeline_estimated_cost", 0.0) or 0.0),
        "combined_prompt_tokens": int(threshold_row.get("combined_prompt_tokens", 0) or 0),
        "combined_completion_tokens": int(threshold_row.get("combined_completion_tokens", 0) or 0),
        "combined_total_tokens": int(threshold_row.get("combined_total_tokens", 0) or 0),
        "combined_estimated_cost": float(threshold_row.get("combined_estimated_cost", 0.0) or 0.0),
        "combined_estimated_cost_per_user": (
            float(threshold_row.get("combined_estimated_cost", 0.0) or 0.0) / conversation_count
            if conversation_count
            else 0.0
        ),
        "timeline_count": timeline_count,
    }


def build_capacity_estimate(
    *,
    baseline: dict[str, Any],
    target_user_count: int,
    target_avg_messages_per_user: float,
    target_avg_user_words_per_message: float,
    target_avg_assistant_words_per_message: float,
) -> dict[str, Any]:
    total_target_messages = target_user_count * target_avg_messages_per_user
    estimated_user_messages = total_target_messages * float(baseline.get("user_message_ratio", 0.5) or 0.5)
    estimated_assistant_messages = total_target_messages * float(baseline.get("assistant_message_ratio", 0.5) or 0.5)
    estimated_user_words = estimated_user_messages * target_avg_user_words_per_message
    estimated_assistant_words = estimated_assistant_messages * target_avg_assistant_words_per_message
    estimated_total_words = estimated_user_words + estimated_assistant_words

    experiment_total_words = float(baseline.get("total_word_count", 0.0) or 0.0)
    word_ratio = estimated_total_words / experiment_total_words if experiment_total_words > 0 else 0.0
    estimated_total_facts = float(baseline.get("total_fact_count", 0) or 0) * word_ratio

    avg_facts_per_timeline = float(baseline.get("avg_facts_per_timeline", 0.0) or 0.0)
    estimated_total_timeline_count = estimated_total_facts / avg_facts_per_timeline if avg_facts_per_timeline > 0 else 0.0
    experiment_timeline_count = float(baseline.get("timeline_count", 0) or 0)
    timeline_ratio = estimated_total_timeline_count / experiment_timeline_count if experiment_timeline_count > 0 else 0.0

    estimated_base_prompt_tokens = float(baseline.get("base_prompt_tokens", 0) or 0) * word_ratio
    estimated_base_completion_tokens = float(baseline.get("base_completion_tokens", 0) or 0) * word_ratio
    estimated_timeline_prompt_tokens = float(baseline.get("timeline_prompt_tokens", 0) or 0) * timeline_ratio
    estimated_timeline_completion_tokens = float(baseline.get("timeline_completion_tokens", 0) or 0) * timeline_ratio

    estimated_prompt_tokens = estimated_base_prompt_tokens + estimated_timeline_prompt_tokens
    estimated_completion_tokens = estimated_base_completion_tokens + estimated_timeline_completion_tokens
    estimated_total_tokens = estimated_prompt_tokens + estimated_completion_tokens
    estimated_cost = float(baseline.get("base_estimated_cost", 0.0) or 0.0) * word_ratio + float(
        baseline.get("timeline_estimated_cost", 0.0) or 0.0
    ) * timeline_ratio

    return {
        "target_user_count": target_user_count,
        "target_avg_messages_per_user": target_avg_messages_per_user,
        "target_avg_user_words_per_message": target_avg_user_words_per_message,
        "target_avg_assistant_words_per_message": target_avg_assistant_words_per_message,
        "estimated_user_messages": estimated_user_messages,
        "estimated_assistant_messages": estimated_assistant_messages,
        "estimated_total_messages": total_target_messages,
        "estimated_total_words": estimated_total_words,
        "estimated_total_facts": estimated_total_facts,
        "estimated_facts_per_user": estimated_total_facts / target_user_count if target_user_count else 0.0,
        "estimated_total_timeline_count": estimated_total_timeline_count,
        "estimated_timeline_per_user": estimated_total_timeline_count / target_user_count if target_user_count else 0.0,
        "estimated_prompt_tokens": estimated_prompt_tokens,
        "estimated_completion_tokens": estimated_completion_tokens,
        "estimated_total_tokens": estimated_total_tokens,
        "estimated_cost": estimated_cost,
        "estimated_cost_per_user": estimated_cost / target_user_count if target_user_count else 0.0,
        "word_ratio": word_ratio,
        "timeline_ratio": timeline_ratio,
    }


def sample_conversation_ids(
    conversation_ids: list[str],
    *,
    sample_size: int,
    shuffle_seed: int,
) -> list[str]:
    if sample_size <= 0 or not conversation_ids:
        return []
    target_size = min(sample_size, len(conversation_ids))
    return random.Random(shuffle_seed).sample(conversation_ids, k=target_size)


def build_review_export_text_for_conversation_ids(
    *,
    conversation_ids: list[str],
    summary_payload: dict[str, Any],
    source_rows: list[dict[str, Any]],
    detail_rows: list[dict[str, Any]],
    export_mode: str,
) -> str:
    lines = [
        "实验信息：",
        f"- source_run_token: {summary_payload.get('source_run_token', '')}",
        f"- fact_prompt: {summary_payload.get('source_fact_prompt_name', '')}",
        f"- update_prompt: {summary_payload.get('source_update_prompt_name', '')}",
        f"- source_model: {summary_payload.get('source_model_name', '')}",
        f"- timeline_model: {summary_payload.get('timeline_model_name', '')}",
        f"- timeline_prompt_file: {summary_payload.get('timeline_prompt_file', '')}",
        f"- thresholds: {summary_payload.get('thresholds', [])}",
        "",
    ]

    for conversation_id in conversation_ids:
        lines.append("=" * 80)
        lines.append(f"conversation_id: {conversation_id}")
        lines.append("")

        conversation_source_rows = [
            row for row in source_rows if str(row.get("conversation_id", "")).strip() == conversation_id
        ]
        conversation_source_rows.sort(key=lambda item: int(item.get("round_index", 0) or 0))
        lines.append("Facts by Round：")
        if not conversation_source_rows:
            lines.append("- 无")
        for row in conversation_source_rows:
            round_index = int(row.get("round_index", 0) or 0)
            facts = [str(item).strip() for item in row.get("facts", []) if str(item).strip()]
            lines.append(f"[Round {round_index}]")
            if export_mode == "完整导出":
                lines.append("Input:")
                lines.append(str(row.get("input_text", "")).strip() or "(empty)")
            lines.append("Facts:")
            if facts:
                for fact in facts:
                    lines.append(f"- {fact}")
            else:
                lines.append("- 无")
            lines.append("")

        lines.append("不同 threshold 下的 timeline summary：")
        thresholds = [int(item) for item in summary_payload.get("thresholds", [])]
        for threshold in thresholds:
            lines.append(f"[threshold={threshold}]")
            conversation_events = [
                row
                for row in detail_rows
                if str(row.get("conversation_id", "")).strip() == conversation_id
                and int(row.get("threshold", 0) or 0) == threshold
            ]
            conversation_events.sort(key=lambda item: int(item.get("timeline_index", 0) or 0))
            if not conversation_events:
                lines.append("- 没有生成 timeline")
                lines.append("")
                continue
            for event in conversation_events:
                lines.append(
                    f"timeline #{int(event.get('timeline_index', 0) or 0)} | "
                    f"fact_count={int(event.get('fact_count', 0) or 0)}"
                )
                lines.append("Summary:")
                lines.append(str(event.get("summary_text", "")).strip() or "(empty)")
                lines.append("Consumed Facts:")
                facts = event.get("facts", [])
                if isinstance(facts, list) and facts:
                    for fact in facts:
                        if not isinstance(fact, dict):
                            continue
                        lines.append(f"- {str(fact.get('fact_text', '')).strip()}")
                else:
                    lines.append("- 无")
                lines.append("")
        lines.append("")

    return "\n".join(lines).strip()


def render_capacity_estimator_page(
    *,
    summary_payload: dict[str, Any],
    source_rows: list[dict[str, Any]],
) -> None:
    thresholds = [int(item) for item in summary_payload.get("thresholds", [])]
    if not thresholds:
        st.warning("当前实验没有 threshold 数据。")
        return

    selected_threshold = st.sidebar.selectbox("估算 threshold", options=thresholds, index=0)
    baseline = build_experiment_baseline(summary_payload=summary_payload, source_rows=source_rows, threshold=int(selected_threshold))
    if not baseline:
        st.warning("当前 threshold 没有可用基线。")
        return

    input_col, estimate_col, actual_col = st.columns([1.1, 1.1, 1.1])

    with input_col:
        st.subheader("输入条件")
        target_user_count = st.number_input(
            "用户数",
            min_value=1,
            value=max(1, int(baseline.get("conversation_count", 1) or 1)),
            step=1,
        )
        target_avg_messages_per_user = st.number_input(
            "平均每用户总消息数（用户+顾问）",
            min_value=1.0,
            value=float(round(baseline.get("avg_messages_per_user", 1.0), 2)),
            step=1.0,
        )
        target_avg_user_words_per_message = st.number_input(
            "平均用户消息单词数",
            min_value=0.0,
            value=float(round(baseline.get("avg_user_words_per_message", 0.0), 2)),
            step=1.0,
        )
        target_avg_assistant_words_per_message = st.number_input(
            "平均顾问消息单词数",
            min_value=0.0,
            value=float(round(baseline.get("avg_assistant_words_per_message", 0.0), 2)),
            step=1.0,
        )

    estimate = build_capacity_estimate(
        baseline=baseline,
        target_user_count=int(target_user_count),
        target_avg_messages_per_user=float(target_avg_messages_per_user),
        target_avg_user_words_per_message=float(target_avg_user_words_per_message),
        target_avg_assistant_words_per_message=float(target_avg_assistant_words_per_message),
    )

    with estimate_col:
        st.subheader("推演结果")
        metric_cols = st.columns(2)
        metric_cols[0].metric("每用户 fact 数", f"{estimate['estimated_facts_per_user']:.2f}")
        metric_cols[1].metric("总 fact 数", f"{estimate['estimated_total_facts']:.0f}")
        metric_cols = st.columns(2)
        metric_cols[0].metric("每用户 timeline 数", f"{estimate['estimated_timeline_per_user']:.2f}")
        metric_cols[1].metric("总 timeline 数", f"{estimate['estimated_total_timeline_count']:.0f}")
        metric_cols = st.columns(2)
        metric_cols[0].metric("总输入 tokens", f"{estimate['estimated_prompt_tokens']:.0f}")
        metric_cols[1].metric("总输出 tokens", f"{estimate['estimated_completion_tokens']:.0f}")
        metric_cols = st.columns(2)
        metric_cols[0].metric("总 tokens", f"{estimate['estimated_total_tokens']:.0f}")
        metric_cols[1].metric("总 estimated cost", format_cost(estimate["estimated_cost"]))
        st.metric("每用户估算成本", format_cost(estimate["estimated_cost_per_user"]))
        st.caption(
            " | ".join(
                [
                    f"estimated_total_messages={estimate['estimated_total_messages']:.0f}",
                    f"estimated_total_facts={estimate['estimated_total_facts']:.1f}",
                ]
            )
        )

    with actual_col:
        st.subheader("当前实验基线")
        metric_cols = st.columns(2)
        metric_cols[0].metric("实验用户数", f"{int(baseline.get('conversation_count', 0)):,}")
        metric_cols[1].metric("实验 threshold", f"{int(baseline.get('threshold', 0))}")
        metric_cols = st.columns(2)
        metric_cols[0].metric("平均每用户总消息数（用户+顾问）", f"{baseline.get('avg_messages_per_user', 0.0):.2f}")
        metric_cols[1].metric("平均每用户 timeline 数", f"{baseline.get('avg_timeline_per_user', 0.0):.2f}")
        metric_cols = st.columns(2)
        metric_cols[0].metric("实验每用户平均 fact 数", f"{baseline.get('avg_facts_per_user', 0.0):.2f}")
        metric_cols[1].metric("实验总 fact 数", f"{int(baseline.get('total_fact_count', 0)):,}")
        metric_cols = st.columns(2)
        metric_cols[0].metric("用户消息平均单词数", f"{baseline.get('avg_user_words_per_message', 0.0):.2f}")
        metric_cols[1].metric("顾问消息平均单词数", f"{baseline.get('avg_assistant_words_per_message', 0.0):.2f}")
        metric_cols = st.columns(2)
        metric_cols[0].metric("实验总输入 tokens", f"{int(baseline.get('combined_prompt_tokens', 0)):,}")
        metric_cols[1].metric("实验总输出 tokens", f"{int(baseline.get('combined_completion_tokens', 0)):,}")
        metric_cols = st.columns(2)
        metric_cols[0].metric("实验总 tokens", f"{int(baseline.get('combined_total_tokens', 0)):,}")
        metric_cols[1].metric("实验 estimated cost", format_cost(baseline.get("combined_estimated_cost", 0.0)))
        st.metric("实验每用户估算成本", format_cost(baseline.get("combined_estimated_cost_per_user", 0.0)))

    with st.expander("估算口径", expanded=False):
        st.markdown(
            "\n".join(
                [
                    "- 基于当前实验的消息结构、单词量、fact 密度和 timeline 触发率做线性外推。",
                    "- base fact/update 阶段按总单词量缩放。",
                    "- timeline 阶段按预计 timeline 条数缩放。",
                    "- 页面只展示 estimated cost；不在这里再展开 gateway / upstream 口径。",
                ]
            )
        )


def render_ai_export_section(
    *,
    summary_payload: dict[str, Any],
    source_rows: list[dict[str, Any]],
    detail_rows: list[dict[str, Any]],
    current_conversation_id: str,
    all_conversation_ids: list[str],
) -> None:
    st.subheader("导出给 AI 分析")
    export_mode = st.sidebar.radio(
        "导出模式",
        options=["fact + timeline memory", "完整导出"],
        index=0,
    )
    export_sample_size = st.sidebar.number_input(
        "导出抽样 conversation 数",
        min_value=1,
        max_value=max(1, len(all_conversation_ids)),
        value=min(3, len(all_conversation_ids)),
        step=1,
    )
    export_shuffle_seed = st.sidebar.number_input("导出随机种子", min_value=0, value=42, step=1)

    sampled_conversation_ids = sample_conversation_ids(
        all_conversation_ids,
        sample_size=int(export_sample_size),
        shuffle_seed=int(export_shuffle_seed),
    )
    sampled_export_text = build_review_export_text_for_conversation_ids(
        conversation_ids=sampled_conversation_ids,
        summary_payload=summary_payload,
        source_rows=source_rows,
        detail_rows=detail_rows,
        export_mode=export_mode,
    )
    current_export_text = build_review_export_text_for_conversation_ids(
        conversation_ids=[current_conversation_id],
        summary_payload=summary_payload,
        source_rows=source_rows,
        detail_rows=detail_rows,
        export_mode=export_mode,
    )

    export_columns = st.columns(2)
    with export_columns[0]:
        st.caption(f"随机抽样 conversation 数: {len(sampled_conversation_ids)} | seed={int(export_shuffle_seed)}")
        st.download_button(
            label="下载随机样本 TXT",
            data=sampled_export_text,
            file_name=f"timeline_memory_review_seed_{int(export_shuffle_seed)}_n_{len(sampled_conversation_ids)}.txt",
            mime="text/plain",
        )
        with st.expander("随机样本导出预览", expanded=False):
            st.code(sampled_export_text, language="text")
    with export_columns[1]:
        st.caption(f"当前 conversation: {current_conversation_id}")
        st.download_button(
            label="下载当前 conversation TXT",
            data=current_export_text,
            file_name=f"timeline_memory_review_{current_conversation_id}.txt",
            mime="text/plain",
        )
        with st.expander("当前 conversation 导出预览", expanded=False):
            st.code(current_export_text, language="text")


def main() -> None:
    st.set_page_config(page_title="Timeline Memory Simulator", layout="wide")
    st.title("Timeline Memory Simulator")
    st.caption("对比不同 fact threshold 下的 timeline summary 结果，以及关键 token / 成本指标。")

    if st.sidebar.button("刷新缓存"):
        st.cache_data.clear()

    output_dir = Path(st.sidebar.text_input("summary 目录", value=DEFAULT_OUTPUT_DIR.as_posix()).strip())
    if not output_dir.exists():
        st.error(f"目录不存在: {output_dir}")
        return

    summary_rows = discover_summary_files(output_dir.as_posix(), build_directory_snapshot(output_dir))
    if not summary_rows:
        st.warning(f"{output_dir} 下没有 timeline simulator summary 文件。")
        return

    page_mode = st.sidebar.radio("页面", options=["结果查看", "token估算"], index=0)
    selected_summary = st.sidebar.selectbox(
        "选择实验",
        options=summary_rows,
        format_func=format_threshold_label,
    )
    summary_path = Path(str(selected_summary.get("_path", "")).strip())
    summary_payload = cached_load_json(summary_path.as_posix(), build_snapshot(summary_path))
    detail_file = Path(str(summary_payload.get("detail_file", "")).strip())
    detail_rows = cached_load_jsonl(detail_file.as_posix(), build_snapshot(detail_file)) if detail_file.exists() else []

    source_results_file = Path(str(summary_payload.get("source_results_file", "")).strip())
    source_rows = (
        cached_load_jsonl(source_results_file.as_posix(), build_snapshot(source_results_file))
        if source_results_file.exists()
        else []
    )

    if page_mode == "token估算":
        render_capacity_estimator_page(summary_payload=summary_payload, source_rows=source_rows)
        return

    threshold_stats = list(summary_payload.get("threshold_stats", []))
    conversation_stats = list(summary_payload.get("conversation_stats", []))
    thresholds = [int(item) for item in summary_payload.get("thresholds", [])]
    selected_thresholds = st.sidebar.multiselect("threshold", options=thresholds, default=thresholds)

    conversation_ids = sorted({str(row.get("conversation_id", "")).strip() for row in conversation_stats if str(row.get("conversation_id", "")).strip()})
    if not conversation_ids:
        conversation_ids = sorted({str(row.get("conversation_id", "")).strip() for row in source_rows if str(row.get("conversation_id", "")).strip()})
    if not conversation_ids:
        st.error("当前实验没有可展示的 conversation。")
        return

    selected_conversation_id = st.sidebar.selectbox("conversation", options=conversation_ids)

    st.subheader("运行信息")
    info_cols = st.columns(4)
    info_cols[0].metric("conversation 数", f"{int(summary_payload.get('conversation_count', 0)):,}")
    info_cols[1].metric("timeline 调用数", f"{int(summary_payload.get('scheduled_timeline_call_count', 0)):,}")
    info_cols[2].metric("timeline 模型", str(summary_payload.get("timeline_model_name", "")))
    info_cols[3].metric("flush_tail", str(bool(summary_payload.get("flush_tail", False))))
    st.caption(
        " | ".join(
            [
                f"source_run_token={summary_payload.get('source_run_token', '')}",
                f"fact={summary_payload.get('source_fact_prompt_name', '')}",
                f"update={summary_payload.get('source_update_prompt_name', '')}",
                f"source_model={summary_payload.get('source_model_name', '')}",
            ]
        )
    )
    st.caption(
        " | ".join(
            [
                f"估算输入单价/百万={summary_payload.get('estimated_prompt_price_per_million_tokens', 0.0)}",
                f"估算输出单价/百万={summary_payload.get('estimated_completion_price_per_million_tokens', 0.0)}",
            ]
        )
    )

    st.subheader("Base 成本")
    render_usage_metric_row("base", summary_payload.get("base_usage", {}))

    st.subheader("Threshold 汇总")
    filtered_threshold_stats = [
        row for row in threshold_stats if not selected_thresholds or int(row.get("threshold", 0) or 0) in selected_thresholds
    ]
    render_threshold_summary_cards(filtered_threshold_stats)

    st.subheader("当前 Conversation")
    conversation_summary_rows = [
        row
        for row in conversation_stats
        if str(row.get("conversation_id", "")).strip() == selected_conversation_id
        and (not selected_thresholds or int(row.get("threshold", 0) or 0) in selected_thresholds)
    ]
    render_conversation_threshold_cards(conversation_summary_rows)

    st.subheader("原始轮次")
    conversation_source_rows = [
        row
        for row in source_rows
        if str(row.get("conversation_id", "")).strip() == selected_conversation_id
    ]
    conversation_source_rows.sort(key=lambda item: int(item.get("round_index", 0) or 0))
    trigger_labels = build_trigger_labels(detail_rows=detail_rows, conversation_id=selected_conversation_id)
    render_source_rounds(rows=conversation_source_rows, trigger_labels=trigger_labels)

    render_ai_export_section(
        summary_payload=summary_payload,
        source_rows=source_rows,
        detail_rows=detail_rows,
        current_conversation_id=selected_conversation_id,
        all_conversation_ids=conversation_ids,
    )

    st.subheader("Timeline 明细")
    if not selected_thresholds:
        st.info("先选择至少一个 threshold。")
        return

    threshold_columns = st.columns(len(selected_thresholds))
    for index, threshold in enumerate(selected_thresholds):
        container = threshold_columns[index]
        container.markdown(f"**threshold = {threshold}**")
        stat_row = next(
            (
                row
                for row in conversation_summary_rows
                if int(row.get("threshold", 0) or 0) == int(threshold)
            ),
            None,
        )
        if stat_row is not None:
            metric_cols = container.columns(4)
            metric_cols[0].metric("timeline 次数", f"{int(stat_row.get('timeline_call_count', 0)):,}")
            metric_cols[1].metric("timeline tokens", f"{int(stat_row.get('timeline_total_tokens', 0)):,}")
            metric_cols[2].metric("combined tokens", f"{int(stat_row.get('combined_total_tokens', 0)):,}")
            metric_cols[3].metric("combined 估算成本", format_cost(stat_row.get("combined_estimated_cost", 0.0)))
            container.caption(
                f"scheduled_consumed_fact_count={int(stat_row.get('scheduled_consumed_fact_count', 0))} | "
                f"leftover_fact_count={int(stat_row.get('leftover_fact_count', 0))}"
            )

        event_rows = [
            row
            for row in detail_rows
            if str(row.get("conversation_id", "")).strip() == selected_conversation_id
            and int(row.get("threshold", 0) or 0) == int(threshold)
        ]
        event_rows.sort(key=lambda item: int(item.get("timeline_index", 0) or 0))
        if not event_rows:
            container.info("这个 threshold 下没有生成 timeline。")
            continue

        for row in event_rows:
            label = (
                f"timeline #{int(row.get('timeline_index', 0) or 0)} | "
                f"round {int(row.get('source_round_start', 0) or 0)}-{int(row.get('source_round_end', 0) or 0)} | "
                f"facts={int(row.get('fact_count', 0) or 0)}"
            )
            with container.expander(label, expanded=True):
                render_timeline_event(row)


if __name__ == "__main__":
    main()
