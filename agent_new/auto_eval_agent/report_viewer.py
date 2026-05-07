"""
Streamlit Report Viewer - Display evaluation reports in Markdown format.

Run with: streamlit run report_viewer.py --server.port 8170
"""

import streamlit as st
import subprocess
import os
import time
from datetime import datetime
from pathlib import Path

# Configure page
st.set_page_config(
    page_title="子项规则自动化评估",
    page_icon="📊",
    layout="wide"
)

# Paths
PROJECT_ROOT = Path(__file__).parent
DATA_DIR = PROJECT_ROOT / "data"
REPORTS_DIR = PROJECT_ROOT / "outputs" / "reports"
RAW_JUDGE_RESPONSE_DIR = PROJECT_ROOT / "outputs" / "raw_judge_response"

# Import rule name mapping from config (single source of truth)
from src.agent.config import RULE_NAME_MAP


def get_data_files():
    """Get all txt files from data directory."""
    if not DATA_DIR.exists():
        return []
    return sorted(DATA_DIR.glob("*.txt"))


def get_report_files():
    """Get all markdown report files from reports directory."""
    if not REPORTS_DIR.exists():
        return []
    return sorted(REPORTS_DIR.glob("*.md"))


def check_report_exists(rule_keys: list[str], file_name: str, eval_count: int) -> bool:
    """Check if reports exist for all given rule keys."""
    file_base = file_name.replace('.txt', '')

    # For multi-rule scenario, check if at least one report exists
    # But ideally we should check if all reports exist
    for rule_key in rule_keys:
        report_name = f"{rule_key}+{file_base}+{eval_count}.md"
        report_path = REPORTS_DIR / report_name
        if not report_path.exists():
            return False
    return True


def get_existing_reports(rule_keys: list[str], file_name: str, eval_count: int) -> list[str]:
    """Get list of existing report file names."""
    file_base = file_name.replace('.txt', '')
    existing = []
    for rule_key in rule_keys:
        report_name = f"{rule_key}+{file_base}+{eval_count}.md"
        report_path = REPORTS_DIR / report_name
        if report_path.exists():
            existing.append(report_name)
    return existing


def extract_file_base_name(file_name: str) -> str:
    """Extract base name from file (e.g., batch_v1.6.9.txt -> batch_v1.6.9)."""
    return file_name.replace('.txt', '')


def parse_report_filename(filename: str) -> dict:
    """
    解析报告文件名，提取 rule, file, count 信息。

    例如: "rush_order+healux+5.md" -> {
        "filename": "rush_order+healux+5.md",
        "rule": "rush_order",
        "rule_display": "催单",
        "file": "healux",
        "count": 5
    }
    """
    # 移除 .md 后缀
    base = filename.replace('.md', '')
    # 按 + 分割
    parts = base.split('+')
    if len(parts) >= 3:
        rule_key = parts[0]
        file_key = parts[1]
        count = int(parts[2]) if parts[2].isdigit() else 0
        return {
            "filename": filename,
            "rule": rule_key,
            "rule_display": RULE_NAME_MAP.get(rule_key, rule_key),
            "file": file_key,
            "count": count
        }
    return {"filename": filename, "rule": "unknown", "rule_display": "未知", "file": "unknown", "count": 0}


def get_workflow_dirs_for_report(report_info: dict) -> list[Path]:
    """
    根据报告信息获取对应的 raw_judge_response 目录列表。
    由于多规则评估每个规则有独立目录，需要查找所有匹配的目录。

    例如: rush_order+healux+5.md 可能对应:
    - rush_order+healux+5 (单规则)
    """
    if not RAW_JUDGE_RESPONSE_DIR.exists():
        return []

    rule = report_info.get("rule", "")
    file_key = report_info.get("file", "")
    count = report_info.get("count", 0)

    dirs = []
    # 查找目录名匹配完整模式的目录
    expected_dir_name = f"{rule}+{file_key}+{count}"
    for dir_path in RAW_JUDGE_RESPONSE_DIR.iterdir():
        if dir_path.is_dir():
            dir_name = dir_path.name
            # 检查目录名是否完全匹配 rule+file+count 模式
            if dir_name == expected_dir_name:
                dirs.append(dir_path)
    return dirs


