from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import streamlit as st


DEFAULT_OUTPUT_DIR = Path("outputs/debug")
COMPARE_PREFIX = "compare__"
BATCH_PREFIX = "compare_batch__"
EXPORT_SECTION_OPTIONS = [
    "input_text",
    "messages",
    "facts",
    "resolved_actions",
    "memory_before_after",
    "anchor_before",
    "anchor_after",
    "raw_response",
]


def load_json(path: Path) -> dict[str, Any]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    return payload if isinstance(payload, dict) else {}


def build_directory_snapshot(path: Path) -> str:
    if not path.exists():
        return "missing"
    parts: list[str] = []
    for item in sorted(path.glob("*.json")):
        stat = item.stat()
        parts.append(f"{item.name}:{stat.st_mtime_ns}:{stat.st_size}")
    return "|".join(parts)


@st.cache_data(show_spinner=False)
def discover_compare_files(output_dir: str, snapshot: str) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    del snapshot
    compare_rows: list[dict[str, Any]] = []
    batch_rows: list[dict[str, Any]] = []
    root = Path(output_dir)
    for path in sorted(root.glob("*.json"), reverse=True):
        payload = load_json(path)
        payload["_path"] = path.as_posix()
        payload["_file_name"] = path.name
        if path.name.startswith(BATCH_PREFIX):
            batch_rows.append(payload)
        elif path.name.startswith(COMPARE_PREFIX):
            compare_rows.append(payload)
    compare_rows.sort(key=lambda item: str(item.get("generated_at", "")), reverse=True)
    batch_rows.sort(key=lambda item: str(item.get("generated_at", "")), reverse=True)
    return compare_rows, batch_rows


def format_compare_label(payload: dict[str, Any]) -> str:
    generated_at = str(payload.get("generated_at", "")).replace("T", " ").replace("+00:00", "Z")
    conversation_id = str(payload.get("conversation_id", "")).strip()
    round_count = len(payload.get("rounds", []) or [])
    return f"{generated_at} | {conversation_id} | rounds={round_count}"


def format_batch_label(payload: dict[str, Any]) -> str:
    generated_at = str(payload.get("generated_at", "")).replace("T", " ").replace("+00:00", "Z")
    size = int(payload.get("max_size", 0) or 0)
    seed = payload.get("seed")
    return f"{generated_at} | size={size} | seed={seed}"


def build_batch_compare_path_set(batch_payload: dict[str, Any]) -> set[str]:
    compare_files = batch_payload.get("compare_files")
    if not isinstance(compare_files, list):
        return set()
    return {str(item).strip() for item in compare_files if str(item).strip()}


def normalize_text(value: Any) -> str:
    return str(value or "").strip().lower()


def is_match_text(query: str, candidate: Any) -> bool:
    normalized_query = normalize_text(query)
    if not normalized_query:
        return True
    return normalized_query in normalize_text(candidate)


def extract_fact_request_user_prompt(llm_snapshot: dict[str, Any] | None) -> str:
    if not isinstance(llm_snapshot, dict):
        return ""
    fact_log_row = llm_snapshot.get("fact_log_row")
    if not isinstance(fact_log_row, dict):
        return ""
    request_payload = fact_log_row.get("request")
    if not isinstance(request_payload, dict):
        return ""
    messages = request_payload.get("messages")
    if not isinstance(messages, list):
        return ""
    for message in messages:
        if not isinstance(message, dict):
            continue
        if str(message.get("role", "")).strip() == "user":
            return str(message.get("content", "")).strip()
    return ""


def extract_memory_texts(response_payload: dict[str, Any] | None) -> list[str]:
    if not isinstance(response_payload, dict):
        return []
    memories = response_payload.get("memories")
    if not isinstance(memories, list):
        return []
    return [str(item.get("content", "")).strip() for item in memories if isinstance(item, dict) and str(item.get("content", "")).strip()]


