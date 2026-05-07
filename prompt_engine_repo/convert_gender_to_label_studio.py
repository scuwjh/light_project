#!/usr/bin/env python3
"""
将 llm_t5_diff/gender.jsonl 转换为 Label Studio 可导入的格式
用于对比 llm_user 和 t5_user 的提取结果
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
    转换 gender.jsonl 为 Label Studio 导入格式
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

                # 提取 llm_user 和 t5_user 结果
                llm_user = data.get('llm_user', {})
                t5_user = data.get('t5_user', {})

                # 构建对比信息
                comparison_info = format_comparison_summary(llm_user, t5_user)

                # 构建 Label Studio 任务格式
                task = {
                    "data": {
                        "conversation_id": data.get('order_id', ''),
                        "idx": line_num,
                        "msc_list": msc_list,

                        # 添加两个模型的提取结果 - 转换为 JSON 字符串
                        "llm_result": json.dumps(llm_user, ensure_ascii=False, indent=2),
                        "t5_result": json.dumps(t5_user, ensure_ascii=False, indent=2),

                        # 添加摘要信息
                        "sample_info": f"对比案例 #{line_num} - Order: {data.get('order_id', '')[:30]}...",
                        "comparison_summary": comparison_info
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


def format_comparison_summary(llm_user, t5_user):
    """
    格式化 llm_user 和 t5_user 的对比摘要
    """
    summary_parts = []

    # Name 对比
    llm_name = llm_user.get('name', 'N/A')
    t5_name = t5_user.get('name', 'N/A')
    if llm_name != t5_name:
        summary_parts.append(f"Name: llm='{llm_name}' vs t5='{t5_name}'")
    else:
        summary_parts.append(f"Name: '{llm_name}' (相同)")

    # DOB 对比
    llm_dob = llm_user.get('dob', 'N/A')
    t5_dob = t5_user.get('dob', 'N/A')
    if llm_dob != t5_dob:
        summary_parts.append(f"DOB: llm='{llm_dob}' vs t5='{t5_dob}'")
    else:
        summary_parts.append(f"DOB: '{llm_dob}' (相同)")

    # Age 对比
    llm_age = llm_user.get('age', 'N/A')
    t5_age = t5_user.get('age', 'N/A')
    if llm_age != t5_age:
        summary_parts.append(f"Age: llm='{llm_age}' vs t5='{t5_age}'")
    else:
        summary_parts.append(f"Age: '{llm_age}' (相同)")

    # Gender 对比
    llm_gender = llm_user.get('gender', 'N/A')
    t5_gender = t5_user.get('gender', 'N/A')
    if llm_gender != t5_gender:
        summary_parts.append(f"Gender: llm='{llm_gender}' vs t5='{t5_gender}'")
    else:
        summary_parts.append(f"Gender: '{llm_gender}' (相同)")

    return " | ".join(summary_parts)


if __name__ == "__main__":
    # 输入输出文件路径
    input_file = "/data/wangjiahao/wjh_project/user_profile/user-profile/data/llm_t5_diff/gender.jsonl"
    output_file = "/data/wangjiahao/wjh_project/user_profile/user-profile/data/llm_t5_diff/gender_label_studio.jsonl"

    # 执行转换
    convert_to_label_studio_format(input_file, output_file)
