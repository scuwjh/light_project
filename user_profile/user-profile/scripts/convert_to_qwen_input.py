#!/usr/bin/env python3
"""
将 profile_recognition.jsonl 转换为 qwen_input.jsonl (ms-swift 训练格式)

输入格式:
    {"msc_dict": [...], "order_id": "...", "profile": {...}}

输出格式:
    {"messages": [
        {"role": "system", "content": "..."},
        {"role": "user", "content": "..."},
        {"role": "assistant", "content": "..."},
        {"role": "assistant", "content": "..."}
    ]}
"""
import argparse
import json
import os
from datetime import datetime


# 获取项目根目录
SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.dirname(SCRIPT_DIR)
DATA_DIR = os.path.join(PROJECT_ROOT, "data")


SYSTEM_PROMPT = "你是一个信息提取助手。从对话中提取用户(User)和相关人物(Others)的姓名、性别、生日、年龄、关系。"


def build_user_content(msc_dict):
    """将 msc_dict 转换为紧凑文本格式"""
    if not msc_dict:
        return ""
    first_ts = msc_dict[0].get('ts_ms', 0)
    dt = datetime.fromtimestamp(first_ts / 1000)
    lines = [f"[{dt.strftime('%Y-%m-%d %H:%M:%S')}]"]
    for ms in msc_dict:
        prefix = "user:" if ms.get('from_user') else "advisor:"
        text = ms.get('text', ms.get('msg', '')).replace("\n", " ").strip()
        lines.append(prefix + text)
    return "\n".join(lines)


def build_assistant_content(user_profile, others):
    """构建 assistant content，user 和 others 合并在一条"""
    name = user_profile.get('name') or 'none'
    gender = user_profile.get('gender') or 'none'
    dob = user_profile.get('dob') or 'none'
    age = user_profile.get('age')
    age_str = str(age) if age is not None else 'none'
    content = f"<name> {name}<gender> {gender}<dob> {dob}<age> {age_str}"

    for person in (others or []):
        p_name = person.get('name') or 'none'
        p_gender = person.get('gender') or 'none'
        p_dob = person.get('dob') or 'none'
        p_age = person.get('age')
        p_age_str = str(p_age) if p_age is not None else 'none'
        p_relation = person.get('relation') or 'none'
        content += f"<others><name> {p_name}<gender> {p_gender}<dob> {p_dob}<age> {p_age_str}<relation> {p_relation}"

    return content


def convert_profile_to_qwen_format(input_path, output_path):
    """转换数据格式"""
    print(f"读取数据: {input_path}")

    data = []
    with open(input_path, 'r', encoding='utf-8') as f:
        for line in f:
            data.append(json.loads(line))

    print(f"总数据量: {len(data)}")

    converted = []
    for item in data:
        messages = [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": build_user_content(item.get('msc_dict', []))}
        ]

        if 'profile' in item:
            profile = item['profile']
            messages.append({"role": "assistant", "content": build_assistant_content(profile.get('user', {}), profile.get('others', []))})

        converted.append({"messages": messages})

    # 保存结果
    print(f"保存到: {output_path}")
    with open(output_path, 'w', encoding='utf-8') as f:
        for item in converted:
            f.write(json.dumps(item, ensure_ascii=False) + '\n')

    print(f"完成！共转换 {len(converted)} 条数据")


def main():
    """主函数"""
    parser = argparse.ArgumentParser(description='将 profile_recognition.jsonl 转换为 qwen_input.jsonl')
    parser.add_argument('input_path', help='输入文件路径')
    parser.add_argument('--output', '-o', default=None, help='输出文件路径（默认：输入文件名_qwen_input.jsonl）')
    args = parser.parse_args()

    # 如果没有指定输出路径，自动生成
    if args.output is None:
        input_dir = os.path.dirname(args.input_path)
        input_filename = os.path.basename(args.input_path)

        # 去掉 .jsonl 后缀
        if input_filename.endswith('.jsonl'):
            base_filename = input_filename[:-6]
        else:
            base_filename = input_filename

        output_filename = base_filename + '_qwen_input.jsonl'
        output_path = os.path.join(input_dir, output_filename)
    else:
        output_path = args.output

    convert_profile_to_qwen_format(args.input_path, output_path)


if __name__ == "__main__":
    main()
