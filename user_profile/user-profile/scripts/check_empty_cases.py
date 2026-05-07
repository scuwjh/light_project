#!/usr/bin/env python3
"""查看预测为空的case的模型原始输出"""
import json
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from src.t5_user_profile import T5UserProfile
from src import dataset

TEST_LABEL = PROJECT_ROOT / "data" / "dataset" / "test_set.jsonl"
TEST_RAW = PROJECT_ROOT / "data" / "dataset" / "test_set_raw.jsonl"

def normalize_dob(dob):
    if not dob or dob in ("none", "null", ""):
        return None
    return str(dob).strip()

def main():
    model_path = "models/profile.t5-small.full.19k.lr1e-3.ct2"
    print(f"加载模型: {model_path}")
    t5 = T5UserProfile(model_path, device="cuda:0")

    # 加载标签
    labels = {}
    with open(TEST_LABEL, encoding="utf-8") as f:
        for line in f:
            if not line.strip():
                continue
            item = json.loads(line)
            if item.get("profile", {}).get("user", {}).get("ambiguous_date"):
                continue
            label_dob = normalize_dob(item.get("profile", {}).get("user", {}).get("dob"))
            if label_dob:
                labels[item["order_id"]] = {
                    "label_dob": label_dob,
                    "msc_dict": item.get("msc_dict", []),
                }

    # 加载原始输入
    raw_items = {}
    with open(TEST_RAW, encoding="utf-8") as f:
        for line in f:
            if not line.strip():
                continue
            item = json.loads(line)
            if item["order_id"] in labels:
                raw_items[item["order_id"]] = item

    print(f"总共 {len(labels)} 个有DOB标签的样本")

    # 处理前20个样本，查看预测为空的case
    empty_cases = []
    count = 0
    for order_id, label_info in list(labels.items())[:100]:
        raw = raw_items.get(order_id)
        if not raw:
            continue

        msgs = [{"from_user": m["from_user"], "msg": m["text"]} for m in raw["msc_dict"]]

        # 获取原始模型输出
        prompt = dataset.build_content_prompt(msgs)
        prompts = [
            dataset.user_profile_prefix + prompt,
            dataset.other_profile_prefix + prompt,
        ]
        output_text = t5._tokenize_and_translate(prompts)

        # 提取模型输出的dob
        import re
        dob_match = re.search(r'<dob>\s*([^\s<]+)', output_text[0])
        model_dob = dob_match.group(1).strip() if dob_match else None

        # 使用struct获取最终API输出
        user_profile, _ = t5.struct(msgs)
        api_dob = user_profile.dob

        count += 1
        if api_dob is None and model_dob and model_dob not in ("none", "null", ""):
            empty_cases.append({
                "order_id": order_id,
                "label_dob": label_info["label_dob"],
                "model_dob": model_dob,
                "api_dob": api_dob,
                "raw_output": output_text[0],
                "msg": label_info["msc_dict"][0].get("text", "")[:80] if label_info["msc_dict"] else "",
            })

        if count >= 50 and len(empty_cases) >= 5:
            break

    print(f"\n找到 {len(empty_cases)} 个模型有输出但API返回空的case:\n")
    for case in empty_cases[:10]:
        print(f"Order: {case['order_id']}")
        print(f"Label:  {case['label_dob']}")
        print(f"Model:  {case['model_dob']}")
        print(f"API:    {case['api_dob']}")
        print(f"Raw:    {case['raw_output']}")
        print(f"Msg:    {case['msg'][:60]}...")
        print("-" * 80)

if __name__ == "__main__":
    main()
