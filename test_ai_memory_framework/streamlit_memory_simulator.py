from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any, Callable

import streamlit as st
from streamlit_local_storage import LocalStorage

from src.memory_simulator.viewer import (
    build_default_ai_user_text_ratio,
    build_memory_diff,
    build_export_text_for_case_ids,
    build_final_memory_snapshot,
    build_prompt_library,
    build_round_comparison_text,
    build_directory_snapshot,
    build_file_snapshot,
    build_round_stats,
    build_round_timeline,
    build_token_usage_table,
    build_usage_stats,
    collect_case_ids,
    collect_round_ids,
    discover_simulation_run_summaries,
    estimate_total_token_usage,
    filter_summaries,
    load_simulation_results,
    sample_case_ids,
)


DEFAULT_RUNS_DIR = Path("outputs/memory_simulator/runs")
LOCAL_STORAGE_COMPONENT_KEY = "memory_simulator_local_storage_component"
LOCAL_STORAGE_ITEM_KEY = "memory_simulator_ui_state_v1"
LOCAL_STORAGE_SESSION_CACHE_KEY = "_memory_simulator_browser_ui_state"
SUMMARY_CACHE_VERSION = "v2"


@st.cache_data(show_spinner=False)
def cached_discover_simulation_run_summaries(summary_dir: str, snapshot: str, cache_version: str) -> list:
    del snapshot
    del cache_version
    return discover_simulation_run_summaries(Path(summary_dir))


@st.cache_data(show_spinner=False)
def cached_load_simulation_results(path: str, snapshot: str) -> list[dict]:
    del snapshot
    return load_simulation_results(Path(path))


def load_persisted_ui_state() -> dict[str, Any]:
    raw_state = LocalStorage(key=LOCAL_STORAGE_COMPONENT_KEY).getItem(LOCAL_STORAGE_ITEM_KEY)
    if raw_state in (None, ""):
        return {}
    if isinstance(raw_state, str):
        try:
            parsed = json.loads(raw_state)
        except json.JSONDecodeError:
            return {}
        return parsed if isinstance(parsed, dict) else {}
    return raw_state if isinstance(raw_state, dict) else {}


def get_persisted_ui_state() -> dict[str, Any]:
    if LOCAL_STORAGE_SESSION_CACHE_KEY not in st.session_state:
        st.session_state[LOCAL_STORAGE_SESSION_CACHE_KEY] = load_persisted_ui_state()
    persisted_state = st.session_state.get(LOCAL_STORAGE_SESSION_CACHE_KEY, {})
    if not isinstance(persisted_state, dict):
        persisted_state = {}
        st.session_state[LOCAL_STORAGE_SESSION_CACHE_KEY] = persisted_state
    return persisted_state


def persist_ui_state_value(key: str, value: Any) -> None:
    persisted_state = get_persisted_ui_state()
    if persisted_state.get(key) == value:
        return
    persisted_state[key] = value
    LocalStorage(key=LOCAL_STORAGE_COMPONENT_KEY).setItem(
        LOCAL_STORAGE_ITEM_KEY,
        json.dumps(persisted_state, ensure_ascii=False),
        key=f"persist_{key}",
    )


def persistent_multiselect(
    container: object,
    label: str,
    options: list[str],
    *,
    key: str,
    default: list[str] | None = None,
) -> list[str]:
    normalized_options = list(options)
    normalized_default = [item for item in (default or []) if item in normalized_options]
    persisted_state = get_persisted_ui_state()
    persisted_value = persisted_state.get(key)
    persisted_values = persisted_value if isinstance(persisted_value, list) else normalized_default
    valid_persisted_values = [item for item in persisted_values if item in normalized_options]
    if isinstance(persisted_value, list):
        initial_values = valid_persisted_values if (valid_persisted_values or not persisted_value) else normalized_default
    else:
        initial_values = normalized_default
    if key not in st.session_state:
        st.session_state[key] = initial_values
    else:
        current_values = st.session_state.get(key, [])
        if not isinstance(current_values, list):
            current_values = []
        valid_current_values = [item for item in current_values if item in normalized_options]
        if valid_current_values or not current_values:
            st.session_state[key] = valid_current_values
        else:
            st.session_state[key] = initial_values
    selected_values = container.multiselect(label, options=normalized_options, default=st.session_state[key], key=key)
    persist_ui_state_value(key, selected_values)
    return selected_values


