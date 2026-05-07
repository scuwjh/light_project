from __future__ import annotations

import difflib
import html
import re
from pathlib import Path

import streamlit as st

from src.write_compare_demo import (
    ComparisonBucket,
    BucketFileView,
    build_comparison_buckets,
    build_conversation_run_view,
    discover_write_run_files,
    load_prepared_cases,
    load_run_payload,
)


DEFAULT_WRITE_RUNS_DIR = Path("outputs/bench/write_runs")
DEFAULT_PREPARED_FILE = Path("outputs/bench/prepared_cases.json")


@st.cache_data(show_spinner=False)
def cached_discover_write_run_files(write_runs_dir: str) -> list:
    return discover_write_run_files(Path(write_runs_dir))


@st.cache_data(show_spinner=False)
def cached_load_prepared_cases(prepared_file: str) -> dict:
    return load_prepared_cases(Path(prepared_file))


@st.cache_data(show_spinner=False)
def cached_load_run_payload(path: str) -> dict:
    return load_run_payload(Path(path))


def main() -> None:
    st.set_page_config(page_title="Memory Write Compare", layout="wide")
    _inject_css()
    st.title("Memory Write Compare")
    st.caption("对比不同记忆系统在同一段对话上下文上的写入结果。")

    write_runs_dir = Path(
        st.sidebar.text_input("write_runs 目录", value=DEFAULT_WRITE_RUNS_DIR.as_posix()).strip()
    )
    prepared_file = Path(
        st.sidebar.text_input("prepared_cases 文件", value=DEFAULT_PREPARED_FILE.as_posix()).strip()
    )

    if not write_runs_dir.exists():
        st.error(f"目录不存在: {write_runs_dir}")
        return
    if not prepared_file.exists():
        st.error(f"文件不存在: {prepared_file}")
        return

    summaries = cached_discover_write_run_files(write_runs_dir.as_posix())
    if not summaries:
        st.warning(f"{write_runs_dir} 下没有可用的 JSON 结果文件。")
        return

    options = {summary.file_name: summary for summary in summaries}
    default_files = list(options)[: min(4, len(options))]
    selected_file_names = st.sidebar.multiselect(
        "选择结果文件",
        options=list(options),
        default=default_files,
        help="可以同时选多个文件做对比。",
    )
    if not selected_file_names:
        st.info("先在左侧选择至少一个结果文件。")
        return

    prepared_cases = cached_load_prepared_cases(prepared_file.as_posix())
    selected_summaries = [options[name] for name in selected_file_names]
    shared_conversation_ids = _shared_conversation_ids(selected_summaries, prepared_cases)
    if not shared_conversation_ids:
        st.error("所选文件没有共同的 conversation_id。")
        return

    anchor_file_name = st.sidebar.selectbox(
        "基准文件",
        options=selected_file_names,
        index=0,
        help="当前分组会按这个文件的写入事件顺序切分，其它文件按源消息范围对齐。",
    )
    conversation_id = st.sidebar.selectbox(
        "conversation_id",
        options=shared_conversation_ids,
        index=0,
    )

    case = prepared_cases[conversation_id]
    run_views = []
    for summary in selected_summaries:
        payload = cached_load_run_payload(summary.path.as_posix())
        run_views.append(build_conversation_run_view(source_path=summary.path, run_payload=payload, case=case))

    anchor_view = next(view for view in run_views if view.file_name == anchor_file_name)
    max_group_size = max(1, len(anchor_view.events))
    group_size = st.sidebar.slider(
        "每组上下文包含多少个写入事件",
        min_value=1,
        max_value=max_group_size,
        value=min(5, max_group_size),
        help="按基准文件的连续写入事件分桶。",
    )
    buckets = build_comparison_buckets(
        run_views=run_views,
        anchor_file_key=anchor_view.file_key,
        group_size=group_size,
    )
    bucket_options = [f"{bucket.bucket_index}. turns {bucket.start_turn_index}-{bucket.end_turn_index}" for bucket in buckets]
    selected_bucket_label = st.sidebar.selectbox("当前分组", options=bucket_options, index=0)
    bucket = buckets[bucket_options.index(selected_bucket_label)]
    show_full_memory = st.sidebar.toggle("展示全文", value=False, help="关闭时默认只显示前 500 个字符。")

    st.subheader("筛选摘要")
    meta_cols = st.columns(4)
    meta_cols[0].metric("已选文件", len(selected_summaries))
    meta_cols[1].metric("当前对话 turn 数", len(case.get("train_turns", [])))
    meta_cols[2].metric("基准文件事件数", len(anchor_view.events))
    meta_cols[3].metric("当前分组范围", f"{bucket.start_turn_index}-{bucket.end_turn_index}")

    st.subheader("当前组上下文")
    st.caption(
        f"基准文件: `{anchor_file_name}` | 分组大小: `{group_size}` | 当前锚点事件: `{bucket.anchor_event_indices}`"
    )
    _render_context_turns(bucket.context_turns)

    st.subheader("各记忆系统写入结果")
    columns = st.columns(2)
    for index, summary in enumerate(selected_summaries):
        with columns[index % 2]:
            view = bucket.per_file[summary.path.as_posix()]
            _render_bucket_file_view(view=view, bucket=bucket, show_full_memory=show_full_memory)