def get_judge_files(workflow_dirs: list[Path]) -> list[str]:
    """获取 judge 目录下的所有 md 文件名。"""
    files = []
    for workflow_dir in workflow_dirs:
        judge_dir = workflow_dir / "judge"
        if judge_dir.exists():
            for f in sorted(judge_dir.glob("*.md")):
                files.append(f.name)
    return files


def get_review_files(workflow_dirs: list[Path]) -> list[str]:
    """获取 review 目录下的所有 md 文件名。"""
    files = []
    for workflow_dir in workflow_dirs:
        review_dir = workflow_dir / "review"
        if review_dir.exists():
            for f in sorted(review_dir.glob("*.md")):
                files.append(f.name)
    return files


def get_workflow_dir_path(report_info: dict, workflow_dirs: list[Path], filename: str) -> Path | None:
    """根据文件名查找对应的 workflow 目录路径。"""
    for workflow_dir in workflow_dirs:
        # 检查 judge 目录
        judge_file = workflow_dir / "judge" / filename
        if judge_file.exists():
            return workflow_dir
        # 检查 review 目录
        review_file = workflow_dir / "review" / filename
        if review_file.exists():
            return workflow_dir
    return None


def get_grouped_reports(file_names: list[str]) -> tuple[dict, dict]:
    """
    将报告按规则和文件分组。

    Returns:
        by_rule: {"催单": [报告1, 报告2], "时间框架": [报告3]}
        by_file: {"healux": [报告1, 报告3], "v1.6.9": [报告2]}
    """
    by_rule = {}
    by_file = {}

    for filename in file_names:
        info = parse_report_filename(filename)
        rule = info["rule_display"]
        file_key = info["file"]

        if rule not in by_rule:
            by_rule[rule] = []
        by_rule[rule].append(info)

        if file_key not in by_file:
            by_file[file_key] = []
        by_file[file_key].append(info)

    return by_rule, by_file


def get_pending_evaluations() -> list[dict]:
    """Get list of pending evaluations from outputs directory."""
    from .src.agent.config import EVAL_RUNS_DIR
    import json

    pending = []
    if not EVAL_RUNS_DIR.exists():
        return pending

    for json_file in EVAL_RUNS_DIR.glob("*.json"):
        try:
            with open(json_file, 'r', encoding='utf-8') as f:
                data = json.load(f)

            # Check if this is a complete evaluation (has evaluations array)
            if "evaluations" in data and len(data["evaluations"]) > 0:
                # This evaluation is complete, skip
                continue

            # This looks like a pending/incomplete evaluation
            intent_params = data.get("intent_params", {})
            pending.append({
                "file_name": intent_params.get("file_name", json_file.stem),
                "prompt_keys": intent_params.get("prompt_keys", []),
                "evaluation_count": intent_params.get("evaluation_count", 0),
                "json_path": str(json_file),
                "status": "进行中"
            })
        except Exception:
            continue

    return pending


def get_evaluation_request_key(rule_keys: list[str], file_name: str, eval_count: int) -> str:
    """Generate a unique key for the evaluation request."""
    file_base = file_name.replace('.txt', '').replace('batch_', '')
    rules_str = '+'.join(sorted(rule_keys))
    return f"{rules_str}+{file_base}+{eval_count}"


