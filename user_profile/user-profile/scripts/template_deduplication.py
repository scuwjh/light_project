#!/usr/bin/env python3
"""
模板数据降重脚本

对输入文件中的用户画像模板数据进行降重，将模板数据的比例降到总数据的10%。

模板格式:
    Name: User_958865174
    Gender: Female
    Date of Birth: 13-10-1980
    Time of Birth: 5:30 PM
    Birth Place: Hyderabad ,Telangana ,India
"""
import argparse
import json
import os
import random
import re


def matches_template(text):
    """检查文本是否匹配用户画像模板"""
    pattern = r'^Name:\s+.+\nGender:\s+(Male|Female|Other)\nDate of Birth:\s+\d{1,2}-\d{1,2}-\d{4}\nTime of Birth:\s+\d{1,2}:\d{2}\s+(AM|PM)\nBirth Place:\s+.+'
    return re.match(pattern, text, re.MULTILINE) is not None


def get_first_user_message(msc_dict):
    """获取第一条用户消息"""
    for msg in msc_dict:
        if msg.get('from_user'):
            return msg.get('text', '')
    return None


def main():
    parser = argparse.ArgumentParser(description='模板数据降重脚本')
    parser.add_argument('--input', '-i', required=True, help='输入文件路径')
    parser.add_argument('--output', '-o', type=str, default=None, help='输出文件路径（默认自动生成 _td.jsonl）')
    parser.add_argument('--target-ratio', '-r', type=float, default=0.1, help='目标模板数据比例 (默认: 0.1)')
    parser.add_argument('--seed', '-s', type=int, default=42, help='随机种子 (默认: 42)')
    args = parser.parse_args()

    input_path = args.input
    target_ratio = args.target_ratio
    random.seed(args.seed)

    # 生成输出文件名：去掉 .jsonl 后缀，添加 _td.jsonl
    if args.output:
        output_path = args.output
    else:
        input_dir = os.path.dirname(input_path)
        input_filename = os.path.basename(input_path)

        # 去掉 .jsonl 后缀
        if input_filename.endswith('.jsonl'):
            base_filename = input_filename[:-6]
        else:
            base_filename = input_filename

        output_filename = base_filename + '_td.jsonl'
        output_path = os.path.join(input_dir, output_filename)

    print(f"输入文件: {input_path}")
    print(f"输出文件: {output_path}")
    print(f"目标模板比例: {target_ratio*100:.1f}%")

    # 读取数据并分类
    print(f"\n读取数据...")
    template_data = []
    non_template_data = []

    with open(input_path, 'r', encoding='utf-8') as f:
        for line in f:
            item = json.loads(line)
            first_msg = get_first_user_message(item['msc_dict'])

            if first_msg and matches_template(first_msg):
                template_data.append(item)
            else:
                non_template_data.append(item)

    total_count = len(template_data) + len(non_template_data)
    template_count = len(template_data)
    non_template_count = len(non_template_data)

    print(f"总数据量: {total_count}")
    print(f"模板数据: {template_count} ({template_count/total_count*100:.2f}%)")
    print(f"非模板数据: {non_template_count} ({non_template_count/total_count*100:.2f}%)")

    # 计算需要保留的模板数据量
    # 目标: template / (template + non_template) = target_ratio
    # 即: template = target_ratio * (template + non_template)
    # 即: template = target_ratio * non_template / (1 - target_ratio)

    target_template_count = int(target_ratio * non_template_count / (1 - target_ratio))

    # 如果当前模板数据已经少于目标数量，则全部保留
    if template_count <= target_template_count:
        print(f"\n当前模板数据量 ({template_count}) 已经少于或等于目标数量 ({target_template_count})")
        print(f"保留所有数据")
        selected_template_data = template_data
    else:
        # 随机采样模板数据
        print(f"\n需要保留的模板数据量: {target_template_count}")
        print(f"需要移除的模板数据量: {template_count - target_template_count}")
        selected_template_data = random.sample(template_data, target_template_count)

    # 合并数据
    output_data = non_template_data + selected_template_data
    random.shuffle(output_data)  # 打乱顺序

    # 保存到文件
    print(f"\n保存到: {output_path}")
    with open(output_path, 'w', encoding='utf-8') as f:
        for item in output_data:
            f.write(json.dumps(item, ensure_ascii=False) + '\n')

    # 输出统计结果
    final_template_count = len(selected_template_data)
    final_total_count = len(output_data)
    final_ratio = final_template_count / final_total_count

    print(f"\n=== 降重结果 ===")
    print(f"输出数据总量: {final_total_count}")
    print(f"模板数据: {final_template_count} ({final_ratio*100:.2f}%)")
    print(f"非模板数据: {non_template_count} ({non_template_count/final_total_count*100:.2f}%)")
    print(f"\n完成！")


if __name__ == "__main__":
    main()
