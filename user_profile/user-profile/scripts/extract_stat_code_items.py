#!/usr/bin/env python3
"""
从 stat_code2text.json 中提取所有 item_idx，
然后从 robot_ctx_and_output.jsonl.0530.10k 中提取对应的完整记录
"""
import json
import os

# 获取项目根目录
SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.dirname(SCRIPT_DIR)
DATA_DIR = os.path.join(PROJECT_ROOT, "data")
REPORTS_DIR = os.path.join(PROJECT_ROOT, "reports")

# 输入输出文件
INPUT_PATTERNS = os.path.join(REPORTS_DIR, "stat_code2text.json")
INPUT_DATA = os.path.join(DATA_DIR, "robot_ctx_and_output.jsonl.0530.10k")
OUTPUT_FILE = os.path.join(DATA_DIR, "stat_code2text_items.jsonl")


def main():
    """主函数"""
    # 1. 读取 stat_code2text.json，收集所有 item_idx
    print(f"读取模式文件: {INPUT_PATTERNS}")
    with open(INPUT_PATTERNS, 'r') as f:
        pattern_data = json.load(f)

    item_indices = set()
    pattern_count = 0
    text_count = 0

    for pattern, texts in pattern_data.items():
        pattern_count += 1
        for item in texts:
            text_count += 1
            item_indices.add(item['item_idx'])

    print(f"  模式数量: {pattern_count}")
    print(f"  文本数量: {text_count}")
    print(f"  唯一 item_idx 数量: {len(item_indices)}")
    print(f"  item_idx 范围: {min(item_indices)} - {max(item_indices)}")

    # 2. 遍历原始数据，提取匹配记录
    print(f"\n读取原始数据: {INPUT_DATA}")
    extracted_items = []

    with open(INPUT_DATA, 'r') as f:
        for idx, line in enumerate(f):
            if idx in item_indices:
                item = json.loads(line)
                extracted_items.append(item)

            # 进度显示
            if (idx + 1) % 2000 == 0:
                print(f"  已处理 {idx + 1} 条，已提取 {len(extracted_items)} 条...")

    print(f"\n总共提取了 {len(extracted_items)} 条数据")

    # 验证是否全部找到
    if len(extracted_items) != len(item_indices):
        print(f"⚠️  警告: 提取数量 ({len(extracted_items)}) 与预期 ({len(item_indices)}) 不匹配")
    else:
        print(f"✓ 所有记录已成功提取")

    # 3. 写入输出文件
    print(f"\n写入到: {OUTPUT_FILE}")
    with open(OUTPUT_FILE, 'w') as f:
        for item in extracted_items:
            f.write(json.dumps(item, ensure_ascii=False) + '\n')

    print(f"✓ 完成！已保存 {len(extracted_items)} 条数据")


if __name__ == "__main__":
    main()