def run_evaluation(rule_keys: list[str], rule_chinese_list: list[str], file_name: str, eval_count: int, request_key: str) -> bool:
    """
    Run the evaluation using single_judge_agent.py.

    Args:
        rule_keys: List of English rule keys (e.g., ['rush_order', 'time_frame'])
        rule_chinese_list: List of Chinese rule names (e.g., ['催单', '时间框架'])
        file_name: File name (e.g., 'batch_v1.6.9.txt')
        eval_count: Number of evaluation runs
        request_key: Unique request key to track this evaluation

    Returns:
        True if evaluation started successfully, False otherwise
    """
    # Extract base file name (without .txt and batch_ prefix)
    file_base = file_name.replace('.txt', '').replace('batch_', '')

    # Build the query for single_judge_agent.py
    if len(rule_keys) == 1:
        query = f"用{rule_chinese_list[0]}规则评估{file_base}文件，评估{eval_count}次"
    else:
        # Multi-rule evaluation
        rules_str = "、".join(rule_chinese_list)
        query = f"用{rules_str}规则评估{file_base}文件，评估{eval_count}次"

    # Get project root directory
    project_root = Path(__file__).parent

    # Build the command
    cmd = [
        "python",
        str(project_root / "single_judge_agent.py"),
        query
    ]

    try:
        # Run the evaluation in the background
        subprocess.Popen(
            cmd,
            cwd=str(project_root),
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )

        # Store evaluation request in session state
        if "pending_evaluations" not in st.session_state:
            st.session_state["pending_evaluations"] = {}
        st.session_state["pending_evaluations"][request_key] = {
            "rule_keys": rule_keys,
            "file_name": file_name,
            "eval_count": eval_count,
            "start_time": str(datetime.now()),
        }

        return True
    except Exception as e:
        print(f"Failed to start evaluation: {e}")
        return False


