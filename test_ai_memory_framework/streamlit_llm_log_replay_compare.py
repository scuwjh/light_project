from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pandas as pd
import streamlit as st


DEFAULT_OUTPUT_DIR = Path("outputs/debug")
SUMMARY_PREFIX = "llm_log_replay_compare__"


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


def build_directory_snapshot(path: Path) -> str:
    if not path.exists():
        return "missing"
    parts = []
    for item in sorted(path.glob(f"{SUMMARY_PREFIX}*__summary.json")):
        stat = item.stat()
        parts.append(f"{item.name}:{stat.st_mtime_ns}:{stat.st_size}")
    return "|".join(parts)


def build_file_snapshot(path: Path) -> str:
    if not path.exists():
        return "missing"
    stat = path.stat()
    return f"{stat.st_mtime_ns}:{stat.st_size}"


@st.cache_data(show_spinner=False)
def discover_summary_files(output_dir: str, snapshot: str) -> list[dict[str, Any]]:
    del snapshot
    rows: list[dict[str, Any]] = []
    for path in sorted(Path(output_dir).glob(f"{SUMMARY_PREFIX}*__summary.json"), reverse=True):
        payload = load_json(path)
        payload["_path"] = path.as_posix()
        payload["_file_name"] = path.name
        rows.append(payload)
    rows.sort(key=lambda item: str(item.get("generated_at", "")), reverse=True)
    return rows


@st.cache_data(show_spinner=False)
def cached_load_jsonl(path: str, snapshot: str) -> list[dict[str, Any]]:
    del snapshot
    return load_jsonl(Path(path))


def format_ratio(value: Any) -> str:
    return f"{float(value or 0.0):.2%}"


def format_generated_label(summary: dict[str, Any]) -> str:
    generated_at = str(summary.get("generated_at", "")).replace("T", " ").replace("+00:00", "Z")
    model_name = str(summary.get("model_name", "")).strip()
    tail_size = int(summary.get("tail_size", 0) or 0)
    sample_size = int(summary.get("sample_size", 0) or 0)
    file_name = str(summary.get("_file_name", "")).strip()
    short_name = file_name.replace("__summary.json", "")[-12:] if file_name else ""
    return f"{generated_at} | {model_name} | tail={tail_size} | k={sample_size} | {short_name}"


def render_usage_summary(title: str, payload: dict[str, Any]) -> None:
    with st.container(border=True):
        st.markdown(f"**{title}**")
        metric_cols = st.columns(4)
        metric_cols[0].metric("prompt", f"{int(payload.get('prompt_tokens', 0)):,}")
        metric_cols[1].metric("completion", f"{int(payload.get('completion_tokens', 0)):,}")
        metric_cols[2].metric("cached", f"{int(payload.get('cached_tokens', 0)):,}")
        metric_cols[3].metric("total", f"{int(payload.get('total_tokens', 0)):,}")
        
        ratio_cols = st.columns(4)
        ratio_cols[0].metric("输入占比", format_ratio(payload.get("avg_prompt_ratio", 0.0) or payload.get("prompt_ratio", 0.0)))
        ratio_cols[1].metric("输出占比", format_ratio(payload.get("avg_completion_ratio", 0.0) or payload.get("completion_ratio", 0.0)))
        ratio_cols[2].metric("缓存命中", format_ratio(payload.get("avg_cached_ratio", 0.0) or payload.get("cached_ratio", 0.0)))
        ratio_cols[3].metric("缓存写入", format_ratio(payload.get("avg_cache_write_ratio", 0.0) or payload.get("cache_write_ratio", 0.0)))


