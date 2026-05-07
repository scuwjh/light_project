#!/usr/bin/env python3
"""
将文本中的日期模式转换为数字代码

示例:
    "21/01/2005" -> "2N1C2N1C4N"
    "5th March 1996" -> "1N3C1M1C4N"
"""
import argparse
import collections
import json
import os
import re

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import matplotlib.ticker as ticker
import numpy as np

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.dirname(SCRIPT_DIR)
DATA_DIR = os.path.join(PROJECT_ROOT, "data")
REPORTS_DIR = os.path.join(PROJECT_ROOT, "reports")


def convert_num_str2code(
    text: str,
    treat_space_as_char: bool = True,
    long_char_threshold: int = 4
) -> str:
    """
    把数字字符串转换为数字代码

    参数:
        text: 输入文本
        treat_space_as_char: 是否将空格视为普通字符（默认False，空格单独标记为S）
        long_char_threshold: 连续字符数超过此阈值时标记为LC（默认4）

    示例:
        "21/01/2005" -> "2N1C2N1C4N"
        "12 July 2005" -> "2N1S1M1S4N" (treat_space_as_char=False)
        "12 July 2005" -> "2N1C1M1C4N" (treat_space_as_char=True)
        "Kishanganj" -> "LC" (long_char_threshold=4, 10个字符>4)
    """
    # 月份名称列表（英文）
    months = [
        'january', 'february', 'march', 'april', 'may', 'june',
        'july', 'august', 'september', 'october', 'november', 'december',
        'jan', 'feb', 'mar', 'apr', 'may', 'jun',
        'jul', 'aug', 'sep', 'oct', 'nov', 'dec'
    ]

    # 找到第一个数字或月份的位置，从该位置开始生成 code
    # 需要找到最早出现的数字或月份
    first_digit_pos = None
    first_month_pos = None

    # 查找第一个数字的位置
    for idx, c in enumerate(text):
        if c.isdigit():
            first_digit_pos = idx
            break

    # 查找第一个月份的位置
    text_lower = text.lower()
    min_pos = len(text)
    for month in months:
        match = re.search(r'\b' + month + r'\b', text_lower)
        if match and match.start() < min_pos:
            min_pos = match.start()
    if min_pos < len(text):
        first_month_pos = min_pos

    # 取两者中较早出现的位置
    if first_digit_pos is None and first_month_pos is None:
        # 如果没有数字和月份，检查是否全是字符
        if len(text) > long_char_threshold:
            return "LC"
        else:
            return ""
    elif first_digit_pos is None:
        start_pos = first_month_pos
    elif first_month_pos is None:
        start_pos = first_digit_pos
    else:
        start_pos = min(first_digit_pos, first_month_pos)

    # 从第一个数字或月份的位置开始生成 code
    result = []
    last_nm_index = -1  # 记录最后一个 N 或 M 在 result 中的索引
    i = start_pos

    while i < len(text):
        # 处理连续数字
        if text[i].isdigit():
            count = 0
            while i < len(text) and text[i].isdigit():
                count += 1
                i += 1
            result.append(f"{count}N")
            last_nm_index = len(result) - 1  # 更新最后一个 N 的索引

        # 处理非数字字符（可能是月份或普通字符）
        else:
            # 检查是否为月份的开始
            if text[i].isalpha():
                # 提取完整单词
                word_start = i
                while i < len(text) and text[i].isalpha():
                    i += 1
                word = text[word_start:i].lower()

                # 如果是月份，单独标记
                if word in months:
                    result.append("1M")
                    last_nm_index = len(result) - 1  # 更新最后一个 M 的索引
                    continue
                else:
                    # 不是月份，回退到单词开始位置，作为普通字符处理
                    i = word_start

            # 统计连续的非数字字符（直到遇到下一个数字或月份）
            count = 0
            while i < len(text) and not text[i].isdigit():
                # 检查是否遇到月份
                if text[i].isalpha():
                    # 预读取单词检查是否为月份
                    word_start = i
                    temp_i = i
                    while temp_i < len(text) and text[temp_i].isalpha():
                        temp_i += 1
                    word = text[word_start:temp_i].lower()
                    if word in months:
                        break  # 遇到月份，停止统计

                count += 1
                i += 1

            # 标记为 C 或 LC
            if count > 0:
                if count > long_char_threshold:
                    result.append("LC")
                else:
                    result.append(f"{count}C")

    # 截断到最后一个 N 或 M，确保 code 以数字或月份结尾
    if last_nm_index >= 0:
        result = result[:last_nm_index + 1]

    return ''.join(result)


