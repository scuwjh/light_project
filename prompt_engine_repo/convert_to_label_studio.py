#!/usr/bin/env python3
"""
将 discrepancies_with_msc.jsonl 转换为 Label Studio 可导入的格式
"""
import json
import sys
from pathlib import Path


def convert_msc_dict_to_msc_list(msc_dict):
    """
    将 msc_dict 格式转换为 Label Studio 的 msc_list 格式

    msc_dict: [{"from_user": true, "text": "...", "ts_ms": ...}, ...]
    msc_list: [{"author": "User", "text": "..."}, ...]
    """
    msc_list = []
    for msg in msc_dict:
        author = "User" if msg.get('from_user') else "Advisor"
        msc_list.append({
            "author": author,
            "text": msg.get('text', '')
        })
    return msc_list


def convert_to_label_studio_format(input_file, output_file):
    """
    转换 discrepancies_with_msc.jsonl 为 Label Studio 导入格式
    """
    tasks = []

    with open(input_file, 'r', encoding='utf-8') as f:
        for line_num, line in enumerate(f, 1):
            if not line.strip():
                continue

            try:
                data = json.loads(line.strip())

                # 转换 msc_dict 为 msc_list
                msc_dict = data.get('msc_dict', [])
                msc_list = convert_msc_dict_to_msc_list(msc_dict)

                # 构建 Label Studio 任务格式
                task = {
                    "data": {
                        "conversation_id": data.get('order_id', ''),
                        "idx": data.get('idx', line_num),
                        "msc_list": msc_list,

                        # 添加差异信息供标注参考 - 转换为 JSON 字符串
                        "v1_result": json.dumps(data.get('v1_result', {}), ensure_ascii=False, indent=2),
                        "llm_result": json.dumps(data.get('llm_result', {}), ensure_ascii=False, indent=2),
                        "discrepancies": json.dumps(data.get('discrepancies', {}), ensure_ascii=False, indent=2),

                        # 添加摘要信息
                        "sample_info": f"对比案例 #{data.get('idx', line_num)} - Order: {data.get('order_id', '')[:20]}...",
                        "info_summary": format_discrepancy_summary(data)
                    }
                }

                tasks.append(task)

            except json.JSONDecodeError as e:
                print(f"警告: 第 {line_num} 行 JSON 解析失败: {e}", file=sys.stderr)
                continue

    # 保存为 JSONL 格式
    with open(output_file, 'w', encoding='utf-8') as f:
        for task in tasks:
            f.write(json.dumps(task, ensure_ascii=False) + '\n')

    print(f"✅ 转换完成！")
    print(f"📊 共转换 {len(tasks)} 条数据")
    print(f"📁 输出文件: {output_file}")

    return len(tasks)


def format_discrepancy_summary(data):
    """
    格式化差异摘要信息
    """
    discrepancies = data.get('discrepancies', {})
    summary_parts = []

    # others_info 差异
    if 'others_info_count' in discrepancies:
        others_info = discrepancies['others_info_count']
        v1_count = others_info.get('v1', 0)
        llm_count = others_info.get('llm', 0)

        if v1_count != llm_count:
            summary_parts.append(f"others_info数量差异: v1={v1_count}, llm={llm_count}")

            # 显示 LLM 提取的额外信息
            llm_data = others_info.get('llm_data', [])
            if llm_data:
                for person in llm_data:
                    name = person.get('name', 'Unknown')
                    relationship = person.get('relationship', 'unknown')
                    summary_parts.append(f"  - LLM提取: {name} ({relationship})")

    return " | ".join(summary_parts) if summary_parts else "无明显差异"


if __name__ == "__main__":
    # 输入输出文件路径
    input_file = "/data/wangjiahao/wjh_project/user_profile/user-profile/tests/discrepancies_with_msc.jsonl"
    output_file = "/data/wangjiahao/wjh_project/user_profile/user-profile/tests/discrepancies_label_studio.jsonl"

    # 执行转换
    convert_to_label_studio_format(input_file, output_file)