def extract_scope_texts(round_payload: dict[str, Any], left_label: str, right_label: str) -> dict[str, str]:
    left_payload = round_payload.get(left_label) if isinstance(round_payload.get(left_label), dict) else {}
    right_payload = round_payload.get(right_label) if isinstance(round_payload.get(right_label), dict) else {}
    left_snapshot = left_payload.get("llm_snapshot") if isinstance(left_payload.get("llm_snapshot"), dict) else {}
    right_snapshot = right_payload.get("llm_snapshot") if isinstance(right_payload.get("llm_snapshot"), dict) else {}

    texts = {
        "round_input": json.dumps(
            {
                "input_text": str(round_payload.get("input_text", "")).strip(),
                "messages": round_payload.get("messages"),
            },
            ensure_ascii=False,
            sort_keys=True,
        ),
        "facts": json.dumps(
            {
                left_label: left_snapshot.get("facts", []),
                right_label: right_snapshot.get("facts", []),
            },
            ensure_ascii=False,
            sort_keys=True,
        ),
        "resolved_actions": json.dumps(
            {
                left_label: left_snapshot.get("resolved_actions", []),
                right_label: right_snapshot.get("resolved_actions", []),
            },
            ensure_ascii=False,
            sort_keys=True,
        ),
        "memory": json.dumps(
            {
                left_label: {
                    "before": extract_memory_texts(left_payload.get("memory_before_response")),
                    "after": extract_memory_texts(left_payload.get("memory_after_response")),
                },
                right_label: {
                    "before": extract_memory_texts(right_payload.get("memory_before_response")),
                    "after": extract_memory_texts(right_payload.get("memory_after_response")),
                },
            },
            ensure_ascii=False,
            sort_keys=True,
        ),
        "anchors": json.dumps(
            {
                left_label: {
                    "anchor_before": left_payload.get("anchor_before"),
                    "anchor_after": left_payload.get("anchor_after"),
                },
                right_label: {
                    "anchor_before": right_payload.get("anchor_before"),
                    "anchor_after": right_payload.get("anchor_after"),
                },
            },
            ensure_ascii=False,
            sort_keys=True,
        ),
        "raw_response": json.dumps(
            {
                left_label: left_snapshot.get("update_raw_response", ""),
                right_label: right_snapshot.get("update_raw_response", ""),
            },
            ensure_ascii=False,
            sort_keys=True,
        ),
    }
    texts["all"] = "\n".join(texts.values())
    return texts


def filter_rounds(
    *,
    rounds: list[dict[str, Any]],
    query: str,
    scopes: list[str],
    left_label: str,
    right_label: str,
) -> tuple[list[dict[str, Any]], list[int]]:
    normalized_query = normalize_text(query)
    if not normalized_query:
        return rounds, [int(item.get("round_index", 0) or 0) for item in rounds if isinstance(item, dict)]

    selected_scopes = scopes or ["all"]
    filtered: list[dict[str, Any]] = []
    matched_round_ids: list[int] = []
    for round_payload in rounds:
        if not isinstance(round_payload, dict):
            continue
        scope_texts = extract_scope_texts(round_payload, left_label=left_label, right_label=right_label)
        if any(normalized_query in normalize_text(scope_texts.get(scope, "")) for scope in selected_scopes):
            filtered.append(round_payload)
            matched_round_ids.append(int(round_payload.get("round_index", 0) or 0))
    return filtered, matched_round_ids


def build_llm_export_payload(
    *,
    selected_compare: dict[str, Any],
    rounds: list[dict[str, Any]],
    left_label: str,
    right_label: str,
) -> dict[str, Any]:
    export_rounds: list[dict[str, Any]] = []
    for round_payload in rounds:
        if not isinstance(round_payload, dict):
            continue
        left_payload = round_payload.get(left_label) if isinstance(round_payload.get(left_label), dict) else {}
        right_payload = round_payload.get(right_label) if isinstance(round_payload.get(right_label), dict) else {}
        left_snapshot = left_payload.get("llm_snapshot") if isinstance(left_payload.get("llm_snapshot"), dict) else {}
        right_snapshot = right_payload.get("llm_snapshot") if isinstance(right_payload.get("llm_snapshot"), dict) else {}
        export_rounds.append(
            {
                "round_index": int(round_payload.get("round_index", 0) or 0),
                "input_text": str(round_payload.get("input_text", "")).strip(),
                "messages": round_payload.get("messages"),
                left_label: {
                    "facts": left_snapshot.get("facts", []),
                    "resolved_actions": left_snapshot.get("resolved_actions", []),
                    "memory_before": extract_memory_texts(left_payload.get("memory_before_response")),
                    "memory_after": extract_memory_texts(left_payload.get("memory_after_response")),
                    "anchor_before": left_payload.get("anchor_before"),
                    "anchor_after": left_payload.get("anchor_after"),
                    "update_raw_response": str(left_snapshot.get("update_raw_response", "")).strip(),
                },
                right_label: {
                    "facts": right_snapshot.get("facts", []),
                    "resolved_actions": right_snapshot.get("resolved_actions", []),
                    "memory_before": extract_memory_texts(right_payload.get("memory_before_response")),
                    "memory_after": extract_memory_texts(right_payload.get("memory_after_response")),
                    "anchor_before": right_payload.get("anchor_before"),
                    "anchor_after": right_payload.get("anchor_after"),
                    "update_raw_response": str(right_snapshot.get("update_raw_response", "")).strip(),
                },
            }
        )

    return {
        "conversation_id": str(selected_compare.get("conversation_id", "")).strip(),
        "generated_at": str(selected_compare.get("generated_at", "")).strip(),
        "left_label": left_label,
        "right_label": right_label,
        "left_base_url": str(selected_compare.get("left_base_url", "")).strip(),
        "right_base_url": str(selected_compare.get("right_base_url", "")).strip(),
        "window_size": int(selected_compare.get("window_size", 0) or 0),
        "round_count": len(export_rounds),
        "rounds": export_rounds,
    }


