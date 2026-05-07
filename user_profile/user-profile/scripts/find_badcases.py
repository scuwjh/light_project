#!/usr/bin/env python3
"""查找重构后评估中的 badcase"""
import json
import sys
from pathlib import Path
from collections import defaultdict

PROJECT_ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

TEST_LABEL = PROJECT_ROOT / "data" / "dataset" / "test_set.jsonl"


def normalize_dob(dob):
    if not dob or dob in ("none", "null", "0000-00-00", ""):
        return None
    return str(dob).strip()


def find_badcases(pred_file):
    # 加载标签
    labels = {}
    with open(TEST_LABEL, encoding="utf-8") as f:
        for line in f:
            if not line.strip():
                continue
            item = json.loads(line)
            labels[item["order_id"]] = {
                "order_id": item["order_id"],
                "profile": item.get("profile", {}),
                "msc_dict": item.get("msc_dict", []),
            }

    badcases = {"dob_wrong": [], "age_wrong": []}
    dob_correct = dob_total = 0
    age_correct = age_total = 0

    with open(pred_file, encoding="utf-8") as f:
        for line in f:
            if not line.strip():
                continue
            pred = json.loads(line)
            order_id = pred["order_id"]
            label = labels.get(order_id)
            if not label:
                continue

            label_user = label["profile"].get("user", {})
            pred_profile = pred.get("profile", {})
            pred_user = pred_profile.get("user", pred_profile)

            if label_user.get("ambiguous_date"):
                continue

            # DOB
        if target_id in pred["order_id"]:
            print(f"DEBUG: Found target case")
            print(f"DEBUG: pred_user = {pred_user}")
            print(f"DEBUG: pred_dob = {pred_dob}")
            label_dob = normalize_dob(label_user.get("dob"))
            pred_dob = normalize_dob(pred_user.get("dob") if isinstance(pred_user, dict) else None)

            if label_dob:
                dob_total += 1
                if label_dob == pred_dob:
                    dob_correct += 1
                else:
                    badcases["dob_wrong"].append({
                        "order_id": order_id,
                        "label_dob": label_dob,
                        "pred_dob": pred_dob,
                        "msg": label["msc_dict"][0].get("text", "")[:100] if label["msc_dict"] else "",
                    })

            # AGE
            label_age = label_user.get("age")
            pred_age = pred_user.get("age") if isinstance(pred_user, dict) else None

            if label_age is not None:
                age_total += 1
                try:
                    if int(pred_age) == int(label_age):
                        age_correct += 1
                    else:
                        badcases["age_wrong"].append({
                            "order_id": order_id,
                            "label_age": label_age,
                            "pred_age": pred_age,
                            "msg": label["msc_dict"][0].get("text", "")[:100] if label["msc_dict"] else "",
                        })
                except (TypeError, ValueError):
                    badcases["age_wrong"].append({
                        "order_id": order_id,
                        "label_age": label_age,
                        "pred_age": pred_age,
                    })

    print(f"DOB: {dob_correct}/{dob_total} = {dob_correct/dob_total*100:.2f}%")
    print(f"AGE: {age_correct}/{age_total} = {age_correct/age_total*100:.2f}%")

    # DOB 错误分类
    if badcases["dob_wrong"]:
        print(f"\n【DOB 错误】共 {len(badcases['dob_wrong'])} 条")
        patterns = defaultdict(list)
        for c in badcases["dob_wrong"]:
            if c["pred_dob"] is None:
                pattern = "预测为空"
            elif c["label_dob"][:4] != c["pred_dob"][:4]:
                pattern = "年份错误"
            elif c["label_dob"][5:7] != c["pred_dob"][5:7]:
                pattern = "月份错误"
            elif c["label_dob"][8:10] != c["pred_dob"][8:10]:
                pattern = "日期错误"
            else:
                pattern = "其他"
            patterns[pattern].append(c)

        for pattern, cases in sorted(patterns.items(), key=lambda x: -len(x[1])):
            print(f"\n  {pattern}: {len(cases)} 条")
            for c in cases[:3]:
                print(f"    {c['order_id'][:20]}... Label:{c['label_dob']} Pred:{c['pred_dob']}")
                print(f"    Msg: {c['msg'][:50]}...")


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("--model", type=str, default="19k")
    args = parser.parse_args()

    pred_file = PROJECT_ROOT / "data" / "dataset" / f"test_set_profile.t5-small.full.{args.model}.lr1e-3.ct2.jsonl"
    find_badcases(pred_file)