def persistent_selectbox(
    container: object,
    label: str,
    options: list,
    *,
    key: str,
    index: int = 0,
    format_func: Callable[[Any], str] | None = None,
):
    normalized_options = list(options)
    if not normalized_options:
        raise ValueError(f"{label} 缺少可选项")
    fallback_value = normalized_options[index]
    persisted_state = get_persisted_ui_state()
    persisted_value = persisted_state.get(key, fallback_value)
    initial_value = persisted_value if persisted_value in normalized_options else fallback_value
    if key not in st.session_state or st.session_state[key] not in normalized_options:
        st.session_state[key] = initial_value
    selectbox_kwargs = {
        "label": label,
        "options": normalized_options,
        "index": normalized_options.index(st.session_state[key]),
        "key": key,
    }
    if format_func is not None:
        selectbox_kwargs["format_func"] = format_func
    selected_value = container.selectbox(**selectbox_kwargs)
    persist_ui_state_value(key, selected_value)
    return selected_value


def persistent_radio(
    container: object,
    label: str,
    options: list[str],
    *,
    key: str,
    index: int = 0,
    horizontal: bool = False,
) -> str:
    normalized_options = list(options)
    fallback_value = normalized_options[index]
    persisted_state = get_persisted_ui_state()
    persisted_value = persisted_state.get(key, fallback_value)
    initial_value = persisted_value if persisted_value in normalized_options else fallback_value
    if key not in st.session_state or st.session_state[key] not in normalized_options:
        st.session_state[key] = initial_value
    selected_value = container.radio(
        label,
        options=normalized_options,
        index=normalized_options.index(st.session_state[key]),
        horizontal=horizontal,
        key=key,
    )
    persist_ui_state_value(key, selected_value)
    return selected_value


def count_words(text: str) -> int:
    normalized = str(text).strip()
    if not normalized:
        return 0
    tokens = re.findall(r"[\u4e00-\u9fff]|[A-Za-z0-9_]+(?:[-'][A-Za-z0-9_]+)*", normalized)
    return len(tokens)


def format_relative_path(path: Path) -> str:
    try:
        return path.resolve().relative_to(Path.cwd().resolve()).as_posix()
    except ValueError:
        return path.as_posix()


def get_summary_window_size(summary: object) -> int:
    raw_window_size = getattr(summary, "window_size", None)
    if isinstance(raw_window_size, int) and raw_window_size > 0:
        return raw_window_size
    ingest_mode = str(getattr(summary, "ingest_mode", "") or "").strip().lower()
    if ingest_mode.startswith("window_"):
        suffix = ingest_mode.removeprefix("window_")
        if suffix.isdigit():
            return int(suffix)
    return 10


def build_memory_compression_stats(rows: list[dict], *, case_id: str, memories: list[dict]) -> dict[str, float | int]:
    context_word_count = 0
    for item in build_round_timeline(rows, case_id=case_id):
        row = item["row"]
        context_word_count += count_words(str(row.get("input_text", "")).strip())

    memory_word_count = 0
    for memory in memories:
        memory_word_count += count_words(str(memory.get("text", "")).strip())

    compression_rate = 0.0
    if context_word_count > 0:
        compression_rate = memory_word_count / context_word_count
    return {
        "context_word_count": context_word_count,
        "memory_word_count": memory_word_count,
        "compression_rate": compression_rate,
    }


