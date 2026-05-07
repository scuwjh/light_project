#!/usr/bin/env python3
"""从训练集文件中删除 test_set 中出现过的 order_id"""
import json
import os
import glob

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TEST_FILE = os.path.join(PROJECT_ROOT, "data/dataset_more/test_set.jsonl")
TRAIN_DIR = os.path.join(PROJECT_ROOT, "data/dataset_more/train_set")

# 收集 test_set 中所有 order_id
test_order_ids = set()
with open(TEST_FILE, encoding="utf-8") as f:
    for line in f:
        item = json.loads(line)
        if "order_id" in item:
            test_order_ids.add(item["order_id"])

print(f"test_set 中 order_id 数量: {len(test_order_ids)}")

# 对每个训练集文件原地过滤
for train_file in sorted(glob.glob(os.path.join(TRAIN_DIR, "*.jsonl"))):
    kept, removed = [], 0
    with open(train_file, encoding="utf-8") as f:
        for line in f:
            item = json.loads(line)
            if item.get("order_id") in test_order_ids:
                removed += 1
            else:
                kept.append(line)

    with open(train_file, "w", encoding="utf-8") as f:
        f.writelines(kept)

    print(f"{os.path.basename(train_file)}: 删除 {removed} 条，保留 {len(kept)} 条")

print("\n完成！")
