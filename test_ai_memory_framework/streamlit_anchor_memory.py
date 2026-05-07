from __future__ import annotations

import difflib
import html
import json
from pathlib import Path
from typing import Any

import streamlit as st


DEFAULT_OUTPUT_DIR = Path("outputs/anchor_memory")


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
    parts: list[str] = []
    for item in sorted(path.glob("anchor_memory__*__summary.json")):
        stat = item.stat()
        parts.append(f"{item.name}:{stat.st_mtime_ns}:{stat.st_size}")
    return "|".join(parts)


def build_snapshot(path: Path) -> str:
    if not path.exists():
        return "missing"
    stat = path.stat()
    return f"{stat.st_mtime_ns}:{stat.st_size}"


@st.cache_data(show_spinner=False)
def discover_summary_files(summary_dir: str, snapshot: str) -> list[dict[str, Any]]:
    del snapshot
    rows: list[dict[str, Any]] = []
    for path in sorted(Path(summary_dir).glob("anchor_memory__*__summary.json"), reverse=True):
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


def format_cost(value: Any) -> str:
    return f"{float(value or 0.0):.6f}"


def format_summary_label(summary: dict[str, Any]) -> str:
    generated_at = str(summary.get("generated_at", "")).replace("T", " ").replace("+00:00", "Z")
    input_name = Path(str(summary.get("source_input_file", "") or "unknown")).name
    model_name = str(summary.get("model_name", "")).strip() or "unknown"
    rounds = int(summary.get("anchor_every_rounds", 0) or 0)
    return f"{generated_at} | {input_name} | {model_name} | r={rounds}"


def build_conversation_rows(detail_rows: list[dict[str, Any]]) -> dict[str, list[dict[str, Any]]]:
    grouped: dict[str, list[dict[str, Any]]] = {}
    for row in detail_rows:
        conversation_id = str(row.get("conversation_id", "")).strip()
        if not conversation_id:
            continue
        grouped.setdefault(conversation_id, []).append(row)
    for conversation_id in list(grouped):
        grouped[conversation_id] = sorted(grouped[conversation_id], key=lambda item: int(item.get("anchor_index", 0) or 0))
    return grouped


def _escape_with_breaks(value: str) -> str:
    return html.escape(value).replace("\n", "<br>")


def _build_inline_pair_html(before_line: str, after_line: str) -> tuple[str, str]:
    matcher = difflib.SequenceMatcher(None, before_line or "", after_line or "")
    before_parts: list[str] = []
    after_parts: list[str] = []
    for op, i1, i2, j1, j2 in matcher.get_opcodes():
        before_text = _escape_with_breaks(before_line[i1:i2])
        after_text = _escape_with_breaks(after_line[j1:j2])
        if op == "equal":
            before_parts.append(before_text)
            after_parts.append(after_text)
        elif op == "delete":
            before_parts.append(
                '<span style="background:#fde2e1;color:#b42318;text-decoration:line-through;border-radius:4px;padding:0 2px;">'
                f"{before_text}</span>"
            )
        elif op == "insert":
            after_parts.append(
                '<span style="background:#dcfae6;color:#067647;border-radius:4px;padding:0 2px;">'
                f"{after_text}</span>"
            )
        else:
            before_parts.append(
                '<span style="background:#fde2e1;color:#b42318;text-decoration:line-through;border-radius:4px;padding:0 2px;">'
                f"{before_text}</span>"
            )
            after_parts.append(
                '<span style="background:#dcfae6;color:#067647;border-radius:4px;padding:0 2px;">'
                f"{after_text}</span>"
            )
    return "".join(before_parts) or "&nbsp;", "".join(after_parts) or "&nbsp;"