def main() -> None:
    st.set_page_config(page_title="Memory Simulator", layout="wide")
    st.title("Memory Simulator")
    st.caption("按轮回放 fact 提取、旧记忆、update 决策与 memory 演化，并分析不同 prompt / 后端的 token 消耗。")

    if st.sidebar.button("刷新缓存"):
        st.cache_data.clear()

    page_mode = persistent_radio(
        st.sidebar,
        "页面",
        ["记忆演化", "Token 分析", "Prompt 查看"],
        key="page_mode",
        index=0,
    )
    runs_dir = Path(
        st.sidebar.text_input(
            "run summary 目录",
            value=DEFAULT_RUNS_DIR.as_posix(),
            key="runs_dir",
        ).strip()
    )
    if not runs_dir.exists():
        st.error(f"目录不存在: {runs_dir}")
        return

    summaries = cached_discover_simulation_run_summaries(
        runs_dir.as_posix(),
        build_directory_snapshot(runs_dir),
        SUMMARY_CACHE_VERSION,
    )
    if not summaries:
        st.warning(f"{runs_dir} 下没有可用的 run summary。")
        return

    data_sources = sorted({summary.data_source for summary in summaries if getattr(summary, "data_source", "").strip()})
    selected_data_sources = persistent_multiselect(
        st.sidebar,
        "数据源",
        data_sources,
        key="selected_data_sources",
        default=data_sources,
    )
    if not selected_data_sources:
        st.info("先选择至少一个数据源。")
        return

    source_filtered = filter_summaries(summaries, selected_data_sources=set(selected_data_sources))
    fact_prompt_names = sorted({summary.fact_prompt_name for summary in source_filtered if summary.fact_prompt_name})
    selected_fact_prompt_names = persistent_multiselect(
        st.sidebar,
        "fact prompt 版本",
        fact_prompt_names,
        key="selected_fact_prompt_names",
        default=fact_prompt_names,
    )
    if not selected_fact_prompt_names:
        st.info("先选择至少一个 fact prompt。")
        return

    fact_filtered = filter_summaries(
        source_filtered,
        selected_data_sources=set(selected_data_sources),
        selected_fact_prompt_names=set(selected_fact_prompt_names),
    )
    update_prompt_names = sorted({summary.update_prompt_name for summary in fact_filtered if summary.update_prompt_name})
    selected_update_prompt_names = persistent_multiselect(
        st.sidebar,
        "update prompt 版本",
        update_prompt_names,
        key="selected_update_prompt_names",
        default=update_prompt_names,
    )
    if not selected_update_prompt_names:
        st.info("先选择至少一个 update prompt。")
        return

    update_filtered = filter_summaries(
        fact_filtered,
        selected_data_sources=set(selected_data_sources),
        selected_fact_prompt_names=set(selected_fact_prompt_names),
        selected_update_prompt_names=set(selected_update_prompt_names),
    )
    model_names = sorted({summary.model_name for summary in update_filtered if summary.model_name})
    selected_model_names = persistent_multiselect(
        st.sidebar,
        "模型",
        model_names,
        key="selected_model_names",
        default=model_names,
    )
    if not selected_model_names:
        st.info("先选择至少一个模型。")
        return

    model_filtered = filter_summaries(
        update_filtered,
        selected_data_sources=set(selected_data_sources),
        selected_fact_prompt_names=set(selected_fact_prompt_names),
        selected_update_prompt_names=set(selected_update_prompt_names),
        selected_model_names=set(selected_model_names),
    )
    window_sizes = sorted({get_summary_window_size(summary) for summary in model_filtered})
    selected_window_sizes = persistent_multiselect(
        st.sidebar,
        "window size",
        window_sizes,
        key="selected_window_sizes",
        default=window_sizes,
    )
    if not selected_window_sizes:
        st.info("先选择至少一个 window size。")
        return

    selected_summaries = filter_summaries(
        model_filtered,
        selected_data_sources=set(selected_data_sources),
        selected_fact_prompt_names=set(selected_fact_prompt_names),
        selected_update_prompt_names=set(selected_update_prompt_names),
        selected_model_names=set(selected_model_names),
        selected_window_sizes={int(item) for item in selected_window_sizes},
    )

    st.caption(f"当前数据源: {', '.join(selected_data_sources)}")

    with st.expander(f"当前 run summary 文件 ({len(selected_summaries)})", expanded=False):
        for summary in selected_summaries:
            st.code(format_relative_path(summary.path), language="text")

    rows_by_file = {
        summary.file_name: cached_load_simulation_results(summary.results_file, build_file_snapshot(Path(summary.results_file)))
        for summary in selected_summaries
        if summary.results_file
    }

    if page_mode == "Token 分析":
        render_token_analysis_page(selected_summaries, rows_by_file)
        return

    if page_mode == "Prompt 查看":
        render_prompt_page(selected_summaries, rows_by_file)
        return

    render_memory_evolution_page(selected_summaries, rows_by_file)