def _plot_pattern_distribution(pattern_stats: list, reports_dir: str):
    """绘制模式的文本分布和数据分布直方图，取前30个模式。"""
    top_n = min(30, len(pattern_stats))
    top = pattern_stats[:top_n]

    labels = [s['code'] for s in top]
    text_counts = [s['text_count_after_dedup'] for s in top]
    item_counts = [s['item_count'] for s in top]

    x = np.arange(top_n)
    width = 0.4

    fig, axes = plt.subplots(2, 1, figsize=(max(14, top_n * 0.6), 10))
    fig.suptitle(f'Pattern Distribution (Top {top_n})', fontsize=14, fontweight='bold')

    # 文本分布
    ax1 = axes[0]
    bars1 = ax1.bar(x, text_counts, width=width * 2, color='steelblue', alpha=0.85)
    ax1.set_title('Text Distribution per Pattern (after dedup)')
    ax1.set_ylabel('Text Count')
    ax1.set_xticks(x)
    ax1.set_xticklabels(labels, rotation=45, ha='right', fontsize=8)
    ax1.yaxis.set_major_locator(ticker.MaxNLocator(integer=True))
    for bar, val in zip(bars1, text_counts):
        ax1.text(bar.get_x() + bar.get_width() / 2, bar.get_height() + 0.3,
                 str(val), ha='center', va='bottom', fontsize=7)

    # 数据分布
    ax2 = axes[1]
    bars2 = ax2.bar(x, item_counts, width=width * 2, color='darkorange', alpha=0.85)
    ax2.set_title('Data Item Distribution per Pattern')
    ax2.set_ylabel('Item Count')
    ax2.set_xticks(x)
    ax2.set_xticklabels(labels, rotation=45, ha='right', fontsize=8)
    ax2.yaxis.set_major_locator(ticker.MaxNLocator(integer=True))
    for bar, val in zip(bars2, item_counts):
        ax2.text(bar.get_x() + bar.get_width() / 2, bar.get_height() + 0.3,
                 str(val), ha='center', va='bottom', fontsize=7)

    plt.tight_layout()
    out_path = os.path.join(reports_dir, 'pattern_distribution.png')
    plt.savefig(out_path, dpi=150, bbox_inches='tight')
    plt.close()
    print(f"直方图已保存到: {out_path}")