def build_diff_html(before: str, after: str) -> str:
    before_lines = (before or "").splitlines()
    after_lines = (after or "").splitlines()
    matcher = difflib.SequenceMatcher(None, before_lines, after_lines)
    rows: list[str] = []

    for op, i1, i2, j1, j2 in matcher.get_opcodes():
        if op == "equal":
            for line in before_lines[i1:i2]:
                rows.append(
                    '<div style="padding:6px 10px;border-radius:8px;background:#f8fafc;color:#334155;">'
                    '<span style="display:inline-block;width:18px;color:#94a3b8;">·</span>'
                    f"<span>{_escape_with_breaks(line)}</span></div>"
                )
        elif op == "delete":
            for line in before_lines[i1:i2]:
                rows.append(
                    '<div style="padding:6px 10px;border-radius:8px;background:#fff1f2;color:#b42318;">'
                    '<span style="display:inline-block;width:18px;font-weight:700;">−</span>'
                    f"<span>{_escape_with_breaks(line)}</span></div>"
                )
        elif op == "insert":
            for line in after_lines[j1:j2]:
                rows.append(
                    '<div style="padding:6px 10px;border-radius:8px;background:#ecfdf3;color:#067647;">'
                    '<span style="display:inline-block;width:18px;font-weight:700;">+</span>'
                    f"<span>{_escape_with_breaks(line)}</span></div>"
                )
        else:
            before_chunk = before_lines[i1:i2]
            after_chunk = after_lines[j1:j2]
            pair_count = max(len(before_chunk), len(after_chunk))
            for idx in range(pair_count):
                before_line = before_chunk[idx] if idx < len(before_chunk) else ""
                after_line = after_chunk[idx] if idx < len(after_chunk) else ""
                if before_line and after_line:
                    before_html, after_html = _build_inline_pair_html(before_line, after_line)
                    rows.append(
                        '<div style="display:grid;grid-template-columns:1fr;gap:6px;padding:8px 10px;border-radius:10px;'
                        'background:#f8fafc;border:1px solid #e2e8f0;">'
                        '<div style="color:#b42318;">'
                        '<span style="display:inline-block;width:18px;font-weight:700;">−</span>'
                        f"<span>{before_html}</span></div>"
                        '<div style="color:#067647;">'
                        '<span style="display:inline-block;width:18px;font-weight:700;">+</span>'
                        f"<span>{after_html}</span></div></div>"
                    )
                elif before_line:
                    rows.append(
                        '<div style="padding:6px 10px;border-radius:8px;background:#fff1f2;color:#b42318;">'
                        '<span style="display:inline-block;width:18px;font-weight:700;">−</span>'
                        f"<span>{_escape_with_breaks(before_line)}</span></div>"
                    )
                elif after_line:
                    rows.append(
                        '<div style="padding:6px 10px;border-radius:8px;background:#ecfdf3;color:#067647;">'
                        '<span style="display:inline-block;width:18px;font-weight:700;">+</span>'
                        f"<span>{_escape_with_breaks(after_line)}</span></div>"
                    )

    if not rows:
        return '<div style="padding:6px 10px;border-radius:8px;background:#f8fafc;color:#64748b;">(no diff)</div>'

    return (
        '<div style="display:flex;flex-direction:column;gap:8px;font-family:ui-monospace,SFMono-Regular,Menlo,monospace;'
        'font-size:13px;line-height:1.6;padding:10px;border:1px solid #e2e8f0;border-radius:12px;background:#ffffff;">'
        + "".join(rows)
        + "</div>"
    )


def render_top_metrics(summary: dict[str, Any]) -> None:
    cols = st.columns(6)
    cols[0].metric("conversation 数", f"{int(summary.get('conversation_count', 0) or 0):,}")
    cols[1].metric("anchor step 数", f"{int(summary.get('scheduled_anchor_call_count', 0) or 0):,}")
    cols[2].metric("update 数", f"{int(summary.get('successful_update_count', 0) or 0):,}")
    cols[3].metric("error 数", f"{int(summary.get('error_count', 0) or 0):,}")
    cols[4].metric("total tokens", f"{int(summary.get('total_tokens', 0) or 0):,}")
    cols[5].metric("估算成本", format_cost(summary.get("estimated_cost", 0.0)))


def render_conversation_summary(conversation_stats: list[dict[str, Any]]) -> None:
    if not conversation_stats:
        st.info("没有 conversation 统计。")
        return
    st.markdown("### Conversation 汇总")
    rows = []
    for row in conversation_stats:
        rows.append(
            {
                "conversation_id": str(row.get("conversation_id", "")).strip(),
                "anchor_step_count": int(row.get("anchor_step_count", 0) or 0),
                "update_count": int(row.get("update_count", 0) or 0),
                "error_count": int(row.get("error_count", 0) or 0),
                "total_tokens": int(row.get("total_tokens", 0) or 0),
                "estimated_cost": format_cost(row.get("estimated_cost", 0.0)),
                "final_anchor_preview": str(row.get("final_anchor", "")).strip()[:140],
            }
        )
    st.dataframe(rows, use_container_width=True, hide_index=True)