def render_token_analysis_page(selected_summaries: list[object], rows_by_file: dict[str, list[dict]]) -> None:
    if not selected_summaries:
        st.warning("当前筛选条件下没有 run。")
        return

    token_rows = build_token_usage_table(selected_summaries, rows_by_file)
    if not token_rows:
        st.warning("当前筛选条件下没有 token 数据。")
        return

    st.subheader("现有数据统计")
    default_ai_user_text_ratio = build_default_ai_user_text_ratio(rows_by_file)
    total_runs = len(token_rows)
    success_runs = sum(1 for row in token_rows if row["error_count"] == 0)
    total_prompt_tokens = sum(int(row["prompt_tokens"]) for row in token_rows)
    total_completion_tokens = sum(int(row["completion_tokens"]) for row in token_rows)
    total_tokens = sum(int(row["total_tokens"]) for row in token_rows)
    metric_cols = st.columns(5)
    metric_cols[0].metric("run 数", total_runs)
    metric_cols[1].metric("无报错 run", success_runs)
    metric_cols[2].metric("默认顾问/用户文本长度比", f"{default_ai_user_text_ratio:.3f}")
    metric_cols[3].metric("总 prompt tokens", f"{total_prompt_tokens:,}")
    metric_cols[4].metric("总 completion tokens", f"{total_completion_tokens:,}")
    st.caption(f"当前筛选下总 token={total_tokens:,}")

    only_success_runs = st.checkbox("只看无报错 run", value=False)
    display_rows = [row for row in token_rows if (not only_success_runs or row["error_count"] == 0)]
    if not display_rows:
        st.info("没有符合条件的 run。")
        return

    st.dataframe(
        [
            {
                "fact_prompt": row["fact_prompt_name"],
                "update_prompt": row["update_prompt_name"],
                "model": row["model_name"],
                "window_size": row["window_size"],
                "rounds": row["round_count"],
                "cases": row["case_count"],
                "errors": row["error_count"],
                "messages": row["message_count"],
                "ai/user_msg": round(float(row["avg_ai_user_ratio"]), 3),
                "ai/user_text": round(float(row["avg_ai_user_text_ratio"]), 3),
                "prompt_tokens": row["prompt_tokens"],
                "completion_tokens": row["completion_tokens"],
                "total_tokens": row["total_tokens"],
                "avg_total/round": round(float(row["avg_total_tokens_per_round"]), 2),
                "avg_total/case": round(float(row["avg_total_tokens_per_case"]), 2),
                "avg_msgs/round": round(float(row["avg_messages_per_round"]), 2),
                "avg_user_chars": round(float(row["avg_user_chars_per_message"]), 2),
                "avg_ai_chars": round(float(row["avg_ai_chars_per_message"]), 2),
            }
            for row in display_rows
        ],
        use_container_width=True,
        hide_index=True,
    )

    st.subheader("Token 估算器")
    estimator_options = [
        (
            f"{row['fact_prompt_name']} | {row['update_prompt_name']} | {row['model_name']}"
            f" | rounds={row['round_count']} | errors={row['error_count']}"
        )
        for row in display_rows
    ]
    selected_index = persistent_selectbox(
        st,
        "基准组合",
        list(range(len(display_rows))),
        key="token_baseline_index",
        index=0,
        format_func=lambda idx: estimator_options[idx],
    )
    baseline_row = display_rows[int(selected_index)]

    input_cols = st.columns(3)
    ai_user_text_ratio = input_cols[0].number_input(
        "顾问/用户文本长度比例",
        min_value=0.0,
        value=float(round(default_ai_user_text_ratio, 4)),
        step=0.1,
    )
    total_message_count = input_cols[1].number_input(
        "累计消息数量",
        min_value=1,
        value=max(1, int(baseline_row["message_count"])),
        step=1,
    )
    conversation_count = input_cols[2].number_input(
        "conversation 数量",
        min_value=1,
        value=max(1, int(baseline_row["case_count"])),
        step=1,
    )
    estimate = estimate_total_token_usage(
        baseline_row,
        ai_user_text_ratio=float(ai_user_text_ratio),
        total_message_count=int(total_message_count),
        conversation_count=int(conversation_count),
    )

    st.caption("估算规则：轮次数按当前组合的平均 messages/round 推算；prompt tokens 会按顾问/用户文本长度比例对应的平均消息长度做缩放；completion tokens 按当前组合平均 completion/round 推算。")
    metric_cols = st.columns(4)
    metric_cols[0].metric("估算 user 消息", f"{estimate['estimated_user_messages']:.1f}")
    metric_cols[1].metric("估算 AI 消息", f"{estimate['estimated_ai_messages']:.1f}")
    metric_cols[2].metric("估算总轮次", f"{estimate['estimated_round_count']:.2f}")
    metric_cols[3].metric("每个 conversation 轮次", f"{estimate['estimated_rounds_per_conversation']:.2f}")

    metric_cols = st.columns(4)
    metric_cols[0].metric("估算 prompt tokens", f"{estimate['estimated_prompt_tokens']:.0f}")
    metric_cols[1].metric("估算 completion tokens", f"{estimate['estimated_completion_tokens']:.0f}")
    metric_cols[2].metric("估算 total tokens", f"{estimate['estimated_total_tokens']:.0f}")
    metric_cols[3].metric("比例缩放系数", f"{estimate['ratio_scale']:.3f}")

    with st.expander("估算明细", expanded=False):
        st.json(
            {
                "baseline": {
                    "fact_prompt_name": baseline_row["fact_prompt_name"],
                    "update_prompt_name": baseline_row["update_prompt_name"],
                    "model_name": baseline_row["model_name"],
                    "avg_messages_per_round": baseline_row["avg_messages_per_round"],
                    "avg_prompt_tokens_per_round": baseline_row["avg_prompt_tokens_per_round"],
                    "avg_completion_tokens_per_round": baseline_row["avg_completion_tokens_per_round"],
                    "avg_ai_user_ratio": baseline_row["avg_ai_user_ratio"],
                    "avg_ai_user_text_ratio": baseline_row["avg_ai_user_text_ratio"],
                    "avg_user_chars_per_message": baseline_row["avg_user_chars_per_message"],
                    "avg_ai_chars_per_message": baseline_row["avg_ai_chars_per_message"],
                },
                "estimate": estimate,
            },
            expanded=False,
        )