def build_llm_export_text(export_payload: dict[str, Any], include_sections: list[str]) -> str:
    selected_sections = set(include_sections)

    def to_single_line(text: Any) -> str:
        normalized = str(text or "").replace("\r", " ").replace("\n", " ").strip()
        return " ".join(normalized.split())

    def build_input_text_lines(round_payload: dict[str, Any]) -> list[str]:
        messages = round_payload.get("messages")
        if isinstance(messages, list) and messages:
            lines: list[str] = []
            for message in messages:
                if not isinstance(message, dict):
                    continue
                role = to_single_line(message.get("role", "")) or "unknown"
                content = to_single_line(message.get("content", ""))
                if content:
                    lines.append(f"- {role}: {content}")
            if lines:
                return lines
        fallback = to_single_line(round_payload.get("input_text", ""))
        return [fallback] if fallback else ["(empty)"]

    lines: list[str] = [
        "# Compare Memory Servers Export",
        "",
        f"- conversation_id: {export_payload.get('conversation_id', '')}",
        f"- generated_at: {export_payload.get('generated_at', '')}",
        f"- left_label: {export_payload.get('left_label', '')}",
        f"- right_label: {export_payload.get('right_label', '')}",
        f"- left_base_url: {export_payload.get('left_base_url', '')}",
        f"- right_base_url: {export_payload.get('right_base_url', '')}",
        f"- window_size: {export_payload.get('window_size', 0)}",
        f"- round_count: {export_payload.get('round_count', 0)}",
        "",
        "resolved_actions meaning: actions after resolving temporary memory IDs from LLM update output into concrete local IDs.",
        "",
    ]

    for round_payload in export_payload.get("rounds", []):
        if not isinstance(round_payload, dict):
            continue
        lines.append(f"## Round {int(round_payload.get('round_index', 0) or 0)}")
        if "input_text" in selected_sections:
            lines.append("### input_text")
            lines.extend(build_input_text_lines(round_payload))
        if "messages" in selected_sections:
            lines.append("### messages")
            lines.append(json.dumps(round_payload.get("messages"), ensure_ascii=False, indent=2))
        for side_label in [str(export_payload.get("left_label", "left")), str(export_payload.get("right_label", "right"))]:
            side_payload = round_payload.get(side_label) if isinstance(round_payload.get(side_label), dict) else {}
            lines.append(f"### {side_label}")
            if "facts" in selected_sections:
                lines.append("- facts")
                lines.append(json.dumps(side_payload.get("facts", []), ensure_ascii=False, indent=2))
            if "resolved_actions" in selected_sections:
                lines.append("- resolved_actions")
                lines.append(json.dumps(side_payload.get("resolved_actions", []), ensure_ascii=False, indent=2))
            if "memory_before_after" in selected_sections:
                lines.append("- memory_before")
                lines.append(json.dumps(side_payload.get("memory_before", []), ensure_ascii=False, indent=2))
                lines.append("- memory_after")
                lines.append(json.dumps(side_payload.get("memory_after", []), ensure_ascii=False, indent=2))
            if "anchor_before" in selected_sections:
                lines.append("- anchor_before")
                lines.append(json.dumps(side_payload.get("anchor_before"), ensure_ascii=False, indent=2))
            if "anchor_after" in selected_sections:
                lines.append("- anchor_after")
                anchor_after = side_payload.get("anchor_after") if isinstance(side_payload.get("anchor_after"), dict) else {}
                lines.append(json.dumps(anchor_after.get("anchor_content", ""), ensure_ascii=False, indent=2))
            if "raw_response" in selected_sections:
                lines.append("- update_raw_response")
                lines.append(json.dumps(side_payload.get("update_raw_response", ""), ensure_ascii=False, indent=2))
        lines.append("")
    return "\n".join(lines).strip() + "\n"


