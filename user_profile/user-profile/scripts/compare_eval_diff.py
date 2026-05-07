#!/usr/bin/env python3
"""
对比重构前后在测试集上的识别差异
"""
import json
import sys
import re
from datetime import datetime
from pathlib import Path
from collections import defaultdict

PROJECT_ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

# 测试集路径
TEST_LABEL = PROJECT_ROOT / "data" / "dataset" / "test_set.jsonl"
TEST_RAW = PROJECT_ROOT / "data" / "dataset" / "test_set_raw.jsonl"


def old_parse_and_validate_dob(raw_dob, force_dd_mm=False):
    """旧版日期解析（重构前）"""
    if not raw_dob:
        return None

    date_str = raw_dob.strip()
    month_names = {
        'january': 1, 'jan': 1, 'february': 2, 'feb': 2, 'march': 3, 'mar': 3,
        'april': 4, 'apr': 4, 'may': 5, 'june': 6, 'jun': 6,
        'july': 7, 'jul': 7, 'august': 8, 'aug': 8, 'september': 9, 'sep': 9,
        'october': 10, 'oct': 10, 'november': 11, 'nov': 11, 'december': 12, 'dec': 12
    }

    # 格式1: DD Month YYYY
    match = re.match(r'(\d{1,2})\s+([a-zA-Z]+)\s+(\d{4})', date_str, re.IGNORECASE)
    if match:
        day, month_name, year = match.groups()
        month = month_names.get(month_name.lower())
        if month and 1900 <= int(year) <= datetime.now().year:
            return f"{year}-{month:02d}-{int(day):02d}"

    # 格式2: Month DD, YYYY
    match = re.match(r'([a-zA-Z]+)\s+(\d{1,2}),?\s+(\d{4})', date_str, re.IGNORECASE)
    if match:
        month_name, day, year = match.groups()
        month = month_names.get(month_name.lower())
        if month and 1900 <= int(year) <= datetime.now().year:
            return f"{year}-{month:02d}-{int(day):02d}"

    # 旧版没有专门的 YYYY-MM-DD 处理

    # 格式3: DD-MM-YYYY 或 MM-DD-YYYY
    date_str = re.sub(r'[-/]', '-', date_str)
    match = re.match(r'(\d{1,2})-(\d{1,2})-(\d{4})', date_str)
    if match:
        first, second, year = map(int, match.groups())
        if 1900 <= year <= datetime.now().year:
            if first > 12:
                return f"{year}-{second:02d}-{first:02d}"
            elif second > 12:
                return f"{year}-{first:02d}-{second:02d}"
            else:
                # 歧义时默认 DD-MM
                return f"{year}-{second:02d}-{first:02d}"
    return None


def load_test_data():
    """加载测试集"""
    raw_items = []
    with open(TEST_RAW, encoding="utf-8") as f:
        for line in f:
            if line.strip():
                raw_items.append(json.loads(line))

    label_items = []
    with open(TEST_LABEL, encoding="utf-8") as f:
        for line in f:
            if line.strip():
                label_items.append(json.loads(line))

    return raw_items, label_items


def analyze_differences():
    """分析新旧逻辑差异"""
    from src.t5_user_profile import date_parser

    raw_items, label_items = load_test_data()

    # 统计
    stats = {
        'total': 0,
        'old_success': 0,
        'new_success': 0,
        'both_success': 0,
        'both_fail': 0,
        'old_success_new_fail': 0,
        'old_fail_new_success': 0,
    }

    # 差异 case
    old_success_new_fail = []
    old_fail_new_success = []
    different_parse = []

    for raw, label in zip(raw_items, label_items):
        stats['total'] += 1

        # 获取模型原始输出（从 label 的 profile 中提取 dob）
        user_dob_raw = label.get('profile', {}).get('user', {}).get('dob', '')

        if not user_dob_raw or user_dob_raw in ('none', 'null', ''):
            continue

        # 新旧解析
        old_parsed = old_parse_and_validate_dob(user_dob_raw)
        new_parsed = date_parser.parse(user_dob_raw)

        # 统计
        old_ok = old_parsed is not None
        new_ok = new_parsed is not None

        if old_ok:
            stats['old_success'] += 1
        if new_ok:
            stats['new_success'] += 1
        if old_ok and new_ok:
            stats['both_success'] += 1
            if old_parsed != new_parsed:
                different_parse.append({
                    'order_id': label.get('order_id'),
                    'raw': user_dob_raw,
                    'old': old_parsed,
                    'new': new_parsed,
                    'msg': raw.get('msc_dict', [{}])[0].get('text', '')[:100]
                })
        elif not old_ok and not new_ok:
            stats['both_fail'] += 1
        elif old_ok and not new_ok:
            stats['old_success_new_fail'] += 1
            old_success_new_fail.append({
                'order_id': label.get('order_id'),
                'raw': user_dob_raw,
                'old': old_parsed,
                'msg': raw.get('msc_dict', [{}])[0].get('text', '')[:100]
            })
        else:  # not old_ok and new_ok
            stats['old_fail_new_success'] += 1
            old_fail_new_success.append({
                'order_id': label.get('order_id'),
                'raw': user_dob_raw,
                'new': new_parsed,
                'msg': raw.get('msc_dict', [{}])[0].get('text', '')[:100]
            })

    # 输出统计
    print("=" * 80)
    print("重构前后 DOB 解析差异统计")
    print("=" * 80)
    print(f"总样本数: {stats['total']}")
    print(f"旧版成功: {stats['old_success']} ({stats['old_success']/stats['total']*100:.1f}%)")
    print(f"新版成功: {stats['new_success']} ({stats['new_success']/stats['total']*100:.1f}%)")
    print(f"都成功: {stats['both_success']}")
    print(f"都失败: {stats['both_fail']}")
    print(f"旧成新败: {stats['old_success_new_fail']} ⚠️ 精度下降")
    print(f"旧败新成: {stats['old_fail_new_success']} ✅ 精度提升")
    print()

    # 输出详细差异
    if old_success_new_fail:
        print("=" * 80)
        print(f"【旧版成功 but 新版失败】共 {len(old_success_new_fail)} 条")
        print("=" * 80)
        for case in old_success_new_fail[:10]:  # 只显示前10条
            print(f"\nOrder: {case['order_id']}")
            print(f"  Raw:    {case['raw']}")
            print(f"  Old:    {case['old']}")
            print(f"  New:    None (filtered)")
            print(f"  Msg:    {case['msg'][:80]}...")

    if old_fail_new_success:
        print("\n" + "=" * 80)
        print(f"【旧版失败 but 新版成功】共 {len(old_fail_new_success)} 条")
        print("=" * 80)
        for case in old_fail_new_success[:10]:
            print(f"\nOrder: {case['order_id']}")
            print(f"  Raw:    {case['raw']}")
            print(f"  Old:    None")
            print(f"  New:    {case['new']}")
            print(f"  Msg:    {case['msg'][:80]}...")

    if different_parse:
        print("\n" + "=" * 80)
        print(f"【解析结果不同】共 {len(different_parse)} 条")
        print("=" * 80)
        for case in different_parse[:10]:
            print(f"\nOrder: {case['order_id']}")
            print(f"  Raw:    {case['raw']}")
            print(f"  Old:    {case['old']}")
            print(f"  New:    {case['new']}")
            print(f"  Msg:    {case['msg'][:80]}...")

    return stats, old_success_new_fail, old_fail_new_success


if __name__ == "__main__":
    analyze_differences()