def render_memory_evolution_page(selected_summaries: list[object], rows_by_file: dict[str, list[dict]]) -> None:
    if not selected_summaries:
        st.warning("当前筛选条件下没有 run。")
        return
    fact_prompt_count = len({summary.fact_prompt_name for summary in selected_summaries if summary.fact_prompt_name})
    update_prompt_count = len({summary.update_prompt_name for summary in selected_summaries if summary.update_prompt_name})
    model_count = len({summary.model_name for summary in selected_summaries if summary.model_name})

    all_case_ids = collect_case_ids(rows_by_file)
    if not all_case_ids:
        st.warning("当前筛选条件下没有 case。")
        return
    common_case_ids: list[str] = []
    if selected_summaries:
        case_sets = []
        for summary in selected_summaries:
            rows = rows_by_file.get(summary.file_name, [])
            case_sets.append({str(row.get("case_id", "")).strip() for row in rows if str(row.get("case_id", "")).strip()})
        if case_sets:
            common_case_ids = sorted(set.intersection(*case_sets))
    case_scope_options = ["公共 case", "全部 case"] if len(selected_summaries) > 1 else ["全部 case"]
    default_case_scope = "公共 case" if "公共 case" in case_scope_options else "全部 case"
    selected_case_scope = persistent_radio(
        st.sidebar,
        "case 范围",
        case_scope_options,
        key="selected_case_scope",
        index=case_scope_options.index(default_case_scope),
    )
    if selected_case_scope == "公共 case":
        available_case_ids = common_case_ids
        if not available_case_ids:
            st.warning("当前选中的 run 没有公共 case，无法横向对比。请改成“全部 case”，或统一采样参数后重跑。")
            return
    else:
        available_case_ids = all_case_ids

    case_query = st.sidebar.text_input("case_id 模糊筛选", value="").strip()
    filtered_case_ids = [case_id for case_id in available_case_ids if case_query.lower() in case_id.lower()]
    if not filtered_case_ids:
        st.warning("当前筛选条件下没有 case。")
        return
    selected_case_id = persistent_selectbox(
        st.sidebar,
        f"case_id ({len(filtered_case_ids)})",
        filtered_case_ids,
        key="selected_case_id",
        index=0,
    )

    available_round_ids = sorted({round_id for rows in rows_by_file.values() for round_id in collect_round_ids(rows, case_id=selected_case_id)})
    if not available_round_ids:
        st.warning("当前 case 没有 round 数据。")
        return
    view_mode = persistent_radio(
        st.sidebar,
        "视图模式",
        ["按轮回放", "单轮对比"],
        key="view_mode",
        index=0,
    )
    selected_round_index = None
    if view_mode == "单轮对比":
        selected_round_index = persistent_selectbox(
            st.sidebar,
            "round",
            available_round_ids,
            key="selected_round_index",
            index=0,
        )
    show_raw_response = st.sidebar.toggle("展示原始响应", value=True)
    show_prompt_text = st.sidebar.toggle("展示 update prompt", value=False)
    show_memory_json = st.sidebar.toggle("展示完整 memory JSON", value=False)
    export_sample_size = st.sidebar.number_input("导出样本数", min_value=1, max_value=max(1, len(filtered_case_ids)), value=min(5, len(filtered_case_ids)), step=1)
    export_shuffle_seed = st.sidebar.number_input("导出随机种子", min_value=0, value=42, step=1)

    st.subheader("实验摘要")
    meta_cols = st.columns(4)
    meta_cols[0].metric("fact prompt 数", fact_prompt_count)
    meta_cols[1].metric("update prompt 数", update_prompt_count)
    meta_cols[2].metric("模型数", model_count)
    meta_cols[3].metric("round 数", len(available_round_ids))
    if len(selected_summaries) > 1:
        st.caption(f"公共 case 数: {len(common_case_ids)} | 当前 case 范围: {selected_case_scope}")

    st.subheader("基础统计")
    stats_columns = st.columns(max(1, len(selected_summaries)))
    for column, summary in zip(stats_columns, selected_summaries, strict=False):
        rows = rows_by_file.get(summary.file_name, [])
        stats = build_round_stats(rows, case_id=selected_case_id)
        with column:
            st.markdown(f"**{summary.fact_prompt_name}**")
            st.caption(
                f"{summary.update_prompt_name} | {summary.model_name} | "
                f"window_size={get_summary_window_size(summary)}"
            )
            metric_cols = st.columns(2)
            metric_cols[0].metric("round 数", stats["round_count"])
            metric_cols[1].metric("facts", stats["total_fact_count"])
            metric_cols = st.columns(2)
            metric_cols[0].metric("actions", stats["total_action_count"])
            metric_cols[1].metric("errors", stats["error_count"])
            metric_cols = st.columns(2)
            metric_cols[0].metric("prompt tokens", stats["prompt_tokens"])
            metric_cols[1].metric("completion tokens", stats["completion_tokens"])
            st.caption(f"total_tokens={stats['total_tokens']} | usage_rows={stats['usage_row_count']}")

    base_row = _find_first_case_row(rows_by_file, selected_case_id)
    if base_row is None:
        st.warning("当前 case 没有可展示数据。")
        return
    st.subheader("当前 Case 总览")
    raw_bot_prompt = base_row.get("bot_prompt")
    bot_prompt = "" if raw_bot_prompt is None else str(raw_bot_prompt).strip()
    with st.expander("bot_prompt", expanded=False):
        if bot_prompt:
            st.code(bot_prompt, language="text")
        else:
            st.info("当前 case 没有 bot_prompt。")
    st.code(base_row.get("input_text", ""), language="text")
    with st.expander("Round 1 messages", expanded=False):
        st.json(base_row.get("messages", []), expanded=False)

    st.subheader("导出给 AI 分析")
    sampled_case_ids = sample_case_ids(filtered_case_ids, sample_size=int(export_sample_size), shuffle_seed=int(export_shuffle_seed))
    sampled_export_text = build_export_text_for_case_ids(sampled_case_ids, selected_summaries, rows_by_file)
    current_case_export_text = build_export_text_for_case_ids([selected_case_id], selected_summaries, rows_by_file)
    export_columns = st.columns(2)
    with export_columns[0]:
        st.caption(f"随机抽样 case 数: {len(sampled_case_ids)} | seed={int(export_shuffle_seed)}")
        st.download_button(
            label="下载随机样本 TXT",
            data=sampled_export_text,
            file_name=f"memory_simulator_export_seed_{int(export_shuffle_seed)}_n_{len(sampled_case_ids)}.txt",
            mime="text/plain",
        )
        with st.expander("随机样本导出预览", expanded=False):
            st.code(sampled_export_text, language="text")
    with export_columns[1]:
        st.caption(f"当前 case_id: {selected_case_id}")
        st.download_button(
            label="下载当前 case TXT",
            data=current_case_export_text,
            file_name=f"memory_simulator_case_{selected_case_id}.txt",
            mime="text/plain",
        )
        with st.expander("当前 case 导出预览", expanded=False):
            st.code(current_case_export_text, language="text")

    if view_mode == "按轮回放":
        st.subheader("多轮演化回放")
        for round_index in available_round_ids:
            st.markdown(f"### Round {round_index}")
            matched_rows: list[tuple[object, dict]] = []
            for summary in selected_summaries:
                row = _find_case_round_row(rows_by_file.get(summary.file_name, []), selected_case_id, round_index)
                if row is not None:
                    matched_rows.append((summary, row))
            if not matched_rows:
                st.info(f"Round {round_index} 没有命中结果。")
                continue
            round_input_text = str(matched_rows[0][1].get("input_text", "")).strip()
            st.markdown("**Round 输入上下文**")
            st.code(round_input_text, language="text")
            with st.expander("展开自动拼接文本", expanded=False):
                st.code(build_round_comparison_text(round_input_text, matched_rows), language="text")
            columns = st.columns(len(matched_rows))
            for column, (summary, row) in zip(columns, matched_rows, strict=False):
                with column:
                    _render_round_card(
                        summary=summary,
                        row=row,
                        show_raw_response=show_raw_response,
                        show_prompt_text=show_prompt_text,
                        show_memory_json=show_memory_json,
                    )
    else:
        st.subheader(f"单轮对比: Round {selected_round_index}")
        matched_rows = []
        for summary in selected_summaries:
            row = _find_case_round_row(rows_by_file.get(summary.file_name, []), selected_case_id, selected_round_index)
            if row is not None:
                matched_rows.append((summary, row))
        if not matched_rows:
            st.warning("当前 case / round 在所选结果里没有命中。")
            return
        round_input_text = str(matched_rows[0][1].get("input_text", "")).strip()
        st.markdown("**Round 输入上下文**")
        st.code(round_input_text, language="text")
        with st.expander("展开自动拼接文本", expanded=False):
            st.code(build_round_comparison_text(round_input_text, matched_rows), language="text")
        columns = st.columns(len(matched_rows))
        for column, (summary, row) in zip(columns, matched_rows, strict=False):
            with column:
                _render_round_card(
                    summary=summary,
                    row=row,
                    show_raw_response=show_raw_response,
                    show_prompt_text=show_prompt_text,
                    show_memory_json=show_memory_json,
                )

    st.subheader("最终记忆库")
    final_snapshots: list[tuple[object, dict]] = []
    for summary in selected_summaries:
        snapshot = build_final_memory_snapshot(rows_by_file.get(summary.file_name, []), case_id=selected_case_id)
        if snapshot is not None:
            final_snapshots.append((summary, snapshot))
    if not final_snapshots:
        st.info("当前 case 没有可展示的最终记忆库。")
        return
    columns = st.columns(len(final_snapshots))
    for column, (summary, snapshot) in zip(columns, final_snapshots, strict=False):
        with column:
            st.markdown(f"**{summary.fact_prompt_name}**")
            st.caption(f"{summary.update_prompt_name} | {summary.model_name}")
            memories = snapshot["memories"]
            compression_stats = build_memory_compression_stats(
                rows_by_file.get(summary.file_name, []),
                case_id=selected_case_id,
                memories=memories,
            )
            st.caption(
                f"final_round={snapshot['round_index']} | "
                f"memory_count={len(memories)} | "
                f"context_words={compression_stats['context_word_count']} | "
                f"memory_words={compression_stats['memory_word_count']}"
            )
            st.metric("记忆压缩率", f"{float(compression_stats['compression_rate']):.2%}")
            if memories:
                for memory in memories:
                    memory_id = str(memory.get("id", "")).strip()
                    memory_text = str(memory.get("text", "")).strip()
                    st.markdown(f"- `{memory_id}` {memory_text}")
            else:
                st.info("最终没有保留 memory。")