def render_homepage():
    """Render the main homepage."""
    st.title("子项规则自动化评估")

    # Get data files and rules
    data_files = get_data_files()
    file_names = [f.name for f in data_files]
    rule_keys = list(RULE_NAME_MAP.keys())
    rule_chinese_names = list(RULE_NAME_MAP.values())

    col1, col2 = st.columns(2)

    with col1:
        st.markdown("### 选择订单消息")
        selected_file = st.selectbox(
            "选择订单消息",
            options=file_names,
            key="file_select",
            label_visibility="collapsed"
        )

        # File upload section
        with st.expander("上传新订单消息文件"):
            # Use a unique key with timestamp to avoid session state issues
            upload_key = st.session_state.get("upload_key", "file_uploader")

            uploaded_file = st.file_uploader(
                "选择 .txt 文件",
                type=["txt"],
                key=upload_key,
                label_visibility="collapsed"
            )

            if uploaded_file is not None:
                # Validate file name
                file_name = uploaded_file.name
                if not file_name.endswith(".txt"):
                    st.error("❌ 只支持 .txt 格式文件")
                elif not file_name.startswith("batch_"):
                    st.warning("⚠️ 建议文件名以 'batch_' 开头")
                else:
                    # Save the file
                    save_path = DATA_DIR / file_name

                    # Check if file already exists
                    if save_path.exists():
                        st.error(f"❌ 文件已存在: {file_name}")
                    else:
                        try:
                            # Save the uploaded file
                            with open(save_path, "wb") as f:
                                f.write(uploaded_file.getbuffer())

                            st.success(f"✅ 文件已上传: {file_name}")
                            st.info("💡 请重新选择文件以进行评估")

                            # Update upload key to force a new uploader widget
                            import time
                            st.session_state["upload_key"] = f"file_uploader_{int(time.time())}"

                            # Refresh the page to update file list
                            st.rerun()
                        except Exception as e:
                            st.error(f"❌ 保存文件失败: {e}")

            st.caption("支持 .txt 格式，上传后可在上方选择")

    with col2:
        st.markdown("### 选择子项规则")

        # Initialize flags for select all / clear actions
        if "select_all_clicked" not in st.session_state:
            st.session_state["select_all_clicked"] = False
        if "clear_all_clicked" not in st.session_state:
            st.session_state["clear_all_clicked"] = False

        # Create columns for multiselect and buttons on the same row
        rule_col, btn_col1, btn_col2 = st.columns([3, 0.6, 0.6])

        with btn_col1:
            if st.button("全选", key="select_all_rules", use_container_width=True):
                st.session_state["select_all_clicked"] = True
                # Delete the key so default parameter will work
                if "rule_select" in st.session_state:
                    del st.session_state["rule_select"]
                st.rerun()

        with btn_col2:
            if st.button("清空", key="clear_all_rules", use_container_width=True):
                st.session_state["clear_all_clicked"] = True
                # Delete the key so default parameter will work
                if "rule_select" in st.session_state:
                    del st.session_state["rule_select"]
                st.rerun()

        with rule_col:
            # Determine default value based on button clicks
            if st.session_state["select_all_clicked"]:
                default_selection = list(range(len(rule_chinese_names)))
                st.session_state["select_all_clicked"] = False
            elif st.session_state["clear_all_clicked"]:
                default_selection = []
                st.session_state["clear_all_clicked"] = False
            else:
                # Use current value if exists, otherwise empty
                default_selection = st.session_state.get("rule_select", [])

            selected_rule_indices = st.multiselect(
                "选择子项规则（可多选）",
                options=range(len(rule_chinese_names)),
                format_func=lambda i: rule_chinese_names[i],
                default=default_selection,
                key="rule_select",
                label_visibility="collapsed"
            )

        # Get selected rules as lists
        selected_rule_keys = [rule_keys[i] for i in selected_rule_indices]
        selected_rule_chinese_list = [rule_chinese_names[i] for i in selected_rule_indices]

    st.markdown("### 评估次数")
    eval_count = st.number_input(
        "评估次数",
        min_value=1,
        max_value=10,
        value=3,
        step=1,
        key="eval_count",
        label_visibility="collapsed"
    )

    st.markdown("---")

    # Evaluation description - show appropriate message based on number of selected rules
    file_base = extract_file_base_name(selected_file)

    if len(selected_rule_indices) == 0:
        st.info("请选择至少一个子项规则")
        eval_desc = "未选择规则"
    elif len(selected_rule_indices) == 1:
        st.info(f"单个子项评估：用{selected_rule_chinese_list[0]}规则评估{file_base}文件，评估{eval_count}次")
        eval_desc = f"用{selected_rule_chinese_list[0]}规则评估{file_base}文件"
    else:
        rules_str = "、".join(selected_rule_chinese_list)
        st.info(f"多个子项评估：用{rules_str}规则评估{file_base}文件，评估{eval_count}次")
        eval_desc = f"用{rules_str}规则评估{file_base}文件"

    col3, col4 = st.columns(2)

    # Generate request key for current selection
    current_request_key = get_evaluation_request_key(selected_rule_keys, file_base, eval_count)

    # Initialize session state for pending evaluations if not exists
    if "pending_evaluations" not in st.session_state:
        st.session_state["pending_evaluations"] = {}

    # Check if this evaluation is already in progress
    is_eval_in_progress = current_request_key in st.session_state["pending_evaluations"]
    is_same_selection = len(selected_rule_indices) > 0

    # Clean up completed evaluations (check if report now exists)
    if is_eval_in_progress:
        report_exists = check_report_exists(selected_rule_keys, file_base, eval_count)
        if report_exists:
            # Report exists now, remove from pending
            del st.session_state["pending_evaluations"][current_request_key]
            is_eval_in_progress = False

    with col3:
        st.markdown("### 默认评估")

        # Disable button if:
        # 1. No rules selected
        # 2. Evaluation for this exact configuration is already in progress
        button_disabled = len(selected_rule_indices) == 0 or is_eval_in_progress

        if st.button("默认评估", type="primary", key="eval_button", disabled=button_disabled):
            file_base = extract_file_base_name(selected_file)
            report_exists = check_report_exists(selected_rule_keys, file_base, eval_count)

            if report_exists:
                # Show existing reports
                existing_reports = get_existing_reports(selected_rule_keys, file_base, eval_count)
                st.success(f"✅ 评估结论已存在：")
                for report in existing_reports:
                    st.text(f"- {report}")
            else:
                # Start the evaluation with request key
                success = run_evaluation(
                    selected_rule_keys,
                    selected_rule_chinese_list,
                    selected_file,
                    eval_count,
                    current_request_key
                )
                if success:
                    st.rerun()
                else:
                    st.error("❌ 启动评估失败")

        # Show status message if evaluation is in progress
        if is_eval_in_progress:
            pending_info = st.session_state["pending_evaluations"][current_request_key]
            start_time = pending_info.get("start_time", "")
            rules = pending_info.get("rule_keys", [])
            eval_cnt = pending_info.get("eval_count", 0)
            rules_str = "、".join([RULE_NAME_MAP.get(r, r) for r in rules])
            st.warning(f"⏳ 正在评估中：{rules_str} | {eval_cnt}次 | 开始于 {start_time}")
            st.info("💡 请稍后点击「查询评估结果」查看进度")

            # Cancel button to manually cancel the evaluation
            if st.button("取消评估", key="cancel_button"):
                del st.session_state["pending_evaluations"][current_request_key]
                st.rerun()

    with col4:
        st.markdown("### 查询评估结果")
        if st.button("查询评估结果", type="secondary", key="query_button"):
            st.session_state["show_reports"] = True
            st.session_state["return_to"] = "home"
            st.rerun()

    # Auto-refresh mechanism: if there are pending evaluations, refresh every 5 seconds
    if st.session_state.get("pending_evaluations"):
        # Check if any pending evaluations exist
        has_pending = len(st.session_state["pending_evaluations"]) > 0
        if has_pending:
            # Add a placeholder for auto-refresh countdown
            refresh_placeholder = st.empty()
            refresh_placeholder.info("🔄 页面将在 5 秒后自动刷新以检查评估状态...")
            time.sleep(5)
            st.rerun()

    # Show existing reports section
    st.markdown("---")
    st.markdown("### 现有评估报告")

    report_files = get_report_files()
    if report_files:
        report_names = [f.name for f in report_files]
        selected_report = st.selectbox(
            "选择已有报告查看",
            options=report_names,
            key="existing_report_select",
            label_visibility="collapsed"
        )

        if st.button("查看报告", key="view_existing_button"):
            st.session_state["current_report"] = selected_report
            st.session_state["show_reports"] = True
            st.session_state["return_to"] = "home"
            st.rerun()
    else:
        st.info("暂无评估报告")


