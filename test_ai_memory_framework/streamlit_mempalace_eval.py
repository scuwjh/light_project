"""
MemPalace Roleplay 评估 Demo
三个子页面：Case 浏览 / 检索测试 / 汇总统计
接入 streamlit_all_pages.py 统一导航（自动发现 main() 函数）
"""
import json
import re
from pathlib import Path
import streamlit as st
import pandas as pd

DEFAULT_RESULTS_DIR = "/data/shi/repos/ai_memory_framework_analysis/eval/results"

MEMORY_TYPE_COLORS = {
    "emotional": "#9b59b6",
    "decision": "#3498db",
    "preference": "#27ae60",
    "milestone": "#f39c12",
    "problem": "#e74c3c",
    "unknown": "#95a5a6",
}


# ── 数据加载 ─────────────────────────────────────────────

@st.cache_data(show_spinner=False)
def load_summary(results_dir: str) -> dict:
    p = Path(results_dir) / "summary.json"
    if not p.exists():
        return {}
    return json.loads(p.read_text())


@st.cache_data(show_spinner=False)
def load_case_baseline(results_dir: str, case_id: str, baseline: str) -> dict:
    p = Path(results_dir) / f"baseline_{baseline.lower()}" / f"{case_id}.json"
    if not p.exists():
        return {}
    return json.loads(p.read_text())


@st.cache_data(show_spinner=False)
def load_conversation(results_dir: str, case_id: str) -> str:
    samples_dir = Path(results_dir).parent / "samples"
    p = samples_dir / case_id / "conversation.txt"
    return p.read_text(encoding="utf-8") if p.exists() else ""


@st.cache_data(show_spinner=False)
def load_system_prompt(results_dir: str, case_id: str) -> str:
    samples_dir = Path(results_dir).parent / "samples"
    p = samples_dir / case_id / "system_prompt.txt"
    return p.read_text(encoding="utf-8") if p.exists() else ""


# ── 子页面：Case 浏览 ─────────────────────────────────────

def render_case_browser(results_dir: str, case_id: str):
    st.header("Case 浏览")

    data_a = load_case_baseline(results_dir, case_id, "A")
    data_b = load_case_baseline(results_dir, case_id, "B")

    if not data_a and not data_b:
        st.warning("该 case 暂无结果，请先运行 baseline 脚本。")
        return

    meta = (data_a or data_b).get("metadata", {})
    cols = st.columns(5)
    cols[0].metric("Bot", meta.get("bot_name", "-"))
    cols[1].metric("User", meta.get("user_name", "-"))
    cols[2].metric("语言", meta.get("language", "-"))
    cols[3].metric("消息总数", meta.get("total_messages", "-"))
    if data_a:
        room = data_a.get("detected_room", "-")
        cols[4].metric("检测 Room", f"{room} ⚠️" if data_a.get("room_warning") else room)

    with st.expander("💬 对话预览（前 20 行）", expanded=False):
        conv = load_conversation(results_dir, case_id)
        for line in conv.split("\n")[:20]:
            if line.startswith("> User:"):
                st.chat_message("user").write(line[7:].strip())
            elif line.startswith("> Assistant:"):
                st.chat_message("assistant").write(line[12:].strip())

    with st.expander("📋 System Prompt", expanded=False):
        st.text_area("", load_system_prompt(results_dir, case_id), height=200, disabled=True)

    st.divider()
    col_a, col_b = st.columns(2)

    with col_a:
        st.subheader("Baseline A — Exchange Chunks")
        if data_a:
            chunks = data_a.get("chunks", [])
            c1, c2 = st.columns(2)
            c1.metric("总 Chunks", data_a["total_chunks"])
            c2.metric("含动作描写", data_a.get("action_block_chunks", 0))
            if data_a.get("room_warning"):
                st.warning(f"Room 分类为 `{data_a['detected_room']}`，可能不适合 roleplay")

            if chunks:
                sel = st.selectbox(
                    "查看 Chunk", range(len(chunks)),
                    format_func=lambda i: f"#{i}  {chunks[i]['char_count']}c"
                                          + (" 🎭" if chunks[i].get("has_action_block") else ""),
                    key=f"chunk_{case_id}"
                )
                c = chunks[sel]
                st.text_area("内容", c["content"], height=180, disabled=True)
                st.caption(f"room: `{c['room']}` | {c['char_count']} chars")
        else:
            st.info("Baseline A 结果未找到")

    with col_b:
        st.subheader("Baseline B — General Extraction")
        if data_b:
            memories = data_b.get("memories", [])
            st.metric("记忆条目数", data_b["total_memories"])

            if data_b.get("all_emotional_warning"):
                st.error("⚠️ 所有条目均被标记为 emotional，提取失败！")

            type_dist = {k: v for k, v in data_b.get("type_distribution", {}).items() if v > 0}
            if type_dist:
                st.dataframe(
                    pd.DataFrame([{"类型": k, "数量": v} for k, v in type_dist.items()]),
                    hide_index=True, use_container_width=True
                )

            type_filter = st.multiselect(
                "按类型过滤", list(MEMORY_TYPE_COLORS.keys()),
                default=list(MEMORY_TYPE_COLORS.keys()),
                key=f"tf_{case_id}"
            )
            for m in memories:
                if m["memory_type"] not in type_filter:
                    continue
                color = MEMORY_TYPE_COLORS.get(m["memory_type"], "#ccc")
                st.markdown(
                    f'<div style="border-left:4px solid {color};padding:8px;margin:4px 0;'
                    f'background:#f8f9fa;border-radius:4px;">'
                    f'<small style="color:{color}"><b>{m["memory_type"]}</b></small><br>'
                    f'{m["content"][:200]}{"..." if len(m["content"]) > 200 else ""}'
                    f'</div>',
                    unsafe_allow_html=True
                )
        else:
            st.info("Baseline B 结果未找到")