def render_json_block(title: str, payload: Any) -> None:
    st.markdown(f"**{title}**")
    st.code(json.dumps(payload, ensure_ascii=False, indent=2), language="json")


def render_list_block(title: str, values: list[Any]) -> None:
    st.markdown(f"**{title}**")
    if not values:
        st.caption("(empty)")
        return
    for item in values:
        st.markdown(f"- {item}")


def render_side_panel(label: str, side_payload: dict[str, Any]) -> None:
    llm_snapshot = side_payload.get("llm_snapshot") if isinstance(side_payload.get("llm_snapshot"), dict) else {}
    fact_prompt_user = extract_fact_request_user_prompt(llm_snapshot)
    usage = llm_snapshot.get("usage") if isinstance(llm_snapshot.get("usage"), dict) else {}

    st.markdown(f"### {label}")
    top_cols = st.columns(5)
    top_cols[0].metric("facts", f"{len(llm_snapshot.get('facts', []) if isinstance(llm_snapshot.get('facts'), list) else []):,}")
    top_cols[1].metric(
        "resolved_actions",
        f"{len(llm_snapshot.get('resolved_actions', []) if isinstance(llm_snapshot.get('resolved_actions'), list) else []):,}",
    )
    top_cols[2].metric("memory_before", f"{len(extract_memory_texts(side_payload.get('memory_before_response'))):,}")
    top_cols[3].metric("memory_after", f"{len(extract_memory_texts(side_payload.get('memory_after_response'))):,}")
    top_cols[4].metric("fact 注入 anchor", "yes" if "<memory_anchor" in fact_prompt_user else "no")
    st.caption(
        "resolved_actions 含义：LLM update 返回的动作里，临时 memory_id 已被解析为本地可执行的实际 ID 后得到的最终动作列表。"
    )

    render_json_block("anchor_before", side_payload.get("anchor_before"))
    render_json_block("anchor_after", side_payload.get("anchor_after"))
    render_list_block("facts", llm_snapshot.get("facts") if isinstance(llm_snapshot.get("facts"), list) else [])
    render_json_block("resolved_actions", llm_snapshot.get("resolved_actions") if isinstance(llm_snapshot.get("resolved_actions"), list) else [])
    render_list_block("memory_before", extract_memory_texts(side_payload.get("memory_before_response")))
    render_list_block("memory_after", extract_memory_texts(side_payload.get("memory_after_response")))

    with st.expander("fact request user prompt", expanded=False):
        st.code(fact_prompt_user or "(empty)", language="markdown")
    with st.expander("update raw response", expanded=False):
        st.code(str(llm_snapshot.get("update_raw_response", "")).strip() or "(empty)", language="json")
    with st.expander("usage", expanded=False):
        st.code(json.dumps(usage, ensure_ascii=False, indent=2), language="json")


def render_round_block(round_payload: dict[str, Any], left_label: str, right_label: str) -> None:
    round_index = int(round_payload.get("round_index", 0) or 0)
    left_payload = round_payload.get(left_label) if isinstance(round_payload.get(left_label), dict) else {}
    right_payload = round_payload.get(right_label) if isinstance(round_payload.get(right_label), dict) else {}

    st.markdown(f"## Round {round_index}")
    with st.expander("round input", expanded=False):
        render_json_block("messages", round_payload.get("messages"))
        st.markdown("**input_text**")
        st.code(str(round_payload.get("input_text", "")).strip() or "(empty)", language="markdown")

    side_cols = st.columns(2)
    with side_cols[0]:
        render_side_panel(left_label, left_payload)
    with side_cols[1]:
        render_side_panel(right_label, right_payload)
    st.divider()


