#!/usr/bin/env python3
"""
用微调后的 Qwen checkpoint 对原始数据进行推理，输出识别结果。

用法:
  python scripts/infer_qwen.py \
      --input data/extracted_orders.jsonl \
      --ckpt reports/output_qwen3_user_full_v1/v1-20260312-122526/checkpoint-2300 \
      --output data/extracted_orders_qwen_result.jsonl
"""
import json
import argparse
from pathlib import Path

import torch
from transformers import AutoModelForCausalLM, AutoTokenizer

SYSTEM = "你是一个信息提取助手，从对话中提取用户(user)的姓名、性别、生日、年龄"


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", required=True)
    parser.add_argument("--ckpt", required=True)
    parser.add_argument("--output", required=True)
    parser.add_argument("--batch-size", type=int, default=4)
    args = parser.parse_args()

    print(f"checkpoint: {args.ckpt}")
    tokenizer = AutoTokenizer.from_pretrained(args.ckpt)
    tokenizer.padding_side = "left"
    model = AutoModelForCausalLM.from_pretrained(
        args.ckpt, torch_dtype=torch.bfloat16, device_map="auto", low_cpu_mem_usage=True
    )
    model.eval()

    items = []
    with open(args.input, encoding="utf-8") as f:
        for line in f:
            if line.strip():
                items.append(json.loads(line))
    print(f"共 {len(items)} 条数据")

    def build_text(item):
        lines = []
        for m in item.get("msc_dict", []):
            prefix = "user" if m["from_user"] else "advisor"
            lines.append(f"{prefix}:{m['text'].strip()}")
        messages = [
            {"role": "system", "content": SYSTEM},
            {"role": "user", "content": "\n".join(lines)},
        ]
        return tokenizer.apply_chat_template(
            messages, tokenize=False, add_generation_prompt=True, enable_thinking=False
        )

    results = []
    with open(args.output, "w", encoding="utf-8") as fout:
        for i in range(0, len(items), args.batch_size):
            batch = items[i:i + args.batch_size]
            texts = [build_text(item) for item in batch]
            with torch.no_grad():
                inputs = tokenizer(texts, return_tensors="pt", padding=True, truncation=True, max_length=4096).to(model.device)
                input_len = inputs.input_ids.shape[1]
                out = model.generate(**inputs, max_new_tokens=128, do_sample=False)
                responses = tokenizer.batch_decode(out[:, input_len:], skip_special_tokens=True)
                del inputs, out
                torch.cuda.empty_cache()

            for item, resp in zip(batch, responses):
                cleaned = resp.strip()
                for prefix in ("```json", "```"):
                    if cleaned.startswith(prefix):
                        cleaned = cleaned[len(prefix):]
                if cleaned.endswith("```"):
                    cleaned = cleaned[:-3]
                try:
                    profile = json.loads(cleaned.strip())
                except Exception:
                    profile = {"error": "Invalid JSON", "raw_output": resp}
                record = {
                    "order_id": item["order_id"],
                    "profile": profile,
                    "raw_output": resp.strip(),
                }
                fout.write(json.dumps(record, ensure_ascii=False) + "\n")
                results.append(record)
                print(f"\n[{item['order_id']}]")
                print(f"  识别结果: {json.dumps(profile, ensure_ascii=False)}")

    print(f"\n结果已保存到: {args.output}")


if __name__ == "__main__":
    main()