def render_prompt_page(selected_summaries: list[object], rows_by_file: dict[str, list[dict]]) -> None:
    if not selected_summaries:
        st.warning("当前筛选条件下没有 run。")
        return

    prompt_library = build_prompt_library(selected_summaries, rows_by_file)
    if not prompt_library:
        st.warning("当前筛选条件下没有可展示的 prompt 数据。")
        return

    st.subheader("Prompt 清单")
    st.dataframe(
        [
            {
                "fact_prompt": entry["fact_prompt_name"],
                "fact_prompt_file": entry["fact_prompt_file"],
                "update_prompt": entry["update_prompt_name"],
                "update_prompt_file": entry["update_prompt_file"],
                "source_run_file": entry["source_run_file"],
            }
            for entry in prompt_library
        ],
        use_container_width=True,
        hide_index=True,
    )

    selected_prompt_index = persistent_selectbox(
        st,
        "选择 prompt 组合",
        list(range(len(prompt_library))),
        key="selected_prompt_index",
        index=0,
        format_func=lambda idx: (
            f"{prompt_library[idx]['fact_prompt_name']} | "
            f"{prompt_library[idx]['update_prompt_name']}"
        ),
    )
    selected_entry = prompt_library[int(selected_prompt_index)]
    update_view_mode = persistent_radio(
        st,
        "update prompt 展示模式",
        ["核心部分", "完整 prompt"],
        key="update_view_mode",
        index=0,
        horizontal=True,
    )

    left_col, right_col = st.columns(2)
    with left_col:
        st.markdown("**Fact Prompt**")
        st.caption(selected_entry["fact_prompt_file"] or "未记录 fact prompt 文件")
        fact_prompt_text = str(selected_entry["fact_prompt_text"] or "").strip()
        if fact_prompt_text:
            st.code(fact_prompt_text, language="text")
        else:
            st.info("当前没有 fact prompt 文本。")

    with right_col:
        st.markdown("**Update Prompt**")
        st.caption(selected_entry["update_prompt_file"] or "未记录 update prompt 文件")
        if update_view_mode == "核心部分":
            prompt_text = str(selected_entry["update_prompt_core_text"] or "").strip()
        else:
            prompt_text = str(selected_entry["update_prompt_full_text"] or "").strip()
        if prompt_text:
            st.code(prompt_text, language="text")
        else:
            st.info("当前没有 update prompt 文本。")


