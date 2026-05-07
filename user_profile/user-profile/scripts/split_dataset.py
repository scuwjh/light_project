#!/usr/bin/env python3
"""
数据集划分脚本

将输入文件划分为训练集和测试集，使用分层抽样确保测试集中模板数据和非模板数据的比例为 10%:90%。

默认输入: data/robot_ctx_and_output.jsonl.0530_fd_pd_td.jsonl
输出:
    - data/dataset/train_set.jsonl
    - data/dataset/test_set.jsonl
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
    parser = argparse.ArgumentParser(description='数据集划分脚本')
    parser.add_argument('--input', '-i',
                        default='data/robot_ctx_and_output.jsonl.0530_fd_pd_td.jsonl',
                        help='输入文件路径 (默认: data/robot_ctx_and_output.jsonl.0530_fd_pd_td.jsonl)')
    parser.add_argument('--test-size', '-t', type=int, default=1500,
                        help='测试集大小 (默认: 1500)')
    parser.add_argument('--template-ratio', '-r', type=float, default=0.1,
                        help='测试集中模板数据比例 (默认: 0.1)')
    parser.add_argument('--dedup-strategy', '-d',
                        choices=['none', 'longest', 'latest'],
                        default='none',
                        help='去重策略: none(不去重), longest(保留最长对话), latest(保留最新对话) (默认: none)')
    parser.add_argument('--seed', '-s', type=int, default=42,
                        help='随机种子 (默认: 42)')
    parser.add_argument('--output-dir', '-o', default='data/dataset',
                        help='输出目录 (默认: data/dataset)')
    args = parser.parse_args()

    input_path = args.input
    test_size = args.test_size
    template_ratio = args.template_ratio
    dedup_strategy = args.dedup_strategy
    output_dir = args.output_dir
    random.seed(args.seed)

    print(f"输入文件: {input_path}")
    print(f"去重策略: {dedup_strategy}")
    print(f"测试集大小: {test_size}")
    print(f"测试集模板比例: {template_ratio*100:.1f}%")
    print(f"输出目录: {output_dir}")

    # 创建输出目录
    os.makedirs(output_dir, exist_ok=True)

    # 读取数据并根据去重策略处理
    print(f"\n读取数据...")
    all_data = []
    with open(input_path, 'r', encoding='utf-8') as f:
        for line in f:
            all_data.append(json.loads(line))

    print(f"原始数据量: {len(all_data)}")

    # 根据去重策略处理数据
    if dedup_strategy == 'none':
        # 不去重，保留所有数据
        processed_data = all_data
        print(f"去重策略: 不去重，保留所有数据")
    else:
        # 按 order_id 分组
        order_id_groups = {}
        for item in all_data:
            order_id = item.get('order_id')
            if order_id not in order_id_groups:
                order_id_groups[order_id] = []
            order_id_groups[order_id].append(item)

        print(f"唯一 order_id 数量: {len(order_id_groups)}")

        # 根据策略选择每个 order_id 保留哪条数据
        processed_data = []
        if dedup_strategy == 'longest':
            # 保留消息最多的那条
            print(f"去重策略: 保留每个订单消息最多的对话")
            for order_id, items in order_id_groups.items():
                longest_item = max(items, key=lambda x: len(x['msc_dict']))
                processed_data.append(longest_item)
        elif dedup_strategy == 'latest':
            # 保留时间戳最晚的那条
            print(f"去重策略: 保留每个订单时间最新的对话")
            for order_id, items in order_id_groups.items():
                def get_last_timestamp(item):
                    if item['msc_dict']:
                        return item['msc_dict'][-1].get('ts_ms', 0)
                    return 0
                latest_item = max(items, key=get_last_timestamp)
                processed_data.append(latest_item)

    print(f"处理后数据量: {len(processed_data)}")

    # 分类为模板数据和非模板数据（添加索引以便后续精确匹配）
    template_data = []
    non_template_data = []

    for idx, item in enumerate(processed_data):
        # 添加内部索引用于精确匹配
        item['_internal_idx'] = idx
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

    # 计算测试集中需要的模板和非模板数据量
    test_template_count = int(test_size * template_ratio)
    test_non_template_count = test_size - test_template_count

    print(f"\n=== 测试集划分 ===")
    print(f"测试集总量: {test_size}")
    print(f"测试集模板数据: {test_template_count} ({test_template_count/test_size*100:.1f}%)")
    print(f"测试集非模板数据: {test_non_template_count} ({test_non_template_count/test_size*100:.1f}%)")

    # 检查数据是否足够
    if test_template_count > template_count:
        print(f"\n警告: 模板数据不足！需要 {test_template_count} 条，但只有 {template_count} 条")
        print(f"调整测试集模板数据量为: {template_count}")
        test_template_count = template_count
        test_non_template_count = test_size - test_template_count

    if test_non_template_count > non_template_count:
        print(f"\n警告: 非模板数据不足！需要 {test_non_template_count} 条，但只有 {non_template_count} 条")
        print(f"调整测试集非模板数据量为: {non_template_count}")
        test_non_template_count = non_template_count
        test_template_count = test_size - test_non_template_count

    # 分层抽样
    print(f"\n执行分层抽样...")
    test_template_data = random.sample(template_data, test_template_count)
    test_non_template_data = random.sample(non_template_data, test_non_template_count)

    # 构建测试集和训练集
    test_set = test_template_data + test_non_template_data
    random.shuffle(test_set)  # 打乱顺序

    # 从原始数据中移除测试集数据，构建训练集（使用内部索引精确匹配）
    test_indices = set(item['_internal_idx'] for item in test_set)
    train_set = [item for item in (template_data + non_template_data)
                 if item['_internal_idx'] not in test_indices]
    random.shuffle(train_set)  # 打乱顺序

    # 移除内部索引字段
    for item in test_set:
        del item['_internal_idx']
    for item in train_set:
        del item['_internal_idx']

    # 保存训练集
    train_path = os.path.join(output_dir, "train_set.jsonl")
    print(f"\n保存训练集到: {train_path}")
    with open(train_path, 'w', encoding='utf-8') as f:
        for item in train_set:
            f.write(json.dumps(item, ensure_ascii=False) + '\n')

    # 保存测试集
    test_path = os.path.join(output_dir, "test_set.jsonl")
    print(f"保存测试集到: {test_path}")
    with open(test_path, 'w', encoding='utf-8') as f:
        for item in test_set:
            f.write(json.dumps(item, ensure_ascii=False) + '\n')

    # 统计训练集中的模板比例
    train_template_count = sum(1 for item in train_set
                                if get_first_user_message(item['msc_dict'])
                                and matches_template(get_first_user_message(item['msc_dict'])))
    train_non_template_count = len(train_set) - train_template_count

    # 输出最终统计
    print(f"\n=== 最终统计 ===")
    print(f"\n训练集:")
    print(f"  总量: {len(train_set)}")
    print(f"  模板数据: {train_template_count} ({train_template_count/len(train_set)*100:.2f}%)")
    print(f"  非模板数据: {train_non_template_count} ({train_non_template_count/len(train_set)*100:.2f}%)")

    print(f"\n测试集:")
    print(f"  总量: {len(test_set)}")
    print(f"  模板数据: {test_template_count} ({test_template_count/len(test_set)*100:.2f}%)")
    print(f"  非模板数据: {test_non_template_count} ({test_non_template_count/len(test_set)*100:.2f}%)")

    print(f"\n完成！")


if __name__ == "__main__":
    main()
