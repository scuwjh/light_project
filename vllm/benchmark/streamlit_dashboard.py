#!/usr/bin/env python3
# -*- coding: utf-8 -*-
import streamlit as st
import pandas as pd
import plotly.express as px
import sys
import argparse
from pathlib import Path

# ====================== 命令行参数解析 ======================
def parse_args():
    parser = argparse.ArgumentParser()
    parser.add_argument("--csv", type=str, required=False,
                        help="summary.csv 的完整路径（推荐方式）")
    return parser.parse_known_args()[0]

args = parse_args()

st.set_page_config(page_title="vLLM 多维度 Benchmark Dashboard", layout="wide")
st.title("🚀 vLLM 多维度 Benchmark 可视化 Dashboard")

# ====================== 加载数据 ======================
@st.cache_data
def load_data(csv_path: str):
    if not Path(csv_path).exists():
        st.error(f"❌ 文件不存在：{csv_path}")
        st.stop()
    df = pd.read_csv(csv_path)
    # 自动区分参数列和指标列
    param_cols = [col for col in df.columns if col.startswith((
        'enable_', 'max_', 'gpu_', 'quantization', 'kv_cache', 'dataset_name', 
        '_benchmark_name', 'tensor_parallel_size', 'random_input_len'
    ))]
    metric_cols = [col for col in df.columns if col in [
        'request_throughput', 'output_throughput', 'total_token_throughput',
        'mean_ttft_ms', 'p99_ttft_ms', 'mean_tpot_ms', 'p99_tpot_ms',
        'mean_itl_ms', 'p99_itl_ms', 'duration', 'completed'
    ]]
    return df, param_cols, metric_cols

# 优先使用命令行传入的路径
if args.csv:
    csv_path = args.csv
    st.sidebar.success(f"✅ 已加载：{Path(csv_path).name}")
else:
    # 兼容手动上传（作为备用）
    uploaded = st.sidebar.file_uploader("或手动上传 summary.csv", type=["csv"])
    if uploaded is None:
        st.info("请使用命令行参数 `--csv` 指定 summary.csv 路径")
        st.stop()
    csv_path = uploaded

df, param_cols, metric_cols = load_data(csv_path)

# ====================== 左侧过滤器 ======================
st.sidebar.header("🔍 过滤条件")
filtered_df = df.copy()

for col in param_cols:
    if df[col].nunique() > 1:
        unique_vals = sorted(df[col].unique().astype(str))
        selected = st.sidebar.multiselect(f"{col}", unique_vals, default=unique_vals)
        filtered_df = filtered_df[filtered_df[col].astype(str).isin(selected)]

selected_metrics = st.sidebar.multiselect(
    "选择要对比的指标", metric_cols,
    default=["request_throughput", "p99_ttft_ms", "output_throughput"]
)

# ====================== 主界面 Tab ======================
tab1, tab2, tab3, tab4 = st.tabs(["📊 整体对比", "📈 关键指标", "🔀 维度对比", "📋 原始数据"])

with tab1:
    st.subheader("整体性能对比")
    st.dataframe(filtered_df[["_benchmark_name"] + selected_metrics].style.background_gradient(cmap="RdYlGn"), height=600)

with tab2:
    st.subheader("关键指标分布")
    for metric in selected_metrics:
        fig = px.box(filtered_df, x="_benchmark_name", y=metric, color="_benchmark_name", title=metric)
        st.plotly_chart(fig, use_container_width=True)

with tab3:
    st.subheader("维度交叉对比")
    x_axis = st.selectbox("X 轴维度", param_cols, index=0)
    color_dim = st.selectbox("颜色/分组维度", param_cols, index=1)
    fig = px.bar(filtered_df, x=x_axis, y=selected_metrics[0], color=color_dim, barmode="group")
    st.plotly_chart(fig, use_container_width=True)

with tab4:
    st.subheader("原始数据（可筛选导出）")
    st.dataframe(filtered_df, height=800)
    csv_download = filtered_df.to_csv(index=False).encode()
    st.download_button("💾 下载当前过滤后的 CSV", csv_download, "filtered_results.csv", "text/csv")

st.success(f"共加载 {len(df)} 条记录，当前过滤后剩余 {len(filtered_df)} 条")