def render_message_preview(messages: list[dict[str, Any]]) -> None:
    if not messages:
        st.info("No messages found.")
        return
        
    with st.expander(f"对话历史 ({len(messages)} 条)", expanded=False):
        for index, message in enumerate(messages, start=1):
            if not isinstance(message, dict):
                continue
            role = str(message.get("role", "")).strip() or "user"
            content = message.get("content")
            if isinstance(content, str):
                text = content.strip()
            elif isinstance(content, list):
                text = "\n".join(
                    str(item.get("text", "")).strip()
                    for item in content
                    if isinstance(item, dict) and str(item.get("type", "")).strip() == "text"
                ).strip()
            else:
                text = str(content).strip()
            
            with st.chat_message(role):
                st.markdown(text or "(empty)")


def build_summary_options(summary_rows: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    return {format_generated_label(summary): summary for summary in summary_rows}


def build_sample_index_set(rows: list[dict[str, Any]]) -> set[int]:
    return {
        int(row.get("sample_index", 0) or 0)
        for row in rows
        if int(row.get("sample_index", 0) or 0) > 0
    }


def build_row_lookup(rows: list[dict[str, Any]]) -> dict[int, dict[str, Any]]:
    lookup: dict[int, dict[str, Any]] = {}
    for row in rows:
        sample_index = int(row.get("sample_index", 0) or 0)
        if sample_index > 0:
            lookup[sample_index] = row
    return lookup


def render_experiment_overview(selected_summaries: list[dict[str, Any]]) -> None:
    if not selected_summaries:
        return
    with st.container(border=True):
        top_cols = st.columns(5)
        top_cols[0].metric("已选实验", f"{len(selected_summaries):,}")
        top_cols[1].metric("最大 Tail", f"{max(int(item.get('tail_size', 0) or 0) for item in selected_summaries):,}")
        top_cols[2].metric("最大 Sample", f"{max(int(item.get('sample_size', 0) or 0) for item in selected_summaries):,}")
        top_cols[3].metric("错误数(min)", f"{min(int(item.get('error_count', 0) or 0) for item in selected_summaries):,}")
        top_cols[4].metric("模型种类", f"{len({str(item.get('model_name', '')).strip() for item in selected_summaries}):,}")


def render_summary_page(selected_summaries: list[dict[str, Any]]) -> None:
    if not selected_summaries:
        st.info("先选择至少一个实验。")
        return

    st.subheader("对比概览")
    comparison_data = []
    for s in selected_summaries:
        usage = s.get("new_usage_summary", {})
        comparison_data.append({
            "Model": s.get("model_name"),
            "Tail": int(s.get("tail_size", 0) or 0),
            "K": int(s.get("sample_size", 0) or 0),
            "Errors": int(s.get("error_count", 0) or 0),
            "Avg Total Tokens": f"{int(usage.get('total_tokens', 0)):,}",
            "Prompt Ratio": format_ratio(usage.get("avg_prompt_ratio")),
            "Cache Hit": format_ratio(usage.get("avg_cached_ratio")),
            "Generated At": s.get("generated_at", ""),
        })
    st.dataframe(pd.DataFrame(comparison_data), use_container_width=True, hide_index=True)

    st.subheader("基线 (Old Model)")
    baseline = selected_summaries[0].get("old_usage_summary")
    render_usage_summary("旧模型汇总", baseline if isinstance(baseline, dict) else {})

    inconsistent_old_usage = any(
        item.get("old_usage_summary") != baseline for item in selected_summaries[1:]
    )
    if inconsistent_old_usage:
        st.warning("⚠️ 已选实验的基线数据不一致，对比可能存在偏差。")

    st.subheader("模型明细")
    for summary in selected_summaries:
        with st.expander(f"📊 {str(summary.get('model_name', '')).strip() or '-'}", expanded=True):
            st.caption(
                " | ".join(
                    [
                        f"generated_at={summary.get('generated_at', '')}",
                        f"tail={int(summary.get('tail_size', 0) or 0)}",
                        f"k={int(summary.get('sample_size', 0) or 0)}",
                        f"errors={int(summary.get('error_count', 0) or 0)}",
                    ]
                )
            )
            render_usage_summary(
                "新模型 usage 汇总",
                summary.get("new_usage_summary") if isinstance(summary.get("new_usage_summary"), dict) else {},
            )


def render_output_card(summary: dict[str, Any], row: dict[str, Any]) -> None:
    new_usage = row.get("new_usage") if isinstance(row.get("new_usage"), dict) else {}
    
    error = str(row.get("error", "")).strip()
    if error:
        st.error(f"**Error:** {error}")

    st.markdown("**新模型输出**")
    st.code(str(row.get("new_response_text", "")).strip() or "(empty)", language="markdown")

    render_usage_summary("本次请求 Usage", new_usage)


def render_compare_page(
    *,
    selected_summaries: list[dict[str, Any]],
    rows_by_summary_key: dict[str, list[dict[str, Any]]],
) -> None:
    if not selected_summaries:
        st.info("先选择至少一个实验。")
        return

    common_sample_indexes: set[int] | None = None
    row_lookup_by_summary_key: dict[str, dict[int, dict[str, Any]]] = {}
    for summary in selected_summaries:
        summary_key = str(summary.get("_path", "")).strip()
        rows = rows_by_summary_key.get(summary_key, [])
        sample_indexes = build_sample_index_set(rows)
        row_lookup_by_summary_key[summary_key] = build_row_lookup(rows)
        common_sample_indexes = sample_indexes if common_sample_indexes is None else common_sample_indexes & sample_indexes

    available_indexes = sorted(common_sample_indexes or [])
    if not available_indexes:
        st.warning("所选实验之间没有共同的 sample_index，无法并排对比。")
        return

    # --- 增强型样本导航 ---
    st.sidebar.markdown("---")
    st.sidebar.subheader("🎯 样本浏览")
    
    # 错误过滤
    show_only_errors = st.sidebar.toggle("仅看报错样本", value=False)
    error_indexes = [
        idx for idx in available_indexes 
        if any(str(row_lookup_by_summary_key[sk].get(idx, {}).get("error", "")).strip() for sk in row_lookup_by_summary_key)
    ]
    
    filtered_indexes = error_indexes if (show_only_errors and error_indexes) else available_indexes
    
    if show_only_errors and not error_indexes:
        st.sidebar.caption("💡 没有发现报错样本")

    # 初始化指针
    if "curr_ptr" not in st.session_state:
        st.session_state.curr_ptr = 0
    
    # 确保指针在合法范围内
    if st.session_state.curr_ptr >= len(filtered_indexes):
        st.session_state.curr_ptr = 0

    # 上一个/下一个 (单次交互)
    nav_cols = st.sidebar.columns(2)
    if nav_cols[0].button("⬅️ 上一条", use_container_width=True, disabled=st.session_state.curr_ptr <= 0):
        st.session_state.curr_ptr -= 1
        st.rerun()
    if nav_cols[1].button("下一条 ➡️", use_container_width=True, disabled=st.session_state.curr_ptr >= len(filtered_indexes) - 1):
        st.session_state.curr_ptr += 1
        st.rerun()

    # 快捷选择
    if len(filtered_indexes) <= 30:
        # st.pills 是单次点击交互
        selected_idx = st.sidebar.pills(
            "直达样本", 
            options=filtered_indexes, 
            default=filtered_indexes[st.session_state.curr_ptr],
            key=f"pills_{show_only_errors}" # 切换过滤时重置 key
        )
        if selected_idx is not None:
            st.session_state.curr_ptr = filtered_indexes.index(selected_idx)
    else:
        selected_idx = st.sidebar.selectbox(
            "跳转到", 
            options=filtered_indexes, 
            index=st.session_state.curr_ptr,
            key=f"select_{show_only_errors}"
        )
        st.session_state.curr_ptr = filtered_indexes.index(selected_idx)

    selected_sample_index = filtered_indexes[st.session_state.curr_ptr]
    st.sidebar.caption(f"当前进度: {st.session_state.curr_ptr + 1} / {len(filtered_indexes)}")

    # --- 渲染逻辑 ---
    anchor_summary = selected_summaries[0]
    anchor_row = row_lookup_by_summary_key[str(anchor_summary.get("_path", "")).strip()][int(selected_sample_index)]

    left_col, right_col = st.columns([1, 2])
    with left_col:
        st.subheader("输入与基线")
        with st.container(border=True):
            st.caption(
                f"sample_index={selected_sample_index} | log_id={str(anchor_row.get('log_id', '')).strip() or '-'}"
            )
            render_message_preview(anchor_row.get("messages") if isinstance(anchor_row.get("messages"), list) else [])

        with st.expander("旧模型输出 (Baseline)", expanded=True):
            st.code(str(anchor_row.get("old_response_text", "")).strip() or "(empty)", language="markdown")
            render_usage_summary(
                "旧模型 usage",
                anchor_row.get("old_usage") if isinstance(anchor_row.get("old_usage"), dict) else {},
            )
        
        with st.expander("请求参数", expanded=False):
            st.json(anchor_row.get("request_params") if isinstance(anchor_row.get("request_params"), dict) else {}, expanded=False)

    with right_col:
        st.subheader("实验模型输出")
        if len(selected_summaries) > 1:
            tabs = st.tabs([str(s.get("model_name", "-")).strip() or f"Model {i}" for i, s in enumerate(selected_summaries)])
            for i, (tab, summary) in enumerate(zip(tabs, selected_summaries)):
                with tab:
                    summary_key = str(summary.get("_path", "")).strip()
                    row = row_lookup_by_summary_key[summary_key][int(selected_sample_index)]
                    render_output_card(summary, row)
        else:
            summary = selected_summaries[0]
            summary_key = str(summary.get("_path", "")).strip()
            row = row_lookup_by_summary_key[summary_key][int(selected_sample_index)]
            render_output_card(summary, row)



def main() -> None:
    st.set_page_config(page_title="LLM Log Replay Compare", layout="wide")
    st.title("LLM Log Replay Compare")
    st.caption("从 light-memory llm_logs 抽样重放到新模型，并拆分成样本对比与汇总统计两个页面。")

    page_mode = st.sidebar.radio("页面", ["样本对比", "汇总统计"], index=0)
    output_dir = Path(
        st.sidebar.text_input("结果目录", value=DEFAULT_OUTPUT_DIR.as_posix()).strip()
    )
    if not output_dir.exists():
        st.error(f"目录不存在: {output_dir}")
        return

    summary_rows = discover_summary_files(output_dir.as_posix(), build_directory_snapshot(output_dir))
    if not summary_rows:
        st.warning(f"{output_dir} 下没有可用的 replay compare summary。")
        return

    summary_options = build_summary_options(summary_rows)
    default_labels = list(summary_options)[: min(3, len(summary_options))]
    selected_labels = st.sidebar.multiselect(
        "选择实验",
        options=list(summary_options),
        default=default_labels,
    )
    if not selected_labels:
        st.info("先选择至少一个实验。")
        return

    selected_summaries = [summary_options[label] for label in selected_labels]
    rows_by_summary_key = {}
    for summary in selected_summaries:
        samples_file = Path(str(summary.get("samples_file", "")).strip())
        if not samples_file.exists():
            st.error(f"samples 文件不存在: {samples_file}")
            return
        rows_by_summary_key[str(summary.get("_path", "")).strip()] = cached_load_jsonl(
            samples_file.as_posix(),
            build_file_snapshot(samples_file),
        )

    render_experiment_overview(selected_summaries)
    st.caption(
        " | ".join(
            [
                f"output_dir={output_dir.as_posix()}",
                f"selected_experiments={len(selected_summaries)}",
            ]
        )
    )

    if page_mode == "汇总统计":
        render_summary_page(selected_summaries)
        return

    render_compare_page(
        selected_summaries=selected_summaries,
        rows_by_summary_key=rows_by_summary_key,
    )


if __name__ == "__main__":
    main()
