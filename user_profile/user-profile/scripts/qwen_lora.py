#!/usr/bin/env python3
"""
使用 LoRA checkpoint 进行用户画像识别（无需 merge 模型）
用法:
  python scripts/qwen_lora.py -i data/input.jsonl -o data/output.jsonl \
      --ckpt reports/output_qwen3_user_profile_more_data/v1-20260310-145942/checkpoint-2600
"""
import json
import sys
import argparse
import time
from pathlib import Path
import torch
from transformers import AutoModelForCausalLM, AutoTokenizer
from peft import PeftModel

PROJECT_ROOT = Path(__file__).parent.parent
PROMPT_FILE = PROJECT_ROOT / "tests" / "prompt_qwen.txt"


def load_model(ckpt_dir):
    from peft import PeftConfig
    config = PeftConfig.from_pretrained(ckpt_dir)
    base_model_path = config.base_model_name_or_path
    print(f"base model: {base_model_path}")
    print(f"LoRA adapter: {ckpt_dir}")

    tokenizer = AutoTokenizer.from_pretrained(base_model_path)
    tokenizer.padding_side = "left"

    base_model = AutoModelForCausalLM.from_pretrained(
        base_model_path,
        torch_dtype=torch.bfloat16,
        device_map="auto",
        low_cpu_mem_usage=True,
    )
    model = PeftModel.from_pretrained(base_model, ckpt_dir)
    model.eval()
    print("模型加载完成")
    return tokenizer, model


def build_text(item, prompt_template, tokenizer):
    # simplify_tokens 格式：{"messages": [{"role": "system", ...}, {"role": "user", ...}]}
    if "messages" in item:
        messages = [m for m in item["messages"] if m["role"] != "assistant"]
        if not any(m["role"] == "system" for m in messages):
            messages = [{"role": "system", "content": prompt_template}] + messages
    else:
        msc_dict_str = json.dumps(item.get("msc_dict", []), ensure_ascii=False, indent=2)
        full_prompt = f"{prompt_template}\n\n对话数据:\n{msc_dict_str}"
        messages = [{"role": "user", "content": full_prompt}]
    return tokenizer.apply_chat_template(
        messages,
        tokenize=False,
        add_generation_prompt=True,
        enable_thinking=False,
    )


def parse_response(response, order_id):
    cleaned = response.strip()
    for prefix in ("```json", "```"):
        if cleaned.startswith(prefix):
            cleaned = cleaned[len(prefix):]
    if cleaned.endswith("```"):
        cleaned = cleaned[:-3]
    cleaned = cleaned.strip()
    try:
        result = json.loads(cleaned)
        result["order_id"] = order_id
        return result
    except json.JSONDecodeError:
        return {"order_id": order_id, "error": "Invalid JSON", "raw_output": response}


def format_messages_result(item, response):
    """simplify_tokens 格式：把推理结果追加为 assistant message"""
    messages = [m for m in item["messages"] if m["role"] != "assistant"]
    messages.append({"role": "assistant", "content": response.strip()})
    return {"messages": messages}


def process_batch(items, prompt_template, tokenizer, model, batch_size):
    results = []
    for i in range(0, len(items), batch_size):
        batch = items[i:i + batch_size]
        texts = [build_text(item, prompt_template, tokenizer) for item in batch]
        order_ids = [item.get("order_id", "unknown") for item in batch]

        with torch.no_grad():
            inputs = tokenizer(
                texts, return_tensors="pt", padding=True, truncation=True
            ).to(model.device)
            input_len = inputs.input_ids.shape[1]
            generated = model.generate(**inputs, max_new_tokens=256, do_sample=False)
            new_ids = generated[:, input_len:]
            responses = tokenizer.batch_decode(new_ids, skip_special_tokens=True)
            del inputs, generated, new_ids
            torch.cuda.empty_cache()

        for item, response, oid in zip(batch, responses, order_ids):
            if "messages" in item:
                results.append(format_messages_result(item, response))
            else:
                results.append(parse_response(response, oid))
        print(f"  已处理 {min(i + batch_size, len(items))}/{len(items)}", flush=True)
    return results


def main():
    parser = argparse.ArgumentParser(description="LoRA checkpoint 推理")
    parser.add_argument("-i", "--input", required=True)
    parser.add_argument("-o", "--output", required=True)
    parser.add_argument("--ckpt", required=True, help="checkpoint 目录路径")
    parser.add_argument("--batch-size", type=int, default=4)
    parser.add_argument("--max-items", type=int, default=None)
    args = parser.parse_args()

    input_path = Path(args.input)
    if not input_path.exists():
        print(f"错误: 输入文件不存在: {input_path}")
        sys.exit(1)

    output_path = Path(args.output)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    prompt_template = PROMPT_FILE.read_text(encoding="utf-8")
    tokenizer, model = load_model(args.ckpt)

    with open(input_path, encoding="utf-8") as f:
        items = [json.loads(l) for l in f if l.strip()]
    if args.max_items:
        items = items[:args.max_items]
    print(f"共 {len(items)} 条数据")

    t0 = time.time()
    results = process_batch(items, prompt_template, tokenizer, model, args.batch_size)
    elapsed = time.time() - t0

    with open(output_path, "w", encoding="utf-8") as f:
        for r in results:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")

    errors = sum(1 for r in results if "error" in r)
    print(f"\n完成: {len(results)} 条，失败 {errors} 条，耗时 {elapsed:.1f}s")
    print(f"结果已保存到: {output_path}")


if __name__ == "__main__":
    main()