def render_report_viewer():
    """Render the report viewer page with two side-by-side panels."""
    # Add back button
    if st.button("← 返回首页", key="back_button"):
        st.session_state["show_reports"] = False
        st.rerun()

    st.title("📊 评估报告查看器")

    report_files = get_report_files()

    if not report_files:
        st.warning(f"未找到报告文件: {REPORTS_DIR}")
        return

    # 解析并分组所有报告
    file_names = [f.name for f in report_files]
    reports_by_rule, reports_by_file = get_grouped_reports(file_names)

    # 初始化 session state
    if "report_group_by" not in st.session_state:
        st.session_state["report_group_by"] = "rule"  # "rule" or "file"

    # 分组选择（两个面板共用）
    group_by = st.radio(
        "分组方式:",
        options=["rule", "file"],
        format_func=lambda x: "按规则分组" if x == "rule" else "按文件分组",
        key="group_by_radio",
        horizontal=True
    )
    st.session_state["report_group_by"] = group_by

    # 根据分组方式选择数据源
    source = reports_by_rule if group_by == "rule" else reports_by_file
    all_reports = []
    for group_name, report_list in source.items():
        for report_info in report_list:
            all_reports.append(report_info)

    if not all_reports:
        st.warning("没有可显示的报告")
        return

    # 初始化 session state for two report selections
    if "report1" not in st.session_state:
        st.session_state["report1"] = all_reports[0]["filename"] if all_reports else None
    if "report2" not in st.session_state:
        st.session_state["report2"] = all_reports[1]["filename"] if len(all_reports) > 1 else (all_reports[0]["filename"] if all_reports else None)

    # 初始化 session state for content display mode
    # content_mode: "final_report", "judge", "review"
    if "report1_content_mode" not in st.session_state:
        st.session_state["report1_content_mode"] = "final_report"
    if "report2_content_mode" not in st.session_state:
        st.session_state["report2_content_mode"] = "final_report"

    # Two columns with slightly less than half width each
    col1, col2 = st.columns([0.48, 0.48])

    # 构建分组下拉选项
    def build_grouped_options(source_dict):
        """构建分组下拉选项 [(显示文本, 文件名), ...]"""
        options = []
        for group_name in sorted(source_dict.keys()):
            report_list = source_dict[group_name]
            for report in sorted(report_list, key=lambda x: x["filename"]):
                display_text = f"{group_name}: {report['filename']}"
                options.append((display_text, report["filename"]))
        return options

    grouped_options = build_grouped_options(source)

    # Left panel - Report 1
    with col1:
        st.markdown("### 报告 1")

        # 获取当前选中报告在选项列表中的索引
        current_report1 = st.session_state.get("report1")
        if current_report1 and grouped_options:
            default_idx1 = next((i for i, opt in enumerate(grouped_options) if opt[1] == current_report1), 0)
        else:
            default_idx1 = 0

        selected_idx1 = st.selectbox(
            "选择报告文件",
            options=range(len(grouped_options)),
            index=default_idx1,
            format_func=lambda i: grouped_options[i][0],
            key="report1_select"
        )

        if selected_idx1 is not None and grouped_options:
            report1_name = grouped_options[selected_idx1][1]
            st.session_state["report1"] = report1_name

            # 获取对应的 workflow 目录
            report1_info = parse_report_filename(report1_name)
            workflow_dirs1 = get_workflow_dirs_for_report(report1_info)
            judge_files1 = get_judge_files(workflow_dirs1)
            review_files1 = get_review_files(workflow_dirs1)

            # 所有控制按钮放一行
            col_judge1, btn_judge1, col_review1, btn_review1, btn_final1 = st.columns([3, 1, 3, 1, 1])
            with col_judge1:
                judge_options1 = ["-- 选择 Judge 文件 --"] + judge_files1
                selected_judge1 = st.selectbox(
                    "Judge",
                    options=judge_options1,
                    key="report1_judge_select",
                    label_visibility="collapsed"
                )
            with btn_judge1:
                if st.button("显示", key="btn_report1_judge", disabled=selected_judge1 == "-- 选择 Judge 文件 --"):
                    st.session_state["report1_content_mode"] = "judge"

            with col_review1:
                review_options1 = ["-- 选择 Review 文件 --"] + review_files1
                selected_review1 = st.selectbox(
                    "Review",
                    options=review_options1,
                    key="report1_review_select",
                    label_visibility="collapsed"
                )
            with btn_review1:
                if st.button("显示", key="btn_report1_review", disabled=selected_review1 == "-- 选择 Review 文件 --"):
                    st.session_state["report1_content_mode"] = "review"

            with btn_final1:
                if st.button("最终报告", key="btn_report1_final", disabled=st.session_state["report1_content_mode"] == "final_report"):
                    st.session_state["report1_content_mode"] = "final_report"

            # 根据选中的模式显示内容
            content_mode1 = st.session_state.get("report1_content_mode", "final_report")

            with st.container(height=700, border=True):
                if content_mode1 == "judge" and selected_judge1 and selected_judge1 != "-- 选择 Judge 文件 --":
                    # 显示 Judge 文件内容
                    wf_dir = get_workflow_dir_path(report1_info, workflow_dirs1, selected_judge1)
                    if wf_dir:
                        judge_file_path = wf_dir / "judge" / selected_judge1
                        if judge_file_path.exists():
                            st.markdown(f"**{selected_judge1}**")
                            st.markdown("---")
                            st.markdown(judge_file_path.read_text(encoding="utf-8"))
                elif content_mode1 == "review" and selected_review1 and selected_review1 != "-- 选择 Review 文件 --":
                    # 显示 Review 文件内容
                    wf_dir = get_workflow_dir_path(report1_info, workflow_dirs1, selected_review1)
                    if wf_dir:
                        review_file_path = wf_dir / "review" / selected_review1
                        if review_file_path.exists():
                            st.markdown(f"**{selected_review1}**")
                            st.markdown("---")
                            st.markdown(review_file_path.read_text(encoding="utf-8"))
                else:
                    # 显示最终报告
                    report1_path = REPORTS_DIR / report1_name
                    if report1_path.exists():
                        st.markdown(report1_path.read_text(encoding="utf-8"))
                    else:
                        st.error(f"文件不存在: {report1_path}")

    # Right panel - Report 2
    with col2:
        st.markdown("### 报告 2")

        current_report2 = st.session_state.get("report2")
        if current_report2 and grouped_options:
            # 尝试找到不同的报告作为默认选项2
            default_idx2 = next((i for i, opt in enumerate(grouped_options) if opt[1] == current_report2), 0)
            # 如果只有一个选项或默认就是它，尝试找不同的
            if len(grouped_options) > 1 and default_idx2 == 0:
                default_idx2 = 1
        else:
            default_idx2 = 1 if len(grouped_options) > 1 else 0

        selected_idx2 = st.selectbox(
            "选择报告文件",
            options=range(len(grouped_options)),
            index=min(default_idx2, len(grouped_options) - 1),
            format_func=lambda i: grouped_options[i][0],
            key="report2_select"
        )

        if selected_idx2 is not None and grouped_options:
            report2_name = grouped_options[selected_idx2][1]
            st.session_state["report2"] = report2_name

            # 获取对应的 workflow 目录
            report2_info = parse_report_filename(report2_name)
            workflow_dirs2 = get_workflow_dirs_for_report(report2_info)
            judge_files2 = get_judge_files(workflow_dirs2)
            review_files2 = get_review_files(workflow_dirs2)

            # 所有控制按钮放一行
            col_judge2, btn_judge2, col_review2, btn_review2, btn_final2 = st.columns([3, 1, 3, 1, 1])
            with col_judge2:
                judge_options2 = ["-- 选择 Judge 文件 --"] + judge_files2
                selected_judge2 = st.selectbox(
                    "Judge",
                    options=judge_options2,
                    key="report2_judge_select",
                    label_visibility="collapsed"
                )
            with btn_judge2:
                if st.button("显示", key="btn_report2_judge", disabled=selected_judge2 == "-- 选择 Judge 文件 --"):
                    st.session_state["report2_content_mode"] = "judge"

            with col_review2:
                review_options2 = ["-- 选择 Review 文件 --"] + review_files2
                selected_review2 = st.selectbox(
                    "Review",
                    options=review_options2,
                    key="report2_review_select",
                    label_visibility="collapsed"
                )
            with btn_review2:
                if st.button("显示", key="btn_report2_review", disabled=selected_review2 == "-- 选择 Review 文件 --"):
                    st.session_state["report2_content_mode"] = "review"

            with btn_final2:
                if st.button("最终报告", key="btn_report2_final", disabled=st.session_state["report2_content_mode"] == "final_report"):
                    st.session_state["report2_content_mode"] = "final_report"

            # 根据选中的模式显示内容
            content_mode2 = st.session_state.get("report2_content_mode", "final_report")

            with st.container(height=700, border=True):
                if content_mode2 == "judge" and selected_judge2 and selected_judge2 != "-- 选择 Judge 文件 --":
                    # 显示 Judge 文件内容
                    wf_dir = get_workflow_dir_path(report2_info, workflow_dirs2, selected_judge2)
                    if wf_dir:
                        judge_file_path = wf_dir / "judge" / selected_judge2
                        if judge_file_path.exists():
                            st.markdown(f"**{selected_judge2}**")
                            st.markdown("---")
                            st.markdown(judge_file_path.read_text(encoding="utf-8"))
                elif content_mode2 == "review" and selected_review2 and selected_review2 != "-- 选择 Review 文件 --":
                    # 显示 Review 文件内容
                    wf_dir = get_workflow_dir_path(report2_info, workflow_dirs2, selected_review2)
                    if wf_dir:
                        review_file_path = wf_dir / "review" / selected_review2
                        if review_file_path.exists():
                            st.markdown(f"**{selected_review2}**")
                            st.markdown("---")
                            st.markdown(review_file_path.read_text(encoding="utf-8"))
                else:
                    # 显示最终报告
                    report2_path = REPORTS_DIR / report2_name
                    if report2_path.exists():
                        st.markdown(report2_path.read_text(encoding="utf-8"))
                    else:
                        st.error(f"文件不存在: {report2_path}")


def main():
    # Initialize session state
    if "show_reports" not in st.session_state:
        st.session_state["show_reports"] = False
    if "current_report" not in st.session_state:
        st.session_state["current_report"] = None
    if "pending_evaluations" not in st.session_state:
        st.session_state["pending_evaluations"] = {}

    # Route to appropriate page
    if st.session_state["show_reports"]:
        render_report_viewer()
    else:
        render_homepage()


if __name__ == "__main__":
    main()