def render_step_detail(row: dict[str, Any]) -> None:
    anchor_index = int(row.get("anchor_index", 0) or 0)
    should_update = bool(row.get("should_update"))
    error = str(row.get("error", "")).strip()
    rounds = row.get("source_round_indices", []) if isinstance(row.get("source_round_indices"), list) else []
    usage_stats = row.get("usage_stats") if isinstance(row.get("usage_stats"), dict) else {}
    title = " | ".join(
        [
            f"step={anchor_index}",
            f"rounds={rounds[0]}-{rounds[-1]}" if rounds else "rounds=?",
            f"update={'yes' if should_update else 'no'}",
            f"tokens={int(usage_stats.get('total_tokens', 0) or 0)}",
        ]
    )
    with st.expander(title, expanded=False):
        top = st.columns(4)
        top[0].metric("should_update", "true" if should_update else "false")
        top[1].metric("prompt tokens", f"{int(usage_stats.get('prompt_tokens', 0) or 0):,}")
        top[2].metric("completion tokens", f"{int(usage_stats.get('completion_tokens', 0) or 0):,}")
        top[3].metric("estimated cost", format_cost(usage_stats.get("estimated_cost", 0.0)))

        if error:
            st.error(error)

        left, right = st.columns(2)
        with left:
            st.markdown("**Anchor Before**")
            st.text_area("before", value=str(row.get("anchor_before", "")).strip(), height=220, key=f"before_{anchor_index}")
        with right:
            st.markdown("**Anchor After**")
            st.text_area("after", value=str(row.get("anchor_after", "")).strip(), height=220, key=f"after_{anchor_index}")

        diff_html = build_diff_html(str(row.get("anchor_before", "")).strip(), str(row.get("anchor_after", "")).strip())
        st.markdown("**Diff**")
        st.markdown(diff_html, unsafe_allow_html=True)

        cols = st.columns(3)
        cols[0].markdown("**Kept Points**")
        kept_points = row.get("kept_points", []) if isinstance(row.get("kept_points"), list) else []
        if kept_points:
            for item in kept_points:
                cols[0].markdown(f"- {str(item).strip()}")
        else:
            cols[0].caption("(empty)")

        cols[1].markdown("**Updated Points**")
        updated_points = row.get("updated_points", []) if isinstance(row.get("updated_points"), list) else []
        if updated_points:
            for item in updated_points:
                cols[1].markdown(f"- {str(item).strip()}")
        else:
            cols[1].caption("(empty)")

        cols[2].markdown("**Removed Points**")
        removed_points = row.get("removed_points", []) if isinstance(row.get("removed_points"), list) else []
        if removed_points:
            for item in removed_points:
                cols[2].markdown(f"- {str(item).strip()}")
        else:
            cols[2].caption("(empty)")

        st.markdown("**Recent Messages**")
        st.code(str(row.get("recent_messages", "")).strip() or "(empty)", language="markdown")

        parsed = row.get("parsed_response") if isinstance(row.get("parsed_response"), dict) else {}
        with st.expander("查看 parsed_response / raw_response", expanded=False):
            st.markdown("**parsed_response**")
            st.json(parsed)
            st.markdown("**raw_response**")
            st.code(str(row.get("raw_response", "")).strip() or "(empty)", language="json")


def main() -> None:
    st.set_page_config(page_title="Anchor Memory Viewer", layout="wide")
    st.title("Anchor Memory Viewer")
    st.caption("查看 memory anchor 在原始对话上的逐步演化。")

    if st.sidebar.button("刷新缓存"):
        st.cache_data.clear()

    output_dir = Path(st.sidebar.text_input("anchor 输出目录", value=DEFAULT_OUTPUT_DIR.as_posix()).strip())
    if not output_dir.exists():
        st.error(f"目录不存在: {output_dir}")
        return

    summaries = discover_summary_files(output_dir.as_posix(), build_directory_snapshot(output_dir))
    if not summaries:
        st.warning(f"{output_dir} 下没有 anchor summary 文件。")
        return

    selected_summary = st.sidebar.selectbox("选择 run", summaries, format_func=format_summary_label)
    if not isinstance(selected_summary, dict):
        st.info("先选择一个 run。")
        return

    summary_path = Path(str(selected_summary.get("_path", "")).strip())
    detail_path = Path(str(selected_summary.get("detail_file", "")).strip())
    summary = cached_load_json(summary_path.as_posix(), build_snapshot(summary_path))
    detail_rows = cached_load_jsonl(detail_path.as_posix(), build_snapshot(detail_path))
    conversation_rows = build_conversation_rows(detail_rows)

    st.markdown("### Run 概览")
    render_top_metrics(summary)

    meta_cols = st.columns(4)
    meta_cols[0].text_input("model", value=str(summary.get("model_name", "")).strip(), disabled=True)
    meta_cols[1].text_input("input file", value=Path(str(summary.get("source_input_file", "") or "")).name, disabled=True)
    meta_cols[2].text_input("window size", value=str(summary.get("window_size", "")), disabled=True)
    meta_cols[3].text_input("anchor every rounds", value=str(summary.get("anchor_every_rounds", "")), disabled=True)

    render_conversation_summary(summary.get("conversation_stats", []) if isinstance(summary.get("conversation_stats"), list) else [])

    conversation_ids = sorted(conversation_rows)
    if not conversation_ids:
        st.warning("当前 run 没有 detail rows。")
        return

    selected_conversation_id = st.sidebar.selectbox("选择 conversation", conversation_ids)
    rows = conversation_rows.get(selected_conversation_id, [])
    if not rows:
        st.info("这个 conversation 没有可展示的 anchor steps。")
        return

    st.markdown(f"### Conversation: `{selected_conversation_id}`")
    selected_only_updates = st.sidebar.checkbox("只看 should_update=true", value=False)
    if selected_only_updates:
        rows = [row for row in rows if bool(row.get("should_update"))]
    if not rows:
        st.info("过滤后没有 anchor step。")
        return

    final_anchor = str(rows[-1].get("anchor_after", "")).strip()
    st.markdown("#### Final Anchor")
    st.text_area("final_anchor", value=final_anchor, height=220, key=f"final_anchor_{selected_conversation_id}")

    st.markdown("#### Step 详情")
    for row in rows:
        render_step_detail(row)


if __name__ == "__main__":
    main()