def main() -> None:
    st.set_page_config(page_title="Compare Memory Servers", layout="wide")
    st.title("Compare Memory Servers")
    st.caption("读取 outputs/debug 下的 compare 结果，查看 anchor_off / anchor_on 在多轮 fact 提取与 update 演化中的差异。")

    output_dir = st.sidebar.text_input("输出目录", value=DEFAULT_OUTPUT_DIR.as_posix())
    compare_rows, batch_rows = discover_compare_files(output_dir, build_directory_snapshot(Path(output_dir)))
    if not compare_rows:
        st.info("当前 outputs/debug 下还没有 compare 结果文件。")
        return

    selected_batch_payload: dict[str, Any] | None = None
    batch_options = {"全部结果": None}
    for payload in batch_rows:
        batch_options[format_batch_label(payload)] = payload
    selected_batch_label = st.sidebar.selectbox("批次过滤", list(batch_options.keys()), index=0)
    selected_batch_payload = batch_options[selected_batch_label]

    filtered_compare_rows = compare_rows
    if selected_batch_payload is not None:
        allowed_paths = build_batch_compare_path_set(selected_batch_payload)
        filtered_compare_rows = [row for row in compare_rows if str(row.get("_path", "")).strip() in allowed_paths]

    if not filtered_compare_rows:
        st.warning("当前批次下没有 compare 文件。")
        return

    compare_query = st.sidebar.text_input("对比文件检索", value="").strip()
    if compare_query:
        filtered_compare_rows = [
            payload
            for payload in filtered_compare_rows
            if is_match_text(compare_query, format_compare_label(payload))
            or is_match_text(compare_query, payload.get("conversation_id", ""))
            or is_match_text(compare_query, payload.get("_file_name", ""))
        ]
        if not filtered_compare_rows:
            st.warning("当前检索条件下没有 compare 文件。")
            return

    compare_options = {format_compare_label(payload): payload for payload in filtered_compare_rows}
    selected_compare_label = st.sidebar.selectbox("对比文件", list(compare_options.keys()), index=0)
    selected_compare = compare_options[selected_compare_label]

    rounds = selected_compare.get("rounds")
    if not isinstance(rounds, list) or not rounds:
        st.warning("当前 compare 文件没有 rounds 数据。")
        return

    left_label = str(selected_compare.get("left_label", "left")).strip() or "left"
    right_label = str(selected_compare.get("right_label", "right")).strip() or "right"

    search_query = st.sidebar.text_input("轮次内容检索", value="").strip()
    search_scope_options = ["all", "round_input", "facts", "resolved_actions", "memory", "anchors", "raw_response"]
    selected_search_scopes = st.sidebar.multiselect(
        "检索范围",
        options=search_scope_options,
        default=["all"],
    )
    if not selected_search_scopes:
        selected_search_scopes = ["all"]
    rounds, matched_round_ids = filter_rounds(
        rounds=[item for item in rounds if isinstance(item, dict)],
        query=search_query,
        scopes=selected_search_scopes,
        left_label=left_label,
        right_label=right_label,
    )
    if search_query:
        st.caption(f"轮次检索命中: {len(matched_round_ids)} / {len(selected_compare.get('rounds', []) if isinstance(selected_compare.get('rounds'), list) else [])}")
        if not rounds:
            st.warning("当前轮次检索没有命中。")
            return

    top_cols = st.columns(5)
    top_cols[0].metric("conversation_id", str(selected_compare.get("conversation_id", "")).strip() or "-")
    top_cols[1].metric("rounds", f"{len(rounds):,}")
    top_cols[2].metric(left_label, str(selected_compare.get("left_base_url", "")).strip() or "-")
    top_cols[3].metric(right_label, str(selected_compare.get("right_base_url", "")).strip() or "-")
    top_cols[4].metric("window_size", f"{int(selected_compare.get('window_size', 0) or 0):,}")

    st.subheader("导出给 LLM 分析")
    selected_export_sections = st.multiselect(
        "导出内容（TXT）",
        options=EXPORT_SECTION_OPTIONS,
        default=EXPORT_SECTION_OPTIONS,
    )
    if not selected_export_sections:
        st.warning("请至少选择一个导出内容。")
        return
    export_payload = build_llm_export_payload(
        selected_compare=selected_compare,
        rounds=rounds,
        left_label=left_label,
        right_label=right_label,
    )
    export_text = build_llm_export_text(export_payload, include_sections=selected_export_sections)
    st.download_button(
        label="下载 LLM 分析包 (TXT)",
        data=export_text,
        file_name=f"compare_llm_export_{str(selected_compare.get('conversation_id', '')).strip() or 'unknown'}.txt",
        mime="text/plain",
    )
    with st.expander("LLM 分析包预览", expanded=False):
        st.code(export_text, language="text")

    # 用户决策点：这里保持与 memory simulator 一致，单个 conversation 直接顺序展示所有 rounds，不再额外做轮次筛选。
    for round_payload in rounds:
        if not isinstance(round_payload, dict):
            continue
        render_round_block(round_payload, left_label, right_label)


if __name__ == "__main__":
    main()