def _find_case_round_row(rows: list[dict], case_id: str, round_index: int) -> dict | None:
    for row in rows:
        if row.get("case_id") == case_id and int(row.get("round_index", 0)) == round_index:
            return row
    return None


def _find_first_case_row(rows_by_file: dict[str, list[dict]], case_id: str) -> dict | None:
    for rows in rows_by_file.values():
        timeline = build_round_timeline(rows, case_id=case_id)
        if timeline:
            return timeline[0]["row"]
    return None


def _render_round_card(
    *,
    summary: object,
    row: dict,
    show_raw_response: bool,
    show_prompt_text: bool,
    show_memory_json: bool,
) -> None:
    st.markdown(f"**{summary.fact_prompt_name}**")
    st.caption(f"{summary.update_prompt_name} | {summary.model_name}")
    metric_cols = st.columns(3)
    metric_cols[0].metric("facts", len(row.get("facts", [])))
    metric_cols[1].metric("actions", len(row.get("actions", [])))
    metric_cols[2].metric("memory_after", len(row.get("memory_after", [])))
    usage = build_usage_stats([row])
    metric_cols = st.columns(3)
    metric_cols[0].metric("prompt tokens", usage["prompt_tokens"])
    metric_cols[1].metric("completion tokens", usage["completion_tokens"])
    metric_cols[2].metric("total tokens", usage["total_tokens"])

    st.markdown("**Facts**")
    facts = row.get("facts", [])
    if facts:
        for fact in facts:
            st.markdown(f"- {fact}")
    elif not row.get("error"):
        st.info("本轮 fact 为空，server 已跳过 update 阶段（no-op）。")
    else:
        st.info("没有抽取出 facts。")

    st.markdown("**召回旧记忆**")
    st.json(row.get("retrieved_old_memories", []), expanded=False)

    anchor_after = row.get("anchor_after")
    st.markdown("**Anchor Memory**")
    if isinstance(anchor_after, dict) and anchor_after.get("anchor_content"):
        st.code(str(anchor_after["anchor_content"]), language="text")
    else:
        st.info("本轮没有 anchor memory。")

    st.markdown("**Actions**")
    st.json(row.get("actions", []), expanded=False)

    memory_diff = build_memory_diff(row.get("memory_before", []), row.get("memory_after", []))
    st.markdown("**Memory Diff**")
    _render_memory_diff(memory_diff)

    if show_memory_json:
        with st.expander("memory_before", expanded=False):
            st.json(row.get("memory_before", []), expanded=False)
        with st.expander("memory_after", expanded=False):
            st.json(row.get("memory_after", []), expanded=False)

    if show_raw_response:
        with st.expander("fact_raw_response", expanded=False):
            st.code(str(row.get("fact_raw_response", "")), language="json")
        with st.expander("update_raw_response", expanded=False):
            st.code(str(row.get("update_raw_response", "")), language="json")
    if show_prompt_text:
        with st.expander("update_prompt_text", expanded=False):
            st.code(str(row.get("update_prompt_text", "")), language="text")
    if row.get("error"):
        st.error(str(row["error"]))


def _render_memory_diff(memory_diff: dict) -> None:
    if not memory_diff["added"] and not memory_diff["updated"] and not memory_diff["deleted"]:
        st.info("这一轮没有 memory 变更。")
        return

    if memory_diff["added"]:
        st.markdown("新增")
        for item in memory_diff["added"]:
            st.code(str(item["after"].get("text", "")), language="text")

    if memory_diff["updated"]:
        st.markdown("更新")
        for item in memory_diff["updated"]:
            before_text = str(item["before"].get("text", ""))
            after_text = str(item["after"].get("text", ""))
            st.code(f"- {before_text}\n+ {after_text}", language="diff")

    if memory_diff["deleted"]:
        st.markdown("删除")
        for item in memory_diff["deleted"]:
            st.code(str(item["before"].get("text", "")), language="text")


if __name__ == "__main__":
    main()