def _shared_conversation_ids(selected_summaries: list, prepared_cases: dict[str, dict]) -> list[str]:
    prepared_ids = set(prepared_cases)
    shared_ids = prepared_ids.copy()
    for summary in selected_summaries:
        payload = cached_load_run_payload(summary.path.as_posix())
        current_ids = {
            record.get("conversation_id")
            for record in payload.get("conversation_results", [])
            if record.get("conversation_id") in prepared_ids
        }
        shared_ids &= current_ids
    return sorted(shared_ids)


def _render_context_turns(turns: list[dict]) -> None:
    for turn in turns:
        role = str(turn.get("role", "unknown")).strip().lower()
        role_class = "turn-card--assistant" if role == "assistant" else "turn-card--user"
        content = str(turn.get("content", "")).replace("<", "&lt;").replace(">", "&gt;").replace("\n", "<br>")
        st.markdown(
            f"""
            <div class="turn-card {role_class}">
              <div class="turn-card__meta">
                <span class="turn-card__badge">{role}</span>
                <span>turn_index={turn.get("turn_index", "?")}</span>
              </div>
              <div class="turn-card__content">{content}</div>
            </div>
            """,
            unsafe_allow_html=True,
        )


def _render_bucket_file_view(*, view: BucketFileView, bucket: ComparisonBucket, show_full_memory: bool) -> None:
    st.markdown(
        f"""
        <div class="result-card">
          <div class="result-card__title">{view.framework}</div>
          <div class="result-card__meta">{view.file_name}</div>
          <div class="result-card__meta">model={view.model_name} | ingest={view.ingest_mode}</div>
          <div class="result-card__meta">run_label={view.run_label or '-'}</div>
        </div>
        """,
        unsafe_allow_html=True,
    )
    stat_cols = st.columns(3)
    stat_cols[0].metric("重叠事件", view.event_count)
    stat_cols[1].metric("当前组记忆数", len(view.memory_items))
    stat_cols[2].metric("全量快照数", len(view.snapshot_items))

    if view.memory_items:
        st.markdown("**当前组写入记忆**")
        for item in view.memory_items:
            _render_memory_item(item, show_full=show_full_memory)
    else:
        st.info("这份结果没有记录当前组的事件级记忆内容，只能展示事件明细或全量快照。")

    with st.expander("查看当前组命中的原始写入事件", expanded=False):
        if not view.events:
            st.write(
                f"该文件在当前上下文范围 {bucket.start_turn_index}-{bucket.end_turn_index} 内没有命中的写入事件。"
            )
        for event in view.events:
            st.markdown(f"**{event.label}** | status=`{event.status}`")
            if event.messages:
                st.write(
                    [
                        {
                            "role": message.get("role", ""),
                            "content": message.get("content", ""),
                        }
                        for message in event.messages
                    ]
                )
            if event.memory_items:
                for item in event.memory_items:
                    _render_memory_item(item, show_full=show_full_memory)
            st.json(event.raw_event, expanded=False)

    with st.expander("查看该文件的全量快照记忆", expanded=False):
        if not view.snapshot_items:
            st.write("没有可展示的全量快照。")
        for item in view.snapshot_items:
            _render_memory_item(item, truncate=500, show_full=show_full_memory)


def build_memory_item_markdown(item, truncate: int = 500, show_full: bool = False) -> str:
    content = item.content if show_full else item.content[:truncate]
    if item.previous_content:
        previous_content = item.previous_content if show_full else item.previous_content[:truncate]
        return (
            f"- `{item.title}`\n"
            f"  - before: {previous_content}\n"
            f"  - after: {content}"
        )
    return f"- `{item.title}`: {content}"


def _render_memory_item(item, truncate: int = 500, show_full: bool = False) -> None:
    if item.previous_content:
        st.markdown(
            build_memory_item_diff_html(item, truncate=truncate, show_full=show_full),
            unsafe_allow_html=True,
        )
        return
    st.markdown(build_memory_item_markdown(item, truncate=truncate, show_full=show_full))


def build_memory_item_diff_html(item, truncate: int = 500, show_full: bool = False) -> str:
    before_text = item.previous_content or ""
    after_text = item.content
    if not show_full:
        before_text = before_text[:truncate]
        after_text = after_text[:truncate]
    before_html, after_html = _build_diff_segments(before_text, after_text)
    title = html.escape(str(item.title))
    return (
        f'<div class="diff-panel">'
        f'<div class="diff-panel__title">{title}</div>'
        f'<div class="diff-panel__row"><span class="diff-panel__label">before</span><div class="diff-panel__content">{before_html}</div></div>'
        f'<div class="diff-panel__row"><span class="diff-panel__label">after</span><div class="diff-panel__content">{after_html}</div></div>'
        f"</div>"
    )


