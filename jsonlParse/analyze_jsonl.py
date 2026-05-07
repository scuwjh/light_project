#!/usr/bin/env python3
import json
from collections import Counter, defaultdict

# 读取jsonl文件
data = []
with open('order_check_results.f2512.jsonl.1211', 'r', encoding='utf-8') as f:
    for line in f:
        data.append(json.loads(line)['fields'])

print(f"总记录数: {len(data)}")
print("=" * 80)

# 1. Badcase统计
badcase_counter = Counter(d['is_badcase'] for d in data)
print("\n1. Badcase分布:")
for k, v in badcase_counter.items():
    percentage = v / len(data) * 100
    print(f"  {k}: {v} ({percentage:.2f}%)")

# 2. 问题类型统计
problem_types = []
for d in data:
    if d['问题类型']:
        problem_types.extend(d['问题类型'])
problem_type_counter = Counter(problem_types)
print(f"\n2. 问题类型分布 (共{len(problem_types)}个问题):")
for k, v in sorted(problem_type_counter.items(), key=lambda x: x[1], reverse=True):
    print(f"  {k}: {v}")

# 3. 问题定位统计
location_counter = Counter(d['问题定位'] for d in data if d['问题定位'])
print(f"\n3. 问题定位分布:")
for k, v in sorted(location_counter.items(), key=lambda x: x[1], reverse=True):
    print(f"  {k}: {v}")

# 4. Model ID统计
model_counter = Counter(d['model_id'] for d in data if d['model_id'])
print(f"\n4. Model ID分布:")
for k, v in sorted(model_counter.items(), key=lambda x: x[1], reverse=True):
    print(f"  {k}: {v}")

# 5. Stage统计
stage_counter = Counter(d['stage'] for d in data if d['stage'])
print(f"\n5. Stage分布:")
for k, v in sorted(stage_counter.items(), key=lambda x: x[1], reverse=True):
    print(f"  {k}: {v}")

# 6. Product统计
product_counter = Counter(d['product'] for d in data)
print(f"\n6. Product分布:")
for k, v in sorted(product_counter.items(), key=lambda x: x[1], reverse=True):
    print(f"  {k}: {v}")

# 7. 标注者统计
anno_counter = Counter(d['anno_by'] for d in data)
print(f"\n7. 标注者分布:")
for k, v in sorted(anno_counter.items(), key=lambda x: x[1], reverse=True):
    print(f"  {k}: {v}")

# 8. AB测试基线统计
baseline_counter = Counter(d['ab_test_baseline'] for d in data)
print(f"\n8. AB测试基线分布:")
for k, v in sorted(baseline_counter.items(), key=lambda x: x[1], reverse=True):
    print(f"  {k}: {v}")

# 9. 日期统计
date_counter = Counter(d['order_date'] for d in data)
print(f"\n9. 订单日期分布:")
for k, v in sorted(date_counter.items()):
    print(f"  {k}: {v}")

# 10. 按问题定位分析问题类型
print(f"\n10. 按问题定位分析问题类型:")
location_problem_map = defaultdict(list)
for d in data:
    if d['问题定位'] and d['问题类型']:
        for pt in d['问题类型']:
            location_problem_map[d['问题定位']].append(pt)

for location in sorted(location_problem_map.keys()):
    problem_dist = Counter(location_problem_map[location])
    print(f"\n  {location}:")
    for pt, count in sorted(problem_dist.items(), key=lambda x: x[1], reverse=True):
        print(f"    - {pt}: {count}")

# 11. Badcase详细分析
badcases = [d for d in data if d['is_badcase'] == 'True']
print(f"\n11. Badcase详细分析 (共{len(badcases)}个):")
print(f"  问题定位分布:")
badcase_location = Counter(d['问题定位'] for d in badcases if d['问题定位'])
for k, v in sorted(badcase_location.items(), key=lambda x: x[1], reverse=True):
    percentage = v / len(badcases) * 100
    print(f"    {k}: {v} ({percentage:.2f}%)")
