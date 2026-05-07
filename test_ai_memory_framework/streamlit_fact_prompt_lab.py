from __future__ import annotations

from pathlib import Path

import streamlit as st

from src.fact_prompt_lab.viewer import (
    build_directory_snapshot,
    build_case_comparison_text,
    build_export_text_for_case_ids,
    build_file_snapshot,
    build_fact_run_stats,
    collect_case_ids,
    discover_fact_run_summaries,
    filter_summaries,
    load_fact_run_results,
    sample_case_ids,
)


DEFAULT_RUNS_DIR = Path("outputs/prompt_lab/runs")


@st.cache_data(show_spinner=False)
def cached_discover_fact_run_summaries(summary_dir: str, snapshot: str) -> list:
    del snapshot
    return discover_fact_run_summaries(Path(summary_dir))


@st.cache_data(show_spinner=False)
def cached_load_fact_run_results(path: str, snapshot: str) -> list[dict]:
    del snapshot
    return load_fact_run_results(Path(path))


def main() -> None:
    st.set_page_config(page_title="Fact Prompt Lab", layout="wide")
    st.title("Fact Prompt Lab")
    st.caption("对比不同 prompt / model 在同一事实抽取 case 上的输出。")

    if st.sidebar.button("刷新缓存"):
        st.cache_data.clear()

    runs_dir = Path(st.sidebar.text_input("run summary 目录", value=DEFAULT_RUNS_DIR.as_posix()).strip())
    if not runs_dir.exists():
        st.error(f"目录不存在: {runs_dir}")
        return

    directory_snapshot = build_directory_snapshot(runs_dir)
    all_summaries = cached_discover_fact_run_summaries(runs_dir.as_posix(), directory_snapshot)
    if not all_summaries:
        st.warning(f"{runs_dir} 下没有可用的 run summary。")
        return

    prompt_names = sorted({summary.prompt_name for summary in all_summaries if summary.prompt_name})
    if not prompt_names:
        st.warning("没有可用的 prompt_name。")
        return
    selected_prompt_names = st.sidebar.multiselect(
        "prompt 版本",
        options=prompt_names,
        default=prompt_names,
    )
    if not selected_prompt_names:
        st.info("先在左侧选择至少一个 prompt 版本。")
        return

    prompt_filtered_summaries = filter_summaries(
        all_summaries,
        selected_prompt_names=set(selected_prompt_names),
    )
    model_names = sorted({summary.model_name for summary in prompt_filtered_summaries if summary.model_name})
    if not model_names:
        st.warning("当前 prompt 过滤下没有可用模型。")
        return
    selected_model_names = st.sidebar.multiselect(
        "模型",
        options=model_names,
        default=model_names,
    )
    if not selected_model_names:
        st.info("先在左侧选择至少一个模型。")
        return

    selected_summaries = filter_summaries(
        prompt_filtered_summaries,
        selected_prompt_names=set(selected_prompt_names),
        selected_model_names=set(selected_model_names),
    )
    rows_by_file = {
        summary.file_name: cached_load_fact_run_results(summary.results_file, build_file_snapshot(Path(summary.results_file)))
        for summary in selected_summaries
        if summary.results_file
    }
    available_case_ids = collect_case_ids(rows_by_file)
    if not available_case_ids:
        st.error("当前 prompt / model 过滤下没有可用 case。")
        return

    case_query = st.sidebar.text_input("case_id 模糊筛选", value="").strip()
    filtered_case_ids = [case_id for case_id in available_case_ids if case_query.lower() in case_id.lower()]
    if not filtered_case_ids:
        st.warning("当前筛选条件下没有 case。")
        return

    selected_case_id = st.sidebar.selectbox(f"case_id ({len(filtered_case_ids)})", options=filtered_case_ids, index=0)
    show_raw_response = st.sidebar.toggle("展示 raw_response", value=True)
    show_messages_json = st.sidebar.toggle("展示 messages JSON", value=False)
    export_sample_size = st.sidebar.number_input("导出样本数", min_value=1, max_value=max(1, len(filtered_case_ids)), value=min(10, len(filtered_case_ids)), step=1)
    export_shuffle_seed = st.sidebar.number_input("导出随机种子", min_value=0, value=42, step=1)

    st.subheader("实验摘要")
    meta_cols = st.columns(4)
    meta_cols[0].metric("prompt 数", len(selected_prompt_names))
    meta_cols[1].metric("模型数", len(selected_model_names))
    meta_cols[2].metric("匹配结果数", len(selected_summaries))
    meta_cols[3].metric("当前 case", selected_case_id)

    st.subheader("基础统计")
    stats_columns = st.columns(max(1, len(selected_summaries)))
    for column, summary in zip(stats_columns, selected_summaries, strict=False):
        rows = rows_by_file.get(summary.file_name, [])
        stats = build_fact_run_stats(rows, allowed_case_ids=set(filtered_case_ids))
        with column:
            st.markdown(f"**{summary.prompt_name or '-'}**")
            st.caption(f"{summary.model_name} | {summary.file_name}")
            metric_cols = st.columns(2)
            metric_cols[0].metric("case 数", stats["case_count"])
            metric_cols[1].metric("总 facts", stats["total_fact_count"])
            metric_cols = st.columns(2)
            metric_cols[0].metric("平均 facts/case", stats["avg_facts_per_case"])
            metric_cols[1].metric("非空 case", stats["non_empty_case_count"])
            metric_cols = st.columns(2)
            metric_cols[0].metric("平均长度", stats["avg_fact_length"])
            metric_cols[1].metric("中位长度", stats["median_fact_length"])
            st.caption(f"最短={stats['min_fact_length']} | 最长={stats['max_fact_length']}")
            with st.expander("fact 数分布", expanded=False):
                st.json(stats["fact_count_distribution"], expanded=False)
            with st.expander("fact 长度分桶", expanded=False):
                st.json(stats["fact_length_bucket_distribution"], expanded=False)

    case_rows = []
    for summary in selected_summaries:
        matched_row = _find_case_row(rows_by_file.get(summary.file_name, []), selected_case_id)
        if matched_row is not None:
            case_rows.append((summary, matched_row))

    if not case_rows:
        st.warning("当前 case 在选中的结果里没有命中。")
        return

    base_row = case_rows[0][1]
    st.subheader("输入上下文")
    st.code(base_row.get("input_text", ""), language="text")
    if show_messages_json:
        st.json(base_row.get("messages", []), expanded=False)

    st.subheader("自动拼接文本")
    st.code(build_case_comparison_text(base_row.get("input_text", ""), case_rows), language="text")

    st.subheader("导出给 AI 分析")
    sampled_case_ids = sample_case_ids(
        filtered_case_ids,
        sample_size=int(export_sample_size),
        shuffle_seed=int(export_shuffle_seed),
    )
    export_text = build_export_text_for_case_ids(sampled_case_ids, selected_summaries, rows_by_file)
    st.caption(f"随机抽样 case 数: {len(sampled_case_ids)} | seed={int(export_shuffle_seed)}")
    st.download_button(
        label="下载 TXT",
        data=export_text,
        file_name=f"fact_prompt_lab_export_seed_{int(export_shuffle_seed)}_n_{len(sampled_case_ids)}.txt",
        mime="text/plain",
    )
    with st.expander("导出预览", expanded=False):
        st.code(export_text, language="text")

    st.subheader("对比结果")
    columns = st.columns(len(case_rows))
    for column, (summary, row) in zip(columns, case_rows, strict=False):
        with column:
            st.markdown(f"**{summary.prompt_name or '-'}**")
            st.caption(f"{summary.model_name} | {summary.file_name}")
            facts = row.get("facts", [])
            fact_lengths = [len(str(fact)) for fact in facts]
            st.caption(f"fact_count={len(facts)} | fact_lengths={fact_lengths}")
            if facts:
                for fact in facts:
                    st.markdown(f"- {fact}")
            else:
                st.info("没有抽取出 facts。")
            st.caption(f"latency_ms={row.get('latency_ms', '-')}")
            usage = row.get("usage")
            if usage:
                st.json(usage, expanded=False)
            error = row.get("error")
            if error:
                st.error(error)
            if show_raw_response:
                with st.expander("raw_response", expanded=False):
                    st.code(str(row.get("raw_response", "")), language="json")


def _find_case_row(rows: list[dict], case_id: str) -> dict | None:
    for row in rows:
        if row.get("case_id") == case_id:
            return row
    return None


if __name__ == "__main__":
    main()
