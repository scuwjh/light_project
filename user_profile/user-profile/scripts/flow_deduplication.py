#!/usr/bin/env python3
"""
1. 读取输入文件，去掉每行数据的 output 字段
2. 按订单 id 对所有数据进行分组
3. 过滤逻辑：
   - 如果订单不包含用户消息，去掉这个订单的所有数据
   - 对订单的所有数据按最后一条消息的时间戳排序
   - 如果某条数据相比前一条数据完全没有新增用户消息，则去掉
"""
import json
import os
import argparse
from collections import defaultdict

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.dirname(SCRIPT_DIR)
DATA_DIR = os.path.join(PROJECT_ROOT, "data")

def get_user_messages(msc_dict):
    return [msg['text'] for msg in msc_dict if msg['from_user']]

def get_last_timestamp(msc_dict):
    if not msc_dict:
        return 0
    return msc_dict[-1]['ts_ms']

def main():
    parser = argparse.ArgumentParser(description='Flow deduplication script')
    parser.add_argument('--input', '-i', required=True, help='Input file path')
    args = parser.parse_args()

    input_path = args.input

    # 生成输出文件名：输入文件名 + _fd.jsonl
    input_dir = os.path.dirname(input_path)
    input_filename = os.path.basename(input_path)
    output_filename = input_filename + '_fd.jsonl'
    output_path = os.path.join(input_dir, output_filename)

    print(f"输入文件: {input_path}")
    print(f"输出文件: {output_path}")

    data = []
    with open(input_path, 'r', encoding='utf-8') as f:
        for line in f:
            item = json.loads(line)
            if 'output' in item:
                del item['output']
            data.append(item)

    order_groups = defaultdict(list)
    for item in data:
        order_id = item['order_id']
        order_groups[order_id].append(item)

    print(f"订单数量: {len(order_groups)}")

    # 过滤数据
    filtered_data = []
    for order_id, items in order_groups.items():
        has_user_message = False
        for item in items:
            if get_user_messages(item['msc_dict']):
                has_user_message = True
                break

        if not has_user_message:
            continue

        # 按最后一条消息的时间戳排序
        items.sort(key=lambda x: get_last_timestamp(x['msc_dict']))

        # 去重：如果某条数据相比前一条数据完全没有新增用户消息，则去掉
        prev_user_messages = []
        for item in items:
            current_user_messages = get_user_messages(item['msc_dict'])
            if set(current_user_messages) != set(prev_user_messages):
                filtered_data.append(item)
                prev_user_messages = current_user_messages

    with open(output_path, 'w', encoding='utf-8') as f:
        for item in filtered_data:
            f.write(json.dumps(item, ensure_ascii=False) + '\n')

    print(f"原始数据: {len(data)} 条")
    print(f"过滤后数据: {len(filtered_data)} 条")


if __name__ == "__main__":
    main()
