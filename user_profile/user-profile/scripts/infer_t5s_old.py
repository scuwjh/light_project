#!/usr/bin/env python3
"""
用 T5s 旧模型（ct2.t5s-struct-grad_30k）对原始数据进行推理。

用法:
  python scripts/infer_t5s_old.py \
      --input data/extracted_orders.jsonl \
      --output data/extracted_orders_t5s_old.jsonl
"""
import json
import argparse
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(PROJECT_ROOT))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", default="data/extracted_orders.jsonl")
    parser.add_argument("--output", default="data/extracted_orders_t5s_old.jsonl")
    parser.add_argument("--model", default=None, help="CT2 模型路径，默认 models/ct2.t5s-struct-grad_30k")
    args = parser.parse_args()

    from src.t5_user_profile import T5UserProfile
    model_path = args.model or str(PROJECT_ROOT / "models" / "ct2.t5s-struct-grad_30k")
    print(f"model: {model_path}")
    t5 = T5UserProfile(model_path, device="cuda:0")

    items = []
    with open(args.input, encoding="utf-8") as f:
        for line in f:
            if line.strip():
                items.append(json.loads(line))
    print(f"共 {len(items)} 条数据")

    with open(args.output, "w", encoding="utf-8") as fout:
        for item in items:
            msgs = [{"from_user": m["from_user"], "msg": m["text"]} for m in item["msc_dict"]]
            first_ts = item["msc_dict"][0].get("ts_ms") if item["msc_dict"] else None
            user_profile, others_profile = t5.struct(msgs, reference_ts_ms=first_ts)
            profile = {
                "user": {
                    "name": user_profile.name,
                    "dob": user_profile.dob,
                    "age": user_profile.age,
                    "gender": user_profile.gender,
                },
                "others": [
                    {"name": o.name, "dob": o.dob, "age": o.age,
                     "gender": o.gender, "relation": o.relation}
                    for o in others_profile
                ]
            }
            record = {
                "order_id": item["order_id"],
                "profile": profile,
            }
            fout.write(json.dumps(record, ensure_ascii=False) + "\n")
            print(f"\n[{item['order_id']}]")
            print(f"  识别结果: {json.dumps(profile, ensure_ascii=False)}")

    print(f"\n结果已保存到: {args.output}")


if __name__ == "__main__":
    main()
