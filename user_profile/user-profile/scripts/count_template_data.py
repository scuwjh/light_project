#!/usr/bin/env python3
"""
统计用户画像模板数据

统计输入文件中有多少条数据的第一条用户消息符合特定的用户画像模板格式。

模板格式:
    Name: User_958865174
    Gender: Female
    Date of Birth: 13-10-1980
    Time of Birth: 5:30 PM
    Birth Place: Hyderabad ,Telangana ,India
"""
import argparse
import json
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
    parser = argparse.ArgumentParser(description='统计用户画像模板数据')
    parser.add_argument('--input', '-i', required=True, help='输入文件路径')
    parser.add_argument('--show-examples', '-e', action='store_true', help='显示匹配示例')
    args = parser.parse_args()

    print(f"读取数据: {args.input}")

    # 读取数据
    data = []
    with open(args.input, 'r', encoding='utf-8') as f:
        for line in f:
            data.append(json.loads(line))

    # 统计匹配的数据
    matched_count = 0
    matched_examples = []

    for item in data:
        first_msg = get_first_user_message(item['msc_dict'])
        if first_msg and matches_template(first_msg):
            matched_count += 1
            if len(matched_examples) < 3:
                matched_examples.append(first_msg)

    # 输出统计结果
    print(f"\n=== 统计结果 ===")
    print(f"总数据条数: {len(data)}")
    print(f"匹配模板的数据条数: {matched_count}")
    print(f"匹配比例: {matched_count/len(data)*100:.2f}%")

    if args.show_examples and matched_examples:
        print("\n=== 匹配示例 ===")
        for i, example in enumerate(matched_examples, 1):
            print(f"\n示例 {i}:")
            print(example[:200])  # 只显示前200个字符


if __name__ == "__main__":
    main()