# ── 子页面：检索测试 ──────────────────────────────────────

def render_retrieval_test(results_dir: str, case_id: str):
    st.header("检索测试")

    data_a = load_case_baseline(results_dir, case_id, "A")
    meta = data_a.get("metadata", {})
    bot = re.sub(r'[^\w\-]', '_', meta.get("bot_name", "")).lower()
    user = re.sub(r'[^\w\-]', '_', meta.get("user_name", "")).lower()
    wing = f"{bot}_{user}"
    palace_dir = data_a.get("palace_dir", "")

    if not palace_dir or not Path(palace_dir).exists():
        st.warning(
            "未找到 Palace 目录，需要先运行真实入库：\n\n"
            "```bash\n"
            "cd /data/shi/repos/ai_memory_framework_analysis\n"
            "python -m eval.run_baseline_a --no-dry-run\n"
            "```"
        )
        return

    ann_file = Path(results_dir).parent / "query_annotations" / f"{case_id}_queries.json"
    predefined = json.loads(ann_file.read_text()) if ann_file.exists() else []

    col_left, col_right = st.columns([1, 2])

    with col_left:
        st.subheader("Query")
        options = ["自定义输入"] + [f"[{q['query_type']}] {q['query'][:45]}..." for q in predefined]
        sel = st.selectbox("选择 Query", options, key=f"qsel_{case_id}")

        if sel == "自定义输入":
            query_text = st.text_area("输入 Query", height=80, key=f"qt_{case_id}")
            ev_kw = [k.strip() for k in st.text_input("证据关键词（逗号分隔）", key=f"kw_{case_id}").split(",") if k.strip()]
        else:
            idx = options.index(sel) - 1
            q = predefined[idx]
            query_text = q["query"]
            ev_kw = q.get("evidence_keywords", re.findall(r'\b\w{4,}\b', query_text.lower())[:5])
            st.text_area("Query", query_text, height=80, disabled=True)
            st.caption(f"类型: `{q.get('query_type','-')}` | 记忆: `{q.get('memory_type','-')}`")
            if q.get("ground_truth_answer"):
                with st.expander("Ground Truth"):
                    st.write(q["ground_truth_answer"])

        k = st.slider("Top-K", 1, 10, 5, key=f"qk_{case_id}")
        run_btn = st.button("🔍 执行检索", key=f"qrun_{case_id}")

    with col_right:
        st.subheader("检索结果")
        if run_btn and query_text:
            import sys
            sys.path.insert(0, "/data/shi/repos/ai_memory_framework_analysis/mempalace")
            from mempalace.searcher import search_memories

            with st.spinner("检索中..."):
                raw = search_memories(query=query_text, palace_path=palace_dir, wing=wing, n_results=k)
            results = raw.get("results", [])

            hits = [any(kw.lower() in r.get("text", "").lower() for kw in ev_kw) for r in results]
            hit_at_k = any(hits[:k])
            snr = sum(hits[:k]) / len(hits[:k]) if hits else 0.0

            m1, m2, m3 = st.columns(3)
            m1.metric("Hit@K", "✅" if hit_at_k else "❌")
            m2.metric("SNR", f"{snr:.0%}")
            m3.metric("结果数", len(results))
            st.divider()

            for i, r in enumerate(results):
                is_hit = hits[i] if i < len(hits) else False
                color = "#27ae60" if is_hit else "#e74c3c"
                st.markdown(
                    f'<div style="border-left:4px solid {color};padding:10px;margin:6px 0;'
                    f'background:#f8f9fa;border-radius:4px;">'
                    f'<b>{"✅" if is_hit else "❌"} Top-{i+1}</b> '
                    f'<small>sim: {r.get("similarity",0):.3f} | room: {r.get("room","-")}</small>'
                    f'<br><br>{r.get("text","")[:400]}</div>',
                    unsafe_allow_html=True
                )
        else:
            st.info("选择 query 并点击「执行检索」")


