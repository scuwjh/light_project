#!/usr/bin/env python3
"""
从标注结果中找出备注说明同时包含"dob"、"歧义"、"消解"的数据
以及特定备注的数据
并从原始文件中提取完整信息（包含msc_dict）
"""
import json
import sys

def find_matching_annotations(annotation_file, original_file, output_file):
    """
    找出备注说明同时包含"dob"、"歧义"、"消解"的数据
    以及特定备注的数据
    """
    # 读取标注结果，找出符合条件的conversation_id
    matching_ids = set()
    keywords = ["dob", "歧义", "消解"]

    # 特定要包含的备注
    specific_notes = [
        "可根据person的dob推理出是8月6日",
        "可根据person dob消除歧义"
    ]

    print(f"📁 读取标注结果: {annotation_file}")
    with open(annotation_file, 'r', encoding='utf-8') as f:
        for line in f:
            if not line.strip():
                continue

            data = json.loads(line.strip())
            notes = data.get('notes', '')

            matched = False

            # 检查是否同时包含所有关键词（与关系）
            if all(keyword in notes for keyword in keywords):
                matched = True
                print(f"  ✓ 严格匹配: {notes}")

            # 检查是否是特定备注
            for specific in specific_notes:
                if specific in notes:
                    matched = True
                    print(f"  ✓ 特定匹配: {notes}")
                    break

            if matched:
                matching_ids.add(data.get('conversation_id'))

    print(f"\n✅ 找到 {len(matching_ids)} 条符合条件的数据")
    print(f"🔍 匹配条件: (dob AND 歧义 AND 消解) OR 特定备注")

    # 从原始文件中提取完整数据
    matching_data = []

    print(f"\n📁 读取原始数据: {original_file}")
    with open(original_file, 'r', encoding='utf-8') as f:
        for line in f:
            if not line.strip():
                continue

            data = json.loads(line.strip())
            order_id = data.get('order_id')

            if order_id in matching_ids:
                matching_data.append(data)

    print(f"✅ 从原始文件中提取了 {len(matching_data)} 条完整数据")

    # 保存结果
    with open(output_file, 'w', encoding='utf-8') as f:
        for item in matching_data:
            f.write(json.dumps(item, ensure_ascii=False) + '\n')

    print(f"\n✅ 结果已保存到: {output_file}")
    print(f"📊 共 {len(matching_data)} 条数据（包含完整的 msc_dict）")

    return len(matching_data)


if __name__ == "__main__":
    # 文件路径
    annotation_file = "/data/wangjiahao/wjh_project/user_profile/user-profile/data/dataset/badcase_annotations_export.jsonl"
    original_file = "/data/wangjiahao/wjh_project/user_profile/user-profile/data/dataset/badcases_full_v1_ckpt2300_dob.jsonl"
    output_file = "/data/wangjiahao/wjh_project/user_profile/user-profile/data/dataset/badcases_dob_ambiguity_resolution_v2.jsonl"

    # 执行查找
    find_matching_annotations(annotation_file, original_file, output_file)