def main():
    parser = argparse.ArgumentParser(description='Pattern deduplication and sampling script')
    parser.add_argument('--input', '-i', required=True, help='Input file path')
    parser.add_argument('--threshold', '-t', type=int, default=50, help='Threshold for pattern sampling (default: 50)')
    parser.add_argument('--output', '-o', type=str, default=None, help='Output file path (default: auto-generated)')
    args = parser.parse_args()

    input_path = args.input
    THRESHOLD = args.threshold

    # 生成输出文件名：去掉 .jsonl 后缀，添加 _pd.jsonl
    if args.output:
        output_path = args.output
    else:
        input_dir = os.path.dirname(input_path)
        input_filename = os.path.basename(input_path)

        # 去掉 .jsonl 后缀
        if input_filename.endswith('.jsonl'):
            base_filename = input_filename[:-6]  # 去掉 .jsonl (6个字符)
        else:
            base_filename = input_filename

        output_filename = base_filename + '_pd.jsonl'
        output_path = os.path.join(input_dir, output_filename)

    print(f"输入文件: {input_path}")
    print(f"输出文件: {output_path}")
    print(f"阈值: {THRESHOLD}")

    print(f"\n读取数据: {input_path}")

    data = []
    with open(input_path, 'r') as f:
        for line in f:
            data.append(json.loads(line))
    print(f"总数据量: {len(data)}")

    # 存储格式: {code: [(text, item_index), ...]}
    code2text = collections.defaultdict(list)
    for item_idx, item in enumerate(data):
        for msc in item['msc_dict']:
            if not msc['from_user']:
                continue
            code = convert_num_str2code(msc['text'])
            if not code:
                continue
            code2text[code].append((msc['text'], item_idx))

    print(f"提取到 {len(code2text)} 种模式")
    print(f"包含文本总数: {sum(len(texts) for texts in code2text.values())}")

    # 统计每种模式的详细信息
    pattern_stats = []
    for code, text_item_list in code2text.items():
        # 按文本去重，保留最后一次出现的 item_idx
        unique_texts = {}
        for text, item_idx in text_item_list:
            unique_texts[text] = item_idx

        # 统计涉及的唯一数据条目数
        unique_items = set(item_idx for _, item_idx in text_item_list)

        pattern_stats.append({
            "code": code,
            "text_count_before_dedup": len(text_item_list),
            "text_count_after_dedup": len(unique_texts),
            "item_count": len(unique_items)
        })

    # 按去重后的文本数量排序
    pattern_stats.sort(key=lambda x: x['text_count_after_dedup'], reverse=True)

    # 保存统计报告（JSON格式）
    stats_output_path = os.path.join(REPORTS_DIR, "pattern_statistics.json")
    print(f"\n保存统计报告到: {stats_output_path}")
    with open(stats_output_path, 'w') as f:
        json.dump({
            "total_patterns": len(code2text),
            "total_texts_before_dedup": sum(len(texts) for texts in code2text.values()),
            "total_texts_after_dedup": sum(s['text_count_after_dedup'] for s in pattern_stats),
            "patterns": pattern_stats
        }, f, ensure_ascii=False, indent=4)

    # 保存统计报告（TXT格式）
    txt_output_path = os.path.join(REPORTS_DIR, "pattern_statistics.txt")
    print(f"保存统计文本到: {txt_output_path}")
    with open(txt_output_path, 'w', encoding='utf-8') as f:
        # 写入表头
        f.write(f"{'模式':<30}\t{'数据量':<10}\t{'去重前文本数':<15}\t{'去重后文本数':<15}\n")
        f.write("-" * 80 + "\n")
        # 写入每种模式的统计信息
        for stat in pattern_stats:
            f.write(f"{stat['code']:<30}\t{stat['item_count']:<10}\t{stat['text_count_before_dedup']:<15}\t{stat['text_count_after_dedup']:<15}\n")

    # 打印统计摘要
    print("\n=== 统计摘要 ===")
    print(f"总模式数: {len(code2text)}")
    print(f"去重前文本总数: {sum(len(texts) for texts in code2text.values())}")
    print(f"去重后文本总数: {sum(s['text_count_after_dedup'] for s in pattern_stats)}")
    print(f"\n前10个最常见的模式:")
    for i, stat in enumerate(pattern_stats[:10], 1):
        print(f"  {i}. {stat['code']}: {stat['text_count_after_dedup']}个文本, {stat['item_count']}条数据")

    # ========== 绘制直方图 ==========
    _plot_pattern_distribution(pattern_stats, REPORTS_DIR)

    # ========== 新的采样收集逻辑 ==========
    print("\n=== 开始智能采样 ===")

    # 步骤 1: 构建双向映射
    print("构建双向映射...")
    item_to_patterns = collections.defaultdict(set)  # {item_idx: {pattern1, pattern2, ...}}
    pattern_to_items = collections.defaultdict(set)  # {pattern: {item_idx1, item_idx2, ...}}

    for code, text_item_list in code2text.items():
        for text, item_idx in text_item_list:
            item_to_patterns[item_idx].add(code)
            pattern_to_items[code].add(item_idx)

    print(f"数据条目数: {len(item_to_patterns)}")
    print(f"模式种类数: {len(pattern_to_items)}")

    # 步骤 2: 按模式出现频率从小到大排序（优先处理小众模式）
    print("按频率排序模式...")
    sorted_patterns = sorted(pattern_to_items.items(), key=lambda x: len(x[1]))

    # 步骤 3: 实现阈值控制的数据选择
    print(f"使用阈值: {THRESHOLD}")

    pattern_selected_count = collections.defaultdict(int)  # 每个模式已选中的数据量
    selected_items = set()  # 已选中的数据索引集合

    for pattern, item_set in sorted_patterns:
        # 如果当前模式已选中的数据量已达到阈值，跳过
        if pattern_selected_count[pattern] >= THRESHOLD:
            continue

        # 从该模式对应的数据列表中补充数据
        for item_idx in item_set:
            # 如果该数据已被选中，跳过
            if item_idx in selected_items:
                continue

            # 检查选中这条数据后，当前模式的计数是否会超过阈值
            if pattern_selected_count[pattern] >= THRESHOLD:
                break

            # 选中这条数据
            selected_items.add(item_idx)

            # 更新该数据包含的所有模式的计数
            for p in item_to_patterns[item_idx]:
                pattern_selected_count[p] += 1

    # 步骤 4: 保存选中的数据
    print(f"\n选中数据量: {len(selected_items)}")

    # 构建选中的数据列表
    selected_data = [data[idx] for idx in sorted(selected_items)]

    # 保存到文件
    print(f"保存到: {output_path}")
    with open(output_path, 'w', encoding='utf-8') as f:
        for item in selected_data:
            f.write(json.dumps(item, ensure_ascii=False) + '\n')

    # 打印统计信息
    print(f"\n=== 采样结果 ===")
    print(f"选中数据量: {len(selected_items)}")
    patterns_with_data = [p for p, count in pattern_selected_count.items() if count > 0]
    print(f"涉及模式数: {len(patterns_with_data)}")
    if pattern_selected_count:
        avg_count = sum(pattern_selected_count.values()) / len(pattern_selected_count)
        print(f"平均每个模式的数据量: {avg_count:.2f}")

    # 统计达到阈值的模式数量
    patterns_at_threshold = sum(1 for count in pattern_selected_count.values() if count >= THRESHOLD)
    print(f"达到阈值({THRESHOLD})的模式数: {patterns_at_threshold}")

    print(f"\n完成！")


if __name__ == "__main__":
    main()
