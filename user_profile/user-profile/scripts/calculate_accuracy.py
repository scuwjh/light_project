#!/usr/bin/env python3
"""
计算用户画像识别准确率

对比输入文件与 ground truth (test_set.jsonl)，计算 DOB 和 Age 的识别准确率。
ambiguous_date=true 的数据不参与计算。
"""
import argparse
import json
import hashlib
from collections import defaultdict


def generate_item_id(order_id, msc_dict):
    """根据 order_id 和 msc_dict 最后一条消息的 text 生成唯一的 item_id"""
    last_msg_text = ''
    if msc_dict and len(msc_dict) > 0:
        last_msg = msc_dict[-1]
        last_msg_text = last_msg.get('text', '')

    content = f'{order_id}_{last_msg_text}'
    item_id = hashlib.md5(content.encode('utf-8')).hexdigest()
    return item_id


def load_ground_truth(gt_file):
    """加载 ground truth 数据"""
    gt_data = {}
    ambiguous_ids = set()

    with open(gt_file, 'r', encoding='utf-8') as f:
        for line in f:
            item = json.loads(line)
            order_id = item.get('order_id')
            msc_dict = item.get('msc_dict', [])
            item_id = generate_item_id(order_id, msc_dict)

            profile = item.get('profile', {})
            user = profile.get('user', {})

            # 检查是否为 ambiguous
            if user.get('ambiguous_date'):
                ambiguous_ids.add(item_id)
                continue

            gt_data[item_id] = {
                'dob': user.get('dob'),
                'age': user.get('age'),
                'order_id': order_id
            }

    return gt_data, ambiguous_ids


def load_prediction(pred_file):
    """加载预测数据"""
    pred_data = {}

    with open(pred_file, 'r', encoding='utf-8') as f:
        for line in f:
            item = json.loads(line)
            order_id = item.get('order_id')
            msc_dict = item.get('msc_dict', [])
            item_id = generate_item_id(order_id, msc_dict)

            profile = item.get('profile', {})
            user = profile.get('user', {})

            pred_data[item_id] = {
                'dob': user.get('dob'),
                'age': user.get('age'),
                'order_id': order_id
            }

    return pred_data


def calculate_accuracy(gt_data, pred_data, ambiguous_ids):
    """计算准确率"""
    # 统计指标
    total_count = 0
    dob_correct = 0
    age_correct = 0
    both_correct = 0

    dob_errors = []
    age_errors = []

    # 遍历 ground truth
    for item_id, gt in gt_data.items():
        # 跳过 ambiguous 数据
        if item_id in ambiguous_ids:
            continue

        # 检查预测数据中是否存在
        if item_id not in pred_data:
            continue

        pred = pred_data[item_id]
        total_count += 1

        # 对比 DOB
        gt_dob = gt['dob']
        pred_dob = pred['dob']

        if gt_dob == pred_dob:
            dob_correct += 1
        else:
            dob_errors.append({
                'order_id': gt['order_id'][:50],
                'gt_dob': gt_dob,
                'pred_dob': pred_dob
            })

        # 对比 Age
        gt_age = gt['age']
        pred_age = pred['age']

        if gt_age == pred_age:
            age_correct += 1
        else:
            age_errors.append({
                'order_id': gt['order_id'][:50],
                'gt_age': gt_age,
                'pred_age': pred_age
            })

        # 两者都正确
        if gt_dob == pred_dob and gt_age == pred_age:
            both_correct += 1

    return {
        'total_count': total_count,
        'dob_correct': dob_correct,
        'age_correct': age_correct,
        'both_correct': both_correct,
        'dob_errors': dob_errors,
        'age_errors': age_errors
    }


def main():
    parser = argparse.ArgumentParser(description='计算用户画像识别准确率')
    parser.add_argument('--input', '-i', required=True, help='输入文件路径（预测结果）')
    parser.add_argument('--ground_truth', '-g', default='data/dataset/test_set.jsonl',
                        help='Ground truth 文件路径（默认: data/dataset/test_set.jsonl）')
    parser.add_argument('--show_errors', '-e', type=int, default=5,
                        help='显示错误案例数量（默认: 5）')
    args = parser.parse_args()

    print(f'Ground Truth: {args.ground_truth}')
    print(f'预测文件: {args.input}')
    print()

    # 加载数据
    print('加载 Ground Truth...')
    gt_data, ambiguous_ids = load_ground_truth(args.ground_truth)
    print(f'  有效数据: {len(gt_data)} 条')
    print(f'  Ambiguous 数据（跳过）: {len(ambiguous_ids)} 条')

    print('\n加载预测数据...')
    pred_data = load_prediction(args.input)
    print(f'  预测数据: {len(pred_data)} 条')

    # 计算准确率
    print('\n计算准确率...')
    results = calculate_accuracy(gt_data, pred_data, ambiguous_ids)

    # 输出结果
    print(f'\n=== 识别准确率统计 ===')
    print(f'参与计算的数据量: {results["total_count"]}')
    print()
    print(f'DOB 准确率: {results["dob_correct"]}/{results["total_count"]} = {results["dob_correct"]/results["total_count"]*100:.2f}%')
    print(f'Age 准确率: {results["age_correct"]}/{results["total_count"]} = {results["age_correct"]/results["total_count"]*100:.2f}%')
    print(f'DOB+Age 都正确: {results["both_correct"]}/{results["total_count"]} = {results["both_correct"]/results["total_count"]*100:.2f}%')

    # 显示错误案例
    if args.show_errors > 0:
        if results['dob_errors']:
            print(f'\n=== DOB 错误案例（前 {args.show_errors} 个）===')
            for i, error in enumerate(results['dob_errors'][:args.show_errors], 1):
                print(f'{i}. Order: {error["order_id"]}...')
                print(f'   GT: {error["gt_dob"]}, Pred: {error["pred_dob"]}')

        if results['age_errors']:
            print(f'\n=== Age 错误案例（前 {args.show_errors} 个）===')
            for i, error in enumerate(results['age_errors'][:args.show_errors], 1):
                print(f'{i}. Order: {error["order_id"]}...')
                print(f'   GT: {error["gt_age"]}, Pred: {error["pred_age"]}')


if __name__ == '__main__':
    main()