# ── 子页面：汇总统计 ──────────────────────────────────────

def render_summary_stats(results_dir: str):
    st.header("汇总统计")
    summary = load_summary(results_dir)
    if not summary:
        st.warning("未找到 summary.json，请先运行 `python -m eval.summarize`")
        return

    cases = summary.get("cases", {})
    st.metric("评估 Case 总数", summary["total_cases"])

    rows = []
    for cid, data in cases.items():
        a = data.get("baseline_a", {})
        b = data.get("baseline_b", {})
        rows.append({
            "Case ID": cid,
            "语言": a.get("language", b.get("language", "-")),
            "Bot": a.get("bot_name", b.get("bot_name", "-")),
            "A: Chunks": a.get("total_chunks", "-"),
            "A: Room": a.get("detected_room", "-"),
            "A: ⚠️": "⚠️" if a.get("room_warning") else "",
            "A: Action Blocks": a.get("action_block_chunks", "-"),
            "B: Memories": b.get("total_memories", "-"),
            "B: Dominant": b.get("dominant_type", "-"),
            "B: All Emotional": "⚠️" if b.get("all_emotional_warning") else "✅",
        })
    if rows:
        st.dataframe(pd.DataFrame(rows), hide_index=True, use_container_width=True)

    # Type distribution across all cases
    st.subheader("Baseline B 记忆类型分布（全部 case）")
    type_totals = {}
    for data in cases.values():
        b = data.get("baseline_b", {})
        for t, count in b.get("type_distribution", {}).items():
            type_totals[t] = type_totals.get(t, 0) + count
    if type_totals:
        df_types = pd.DataFrame([
            {"类型": k, "总数": v, "占比": f"{v/sum(type_totals.values()):.1%}"}
            for k, v in sorted(type_totals.items(), key=lambda x: -x[1])
        ])
        st.dataframe(df_types, hide_index=True, use_container_width=True)


# ── 主入口 ────────────────────────────────────────────────

def main():
    st.set_page_config(layout="wide", page_title="MemPalace Eval")

    with st.sidebar:
        st.title("🏛️ MemPalace Eval")
        results_dir = st.text_input("结果目录", value=DEFAULT_RESULTS_DIR)
        page = st.radio("页面", ["Case 浏览", "检索测试", "汇总统计"])
        st.divider()

        summary = load_summary(results_dir)
        case_ids = sorted(summary.get("cases", {}).keys())
        case_id = None

        if page in ("Case 浏览", "检索测试"):
            if case_ids:
                case_id = st.selectbox("选择 Case", case_ids)
            else:
                st.warning("暂无结果，请先运行预处理和 baseline 脚本")

        if st.button("🔄 刷新缓存"):
            st.cache_data.clear()
            st.rerun()

    if page == "Case 浏览" and case_id:
        render_case_browser(results_dir, case_id)
    elif page == "检索测试" and case_id:
        render_retrieval_test(results_dir, case_id)
    elif page == "汇总统计":
        render_summary_stats(results_dir)


if __name__ == "__main__":
    main()
