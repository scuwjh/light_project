#!/usr/bin/env python3
"""
对比 badcase 中模型原始输出 vs 规则处理后的 API 输出 vs 真实标签

用当前代码实时推理，同时获取：
  1. 模型原始 token 输出（raw_dob - 直接从 <dob> 标签提取）
  2. 当前 API 规则处理后的输出（api_dob - 经过 date_parser 解析）
  3. 真实标签（label_dob）

分析目标：找出「模型原始输出与标签匹配，但 API 规则处理后输出与标签不匹配」的 case
            这些 case 说明当前规则处理存在问题。

用法:
  python scripts/analyze_raw_vs_api.py --model 19k
  python scripts/analyze_raw_vs_api.py --model 19k --category empty
  python scripts/analyze_raw_vs_api.py --model 19k --category wrong
"""
import sys
import json
import argparse
from pathlib import Path

PROJECT_ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from src.t5_user_profile import T5UserProfile
from src import dataset


def normalize_dob(dob):
    if not dob or dob in ('none', 'null', '0000-00-00', ''):
        return None
    return str(dob).strip()


def get_model_outputs(t5, msgs):
    """
    获取模型对同一输入的：
    1. 原始 token 文本输出（不经过任何规则处理）
    2. API 规则处理后的结构化输出
    """
    import re

    # --- 原始输出 ---
    prompt = dataset.build_content_prompt(msgs)
    prompts = [
        dataset.user_profile_prefix + prompt,
        dataset.other_profile_prefix + prompt,
    ]
    tokenizer = t5.tokenizer
    model = t5.model
    input_tokens = [tokenizer.convert_ids_to_tokens(tokenizer.encode(i)) for i in prompts]
    results = model.translate_batch(input_tokens)
    output_tokens = [r.hypotheses[0] for r in results]
    output_text = tokenizer.batch_decode(
        [tokenizer.convert_tokens_to_ids(each) for each in output_tokens]
    )
    user_raw = output_text[0]

    # 从原始输出中提取 dob 字符串（不经过规则）
    match = re.search(r'<dob>(.*?)(?:<|$)', user_raw)
    raw_dob_str = match.group(1).strip() if match else None

    # --- API 输出（经过当前规则处理）---
    user_profile, _ = t5.struct(msgs, reference_ts_ms=None)
    api_dob = normalize_dob(user_profile.dob)

    return user_raw, raw_dob_str, api_dob


def load_test_data(label_file, raw_file):
    """加载测试集标签和原始对话"""
    labels = {}
    with open(label_file, encoding='utf-8') as f:
        for line in f:
            if line.strip():
                item = json.loads(line)
                labels[item['order_id']] = item

    raws = {}
    with open(raw_file, encoding='utf-8') as f:
        for line in f:
            if line.strip():
                item = json.loads(line)
                raws[item['order_id']] = item

    return labels, raws


