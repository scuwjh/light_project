#!/usr/bin/env python3
"""
将 badcases_full_v1_ckpt2300_dob.jsonl 转换为 Label Studio 可导入的格式
只需要一个备注说明输入框
"""
import json
import sys
from pathlib import Path


def convert_msc_dict_to_msc_list(msc_dict):
    """
    将 msc_dict 格式转换为 Label Studio 的 msc_list 格式
    非User的消息设置为Advisor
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
    转换 badcases 为 Label Studio 导入格式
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

                # 提取 real_profile 和 qwen_profile 结果
                real_profile = data.get('real_profile', {})
                qwen_profile = data.get('qwen_profile', {})

                # 构建对比信息
                comparison_info = format_comparison_summary(real_profile, qwen_profile)

                # 构建 Label Studio 任务格式
                task = {
                    "data": {
                        "conversation_id": data.get('order_id', ''),
                        "idx": line_num,
                        "msc_list": msc_list,

                        # 添加两个结果 - 转换为 JSON 字符串
                        "real_profile": json.dumps(real_profile, ensure_ascii=False, indent=2),
                        "qwen_profile": json.dumps(qwen_profile, ensure_ascii=False, indent=2),

                        # 添加摘要信息
                        "sample_info": f"Badcase #{line_num} - Order: {data.get('order_id', '')[:30]}...",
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


def format_comparison_summary(real_profile, qwen_profile):
    """
    格式化 real_profile 和 qwen_profile 的对比摘要
    """
    summary_parts = []

    # Name 对比
    real_name = real_profile.get('name', 'N/A')
    qwen_name = qwen_profile.get('name', 'N/A')
    if real_name != qwen_name:
        summary_parts.append(f"Name: real='{real_name}' vs qwen='{qwen_name}'")
    else:
        summary_parts.append(f"Name: '{real_name}' (相同)")

    # DOB 对比
    real_dob = real_profile.get('dob', 'N/A')
    qwen_dob = qwen_profile.get('dob', 'N/A')
    if real_dob != qwen_dob:
        summary_parts.append(f"DOB: real='{real_dob}' vs qwen='{qwen_dob}'")
    else:
        summary_parts.append(f"DOB: '{real_dob}' (相同)")

    # Age 对比
    real_age = real_profile.get('age', 'N/A')
    qwen_age = qwen_profile.get('age', 'N/A')
    if real_age != qwen_age:
        summary_parts.append(f"Age: real='{real_age}' vs qwen='{qwen_age}'")
    else:
        summary_parts.append(f"Age: '{real_age}' (相同)")

    # Gender 对比
    real_gender = real_profile.get('gender', 'N/A')
    qwen_gender = qwen_profile.get('gender', 'N/A')
    if real_gender != qwen_gender:
        summary_parts.append(f"Gender: real='{real_gender}' vs qwen='{qwen_gender}'")
    else:
        summary_parts.append(f"Gender: '{real_gender}' (相同)")

    # 检查是否有错误
    if 'error' in qwen_profile:
        summary_parts.append(f"⚠️ Qwen Error: {qwen_profile.get('error')}")

    return " | ".join(summary_parts)


if __name__ == "__main__":
    # 输入输出文件路径
    input_file = "/data/wangjiahao/wjh_project/user_profile/user-profile/data/dataset/badcases_full_v1_ckpt2300_dob.jsonl"
    output_file = "/data/wangjiahao/wjh_project/user_profile/user-profile/data/dataset/badcases_full_v1_ckpt2300_dob_label_studio.jsonl"

    # 执行转换
    convert_to_label_studio_format(input_file, output_file)
