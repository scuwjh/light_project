#!/usr/bin/env python3
"""
数据集划分脚本（order_id 分组策略）

按 order_id 分组后划分训练集和测试集，确保同一 order_id 的所有记录
只出现在一个集合中，避免数据泄露。

同时保留原有的分层抽样逻辑（模板数据 10%:非模板数据 90%）。

输出:
    - data/dataset_group/train_set.jsonl
    - data/dataset_group/test_set.jsonl
"""
import argparse
import json
import os
import random
import re


def matches_template(text):
    pattern = r'^Name:\s+.+\nGender:\s+(Male|Female|Other)\nDate of Birth:\s+\d{1,2}-\d{1,2}-\d{4}\nTime of Birth:\s+\d{1,2}:\d{2}\s+(AM|PM)\nBirth Place:\s+.+'
    return re.match(pattern, text, re.MULTILINE) is not None


def get_first_user_message(msc_dict):
    for msg in msc_dict:
        if msg.get('from_user'):
            return msg.get('text', '')
    return None


def main():
    parser = argparse.ArgumentParser(description='数据集划分脚本（order_id 分组策略）')
    parser.add_argument('--input', '-i',
                        default='data/robot_ctx_and_output.jsonl.0530_fd_pd_td.jsonl',
                        help='输入文件路径')
    parser.add_argument('--test-size', '-t', type=int, default=1500,
                        help='测试集大小（条数，默认 1500）')
    parser.add_argument('--template-ratio', '-r', type=float, default=0.1,
                        help='测试集中模板数据比例（默认 0.1）')
    parser.add_argument('--seed', '-s', type=int, default=42,
                        help='随机种子（默认 42）')
    parser.add_argument('--output-dir', '-o', default='data/dataset_group',
                        help='输出目录（默认 data/dataset_group）')
    args = parser.parse_args()

    random.seed(args.seed)
    os.makedirs(args.output_dir, exist_ok=True)

    # 读取数据
    print(f"输入文件: {args.input}")
    all_data = []
    with open(args.input, encoding='utf-8') as f:
        for line in f:
            if line.strip():
                all_data.append(json.loads(line))
    print(f"原始数据量: {len(all_data)}")

    # 按 order_id 分组
    groups = {}
    for item in all_data:
        oid = item['order_id']
        groups.setdefault(oid, []).append(item)
    print(f"唯一 order_id 数: {len(groups)}")

    # 对每个 order_id 分组，判断是否为模板类型（以组内任意一条的第一条用户消息为准）
    template_groups = []
    non_template_groups = []
    for oid, items in groups.items():
        first_msg = get_first_user_message(items[0]['msc_dict'])
        if first_msg and matches_template(first_msg):
            template_groups.append(oid)
        else:
            non_template_groups.append(oid)

    print(f"模板类 order_id: {len(template_groups)}")
    print(f"非模板类 order_id: {len(non_template_groups)}")

    # 按 order_id 分组后，估算测试集需要抽取多少个 order_id
    # 先统计每类的平均条数，用于估算
    def avg_records(oid_list):
        return sum(len(groups[oid]) for oid in oid_list) / len(oid_list) if oid_list else 1

    test_template_count = int(args.test_size * args.template_ratio)
    test_non_template_count = args.test_size - test_template_count

    # 按条数目标，估算需要抽取的 order_id 数量，然后精确调整
    # 策略：随机打乱 order_id，依次累加条数直到达到目标
    random.shuffle(template_groups)
    random.shuffle(non_template_groups)

    def pick_groups_by_count(oid_list, target_count):
        """从 oid_list 中依次选取 order_id，直到累计条数 >= target_count"""
        selected, remaining = [], []
        count = 0
        for oid in oid_list:
            if count < target_count:
                selected.append(oid)
                count += len(groups[oid])
            else:
                remaining.append(oid)
        return selected, remaining, count

    test_template_oids, train_template_oids, actual_template = pick_groups_by_count(
        template_groups, test_template_count)
    test_non_template_oids, train_non_template_oids, actual_non_template = pick_groups_by_count(
        non_template_groups, test_non_template_count)

    # 构建测试集和训练集
    test_set = []
    for oid in test_template_oids + test_non_template_oids:
        test_set.extend(groups[oid])

    train_set = []
    for oid in train_template_oids + train_non_template_oids:
        train_set.extend(groups[oid])

    random.shuffle(test_set)
    random.shuffle(train_set)

    # 验证无 order_id 泄露
    test_oids = set(item['order_id'] for item in test_set)
    train_oids = set(item['order_id'] for item in train_set)
    overlap = test_oids & train_oids
    assert len(overlap) == 0, f"存在 order_id 泄露: {len(overlap)} 个"

    # 保存
    train_path = os.path.join(args.output_dir, 'train_set.jsonl')
    test_path = os.path.join(args.output_dir, 'test_set.jsonl')

    with open(train_path, 'w', encoding='utf-8') as f:
        for item in train_set:
            f.write(json.dumps(item, ensure_ascii=False) + '\n')

    with open(test_path, 'w', encoding='utf-8') as f:
        for item in test_set:
            f.write(json.dumps(item, ensure_ascii=False) + '\n')

    print(f"\n=== 最终统计 ===")
    print(f"训练集: {len(train_set)} 条，{len(train_oids)} 个 order_id")
    print(f"测试集: {len(test_set)} 条，{len(test_oids)} 个 order_id")
    print(f"  其中模板类: {actual_template} 条（{actual_template/len(test_set):.1%}）")
    print(f"  其中非模板类: {actual_non_template} 条（{actual_non_template/len(test_set):.1%}）")
    print(f"order_id 泄露验证: 无泄露")
    print(f"\n输出目录: {args.output_dir}")


if __name__ == "__main__":
    main()
