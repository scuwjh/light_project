#!/usr/bin/env python3
# generate_dashboard.py  —— 最终适配版（已适配你日志格式）
import os
import re
import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots

RESULTS_DIR = "./qwen3-8b-small-bench/results"

def parse_log_file(log_path):
    with open(log_path, 'r', encoding='utf-8') as f:
        text = f.read()

    data = {}
    data['config'] = os.path.basename(log_path).replace('.log', '')

    # 更宽松的正则匹配（支持你日志中的格式）
    patterns = {
        'req_throughput':     r'Request throughput \(req/s\):\s*([\d.]+)',
        'output_tok_per_sec': r'Output token throughput \(tok/s\):\s*([\d.]+)',
        'ttft_mean':          r'Mean TTFT \(ms\):\s*([\d.]+)',
        'ttft_p99':           r'P99 TTFT \(ms\):\s*([\d.]+)',
        'tpot_mean':          r'Mean TPOT \(ms\):\s*([\d.]+)',
        'tpot_p99':           r'P99 TPOT \(ms\):\s*([\d.]+)',
    }

    for key, pattern in patterns.items():
        m = re.search(pattern, text, re.IGNORECASE | re.DOTALL)
        if m:
            data[key] = float(m.group(1))
            print(f"✅ {data['config']:35} → {key:20} = {data[key]}")
        else:
            data[key] = None
            print(f"❌ {data['config']:35} → {key:20} 未找到")

    return data

# ==================== 读取所有 .log 文件 ====================
files = [f for f in os.listdir(RESULTS_DIR) if f.endswith('.log') and 'server' not in f.lower()]
print(f"发现 {len(files)} 个测试结果文件\n")

data_list = []
for f in sorted(files):
    path = os.path.join(RESULTS_DIR, f)
    print(f"正在解析: {f}")
    try:
        row = parse_log_file(path)
        if row.get('req_throughput') is not None:
            data_list.append(row)
    except Exception as e:
        print(f"解析失败 {f}: {e}")

df = pd.DataFrame(data_list)
print(f"\n最终成功提取 {len(df)} 条有效数据\n")
print(df.to_string())

if df.empty:
    print("\n❌ 仍然没有提取到数据，请把任意一个 .log 文件完整内容发给我，我继续调整")
    exit(1)

# ==================== 生成 Dashboard ====================
fig = make_subplots(
    rows=3, cols=2,
    subplot_titles=(
        "Request Throughput (req/s)",
        "Output Token Throughput (tok/s)",
        "Mean TTFT (ms)",
        "P99 TTFT (ms)",
        "Mean TPOT (ms)",
        "P99 TPOT (ms)"
    ),
    vertical_spacing=0.15
)

metrics = [
    ('req_throughput',     'Request Throughput'),
    ('output_tok_per_sec', 'Output Token Throughput'),
    ('ttft_mean',          'Mean TTFT'),
    ('ttft_p99',           'P99 TTFT'),
    ('tpot_mean',          'Mean TPOT'),
    ('tpot_p99',           'P99 TPOT')
]

for i, (col, title) in enumerate(metrics, 1):
    row = (i-1)//2 + 1
    col_idx = (i-1)%2 + 1
    fig.add_trace(
        go.Bar(x=df['config'], y=df[col], text=df[col].round(2), textposition='auto'),
        row=row, col=col_idx
    )

fig.update_layout(
    title="Qwen3-8B + 单卡 3090 Benchmark Dashboard",
    height=1100,
    template="plotly_white",
    showlegend=False
)

html_path = os.path.join(RESULTS_DIR, "dashboard.html")
fig.write_html(html_path)

print(f"\n🎉 Dashboard 生成成功！")
print(f"📂 文件路径: {html_path}")
print("请用浏览器直接打开 dashboard.html 查看完整图表")