def analyze(model_tag, category=None):
    label_file = PROJECT_ROOT / 'data' / 'dataset' / 'test_set.jsonl'
    raw_file = PROJECT_ROOT / 'data' / 'dataset' / 'test_set_raw.jsonl'
    model_path = PROJECT_ROOT / 'models' / f'profile.t5-small.full.{model_tag}.lr1e-3.ct2'

    print(f"模型: {model_tag}")
    print(f"模型路径: {model_path.name}")
    print("=" * 80)

    # 加载数据
    labels, raws = load_test_data(label_file, raw_file)

    # 加载模型
    print(f"加载模型中...")
    t5 = T5UserProfile(str(model_path), device='cuda:0')
    print("模型加载完成\n")

    # 统计
    stats = {
        'total_with_dob': 0,
        'api_correct': 0,
        'rule_problem': [],    # raw 正确但 api 错误 -> 规则问题
        'model_wrong': [],     # raw 也错 -> 模型问题
        'raw_empty': [],       # raw 没有 dob -> 模型没预测
    }

    order_ids = list(labels.keys())
    total = len(order_ids)

    for i, order_id in enumerate(order_ids):
        label = labels[order_id]
        raw = raws.get(order_id)
        if not raw:
            continue

        label_user = label.get('profile', {}).get('user', {})
        if label_user.get('ambiguous_date'):
            continue

        label_dob = normalize_dob(label_user.get('dob'))
        if not label_dob:
            continue

        stats['total_with_dob'] += 1

        # 构建消息
        msc_dict = raw.get('msc_dict', [])
        msgs = [{'from_user': m.get('from_user', True), 'msg': m.get('text', '')} for m in msc_dict]

        # 获取输出
        try:
            user_raw, raw_dob_str, api_dob = get_model_outputs(t5, msgs)
        except Exception as e:
            print(f"[{i+1}/{total}] Error: {order_id[:25]} - {e}")
            continue

        case_info = {
            'order_id': order_id,
            'label_dob': label_dob,
            'raw_dob': raw_dob_str,
            'api_dob': api_dob,
            'raw_output': user_raw,
            'first_msg': msc_dict[0].get('text', '')[:80] if msc_dict else '',
        }

        if api_dob == label_dob:
            stats['api_correct'] += 1
        elif not raw_dob_str:
            stats['raw_empty'].append(case_info)
        elif raw_dob_str == label_dob:
            # 模型输出了正确的 dob，但 API 规则处理后结果错误
            stats['rule_problem'].append(case_info)
        else:
            stats['model_wrong'].append(case_info)

        if (i + 1) % 50 == 0:
            print(f"进度: {i+1}/{total}")

    # 过滤 category
    if category:
        # 根据 api_dob 是否为空过滤
        if category == 'empty':
            stats['rule_problem'] = [c for c in stats['rule_problem'] if c['api_dob'] is None]
            stats['model_wrong'] = [c for c in stats['model_wrong'] if c['api_dob'] is None]
        elif category == 'wrong':
            stats['rule_problem'] = [c for c in stats['rule_problem'] if c['api_dob'] is not None]
            stats['model_wrong'] = [c for c in stats['model_wrong'] if c['api_dob'] is not None]

    # 打印统计
    total_dob = stats['total_with_dob']
    api_acc = stats['api_correct'] / total_dob * 100 if total_dob else 0
    print("\n" + "=" * 80)
    print("分析结果统计")
    print("=" * 80)
    print(f"有 DOB 标签的样本: {total_dob}")
    print(f"当前代码 DOB 正确: {stats['api_correct']} ({api_acc:.2f}%)")
    total_bad = len(stats['rule_problem']) + len(stats['model_wrong']) + len(stats['raw_empty'])
    print(f"总 badcases: {total_bad}")
    print(f"  [规则问题] 模型原始正确，API 规则处理后错误: {len(stats['rule_problem'])} ({len(stats['rule_problem'])/total_dob*100:.1f}%)")
    print(f"  [模型问题] 模型原始输出也错误:               {len(stats['model_wrong'])} ({len(stats['model_wrong'])/total_dob*100:.1f}%)")
    print(f"  [模型问题] 模型没有预测到 dob:               {len(stats['raw_empty'])} ({len(stats['raw_empty'])/total_dob*100:.1f}%)")

    # 详细：规则问题
    if stats['rule_problem']:
        print("\n" + "=" * 80)
        print(f"【规则问题 case】共 {len(stats['rule_problem'])} 条")
        print("=" * 80)
        for c in stats['rule_problem']:
            print(f"\nOrder: {c['order_id'][:45]}")
            print(f"  Label DOB:  {c['label_dob']}")
            print(f"  Raw DOB:    {c['raw_dob']}  (模型原始输出，正确)")
            print(f"  API DOB:    {c['api_dob']}  (规则处理后，错误)")
            print(f"  Raw Output: {c['raw_output'][:100]}")
            print(f"  First Msg:  {c['first_msg'][:80]}")

    # 详细：模型没预测到
    if stats['raw_empty']:
        print("\n" + "=" * 80)
        print(f"【模型问题 case - 未预测】共 {len(stats['raw_empty'])} 条（只显示前 10 条）")
        print("=" * 80)
        for c in stats['raw_empty'][:10]:
            print(f"\nOrder: {c['order_id'][:45]}")
            print(f"  Label DOB:  {c['label_dob']}")
            print(f"  API DOB:    {c['api_dob']}")
            print(f"  Raw Output: {c['raw_output'][:100]}")
            print(f"  First Msg:  {c['first_msg'][:80]}")

    # 详细：模型预测错误
    if stats['model_wrong']:
        print("\n" + "=" * 80)
        print(f"【模型问题 case - 预测错误】共 {len(stats['model_wrong'])} 条（只显示前 10 条）")
        print("=" * 80)
        for c in stats['model_wrong'][:10]:
            print(f"\nOrder: {c['order_id'][:45]}")
            print(f"  Label DOB:  {c['label_dob']}")
            print(f"  Raw DOB:    {c['raw_dob']}")
            print(f"  API DOB:    {c['api_dob']}")
            print(f"  Raw Output: {c['raw_output'][:100]}")
            print(f"  First Msg:  {c['first_msg'][:80]}")


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--model', type=str, default='19k', help='模型大小标识 (16k/19k/25k/32k)')
    parser.add_argument('--category', type=str, default=None, choices=['empty', 'wrong'],
                        help='只显示某类 badcase (empty=api为空, wrong=api值错误)')
    args = parser.parse_args()
    analyze(args.model, args.category)