def _build_diff_segments(before_text: str, after_text: str) -> tuple[str, str]:
    before_tokens = _tokenize_with_whitespace(before_text)
    after_tokens = _tokenize_with_whitespace(after_text)
    before_parts: list[str] = []
    after_parts: list[str] = []
    matcher = difflib.SequenceMatcher(a=before_tokens, b=after_tokens)
    for opcode, i1, i2, j1, j2 in matcher.get_opcodes():
        before_chunk = "".join(before_tokens[i1:i2])
        after_chunk = "".join(after_tokens[j1:j2])
        if opcode == "equal":
            before_parts.append(_escape_keep_whitespace(before_chunk))
            after_parts.append(_escape_keep_whitespace(after_chunk))
            continue
        if opcode in {"replace", "delete"} and before_chunk:
            before_parts.append(f'<span class="diff-remove">{_escape_keep_whitespace(before_chunk)}</span>')
        if opcode in {"replace", "insert"} and after_chunk:
            after_parts.append(f'<span class="diff-add">{_escape_keep_whitespace(after_chunk)}</span>')
    return "".join(before_parts), "".join(after_parts)


def _tokenize_with_whitespace(value: str) -> list[str]:
    return re.findall(r"\S+|\s+", value)


def _escape_keep_whitespace(value: str) -> str:
    return html.escape(value).replace("\n", "<br>")


def _inject_css() -> None:
    st.markdown(
        """
        <style>
        .turn-card {
          border-radius: 14px;
          padding: 14px 16px;
          margin-bottom: 10px;
          border: 1px solid rgba(27, 31, 35, 0.12);
          box-shadow: 0 8px 24px rgba(17, 24, 39, 0.06);
        }
        .turn-card--user {
          background: linear-gradient(135deg, #fff7ed 0%, #ffedd5 100%);
        }
        .turn-card--assistant {
          background: linear-gradient(135deg, #eff6ff 0%, #dbeafe 100%);
        }
        .turn-card__meta {
          display: flex;
          gap: 10px;
          align-items: center;
          margin-bottom: 8px;
          font-size: 12px;
          color: #334155;
        }
        .turn-card__badge {
          display: inline-block;
          border-radius: 999px;
          padding: 2px 10px;
          background: rgba(15, 23, 42, 0.08);
          font-weight: 700;
          text-transform: uppercase;
          letter-spacing: 0.04em;
        }
        .turn-card__content {
          font-size: 14px;
          line-height: 1.6;
          color: #111827;
        }
        .result-card {
          padding: 14px 16px;
          margin-bottom: 12px;
          border-radius: 14px;
          background: linear-gradient(135deg, #f8fafc 0%, #eef2ff 100%);
          border: 1px solid rgba(99, 102, 241, 0.14);
        }
        .result-card__title {
          font-size: 20px;
          font-weight: 700;
          color: #0f172a;
        }
        .result-card__meta {
          font-size: 12px;
          color: #475569;
          margin-top: 4px;
        }
        .diff-panel {
          border: 1px solid rgba(148, 163, 184, 0.35);
          border-radius: 12px;
          background: #f8fafc;
          overflow: hidden;
          margin-bottom: 12px;
        }
        .diff-panel__title {
          padding: 10px 12px;
          font-size: 12px;
          font-weight: 700;
          color: #0f172a;
          border-bottom: 1px solid rgba(148, 163, 184, 0.25);
          background: #e2e8f0;
        }
        .diff-panel__row {
          display: grid;
          grid-template-columns: 72px 1fr;
          border-top: 1px solid rgba(148, 163, 184, 0.2);
        }
        .diff-panel__row:first-of-type {
          border-top: none;
        }
        .diff-panel__label {
          padding: 10px 12px;
          font-size: 12px;
          font-weight: 700;
          color: #475569;
          background: #f1f5f9;
          border-right: 1px solid rgba(148, 163, 184, 0.2);
        }
        .diff-panel__content {
          padding: 10px 12px;
          white-space: pre-wrap;
          word-break: break-word;
          font-family: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, "Liberation Mono", "Courier New", monospace;
          font-size: 12px;
          line-height: 1.6;
          color: #0f172a;
        }
        .diff-add {
          background: rgba(34, 197, 94, 0.2);
          border-radius: 4px;
        }
        .diff-remove {
          background: rgba(239, 68, 68, 0.2);
          border-radius: 4px;
        }
        </style>
        """,
        unsafe_allow_html=True,
    )


if __name__ == "__main__":
    main()
