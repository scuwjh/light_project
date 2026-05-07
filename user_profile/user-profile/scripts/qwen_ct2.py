#!/usr/bin/env python3
"""
使用 CTranslate2 引擎运行微调后的 Qwen3 模型进行用户画像识别
推理速度比 HuggingFace 原生快 3-5x
"""
import json
import sys
import argparse
import time
from pathlib import Path
import ctranslate2
from transformers import AutoTokenizer

PROJECT_ROOT = Path(__file__).parent.parent
MODEL_PATH = PROJECT_ROOT / "models" / "ct2.qwen3_user_profile"
TOKENIZER_PATH = PROJECT_ROOT / "models" / "qwen3_user_profile_merged"
PROMPT_FILE = PROJECT_ROOT / "tests" / "prompt_qwen.txt"


def load_prompt():
    with open(PROMPT_FILE, 'r', encoding='utf-8') as f:
        return f.read()


def load_model():
    print(f"正在加载 CTranslate2 模型: {MODEL_PATH}")
    tokenizer = AutoTokenizer.from_pretrained(str(TOKENIZER_PATH))
    tokenizer.padding_side = "left"
    generator = ctranslate2.Generator(str(MODEL_PATH), device="cuda", inter_threads=1)
    print("模型加载完成")
    return tokenizer, generator


def build_tokens(item, prompt_template, tokenizer):
    """构建单条数据的 token ids"""
    msc_dict_str = json.dumps(item.get("msc_dict", []), ensure_ascii=False, indent=2)
    full_prompt = f"{prompt_template}\n\n对话数据:\n{msc_dict_str}"
    messages = [{"role": "user", "content": full_prompt}]
    text = tokenizer.apply_chat_template(
        messages,
        tokenize=False,
        add_generation_prompt=True,
        enable_thinking=False,
    )
    return tokenizer.convert_ids_to_tokens(tokenizer.encode(text))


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
        print(f"警告: order_id={order_id} 的输出不是有效的 JSON")
        return {"order_id": order_id, "error": "Invalid JSON", "raw_output": response}


def process_batch(items, prompt_template, tokenizer, generator):
    """批量推理"""
    token_batches = [build_tokens(item, prompt_template, tokenizer) for item in items]
    order_ids = [item.get("order_id", "unknown") for item in items]

    results = generator.generate_batch(
        token_batches,
        max_length=256,
        beam_size=1,  # greedy
        include_prompt_in_result=False,
    )

    outputs = []
    for res, oid in zip(results, order_ids):
        tokens = res.sequences[0]
        response = tokenizer.decode(tokenizer.convert_tokens_to_ids(tokens), skip_special_tokens=True)
        outputs.append(parse_response(response, oid))
    return outputs


def parse_args():
    parser = argparse.ArgumentParser(description="使用 CTranslate2 引擎运行 Qwen3 用户画像识别")
    parser.add_argument('-i', '--input', type=str, required=True, help='输入 JSONL 文件路径')
    parser.add_argument('-o', '--output', type=str, required=True, help='输出 JSONL 文件路径')
    parser.add_argument('--batch-size', type=int, default=8, help='批量推理大小（默认: 8）')
    parser.add_argument('--max-items', type=int, default=None, help='最多处理条数（用于测试）')
    parser.add_argument('-v', '--verbose', action='store_true')
    return parser.parse_args()


def main():
    args = parse_args()

    print("=" * 60)
    print("用户画像识别脚本 (CTranslate2 版本)")
    print("=" * 60)

    input_path = Path(args.input)
    if not input_path.exists():
        print(f"错误: 输入文件不存在: {input_path}")
        sys.exit(1)

    output_path = Path(args.output)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    print(f"\n配置信息:")
    print(f"  输入文件: {input_path}")
    print(f"  输出文件: {output_path}")
    print(f"  模型路径: {MODEL_PATH}")
    print(f"  batch 大小: {args.batch_size}")

    prompt_template = load_prompt()
    tokenizer, generator = load_model()

    print(f"\n读取输入数据: {input_path}")
    with open(input_path, 'r', encoding='utf-8') as f:
        items = [json.loads(line) for line in f if line.strip()]

    if args.max_items:
        items = items[:args.max_items]
    total = len(items)
    print(f"共 {total} 条数据\n")

    results = []
    success_count = 0
    error_count = 0
    durations = []
    batch_size = args.batch_size

    for batch_start in range(0, total, batch_size):
        batch = items[batch_start:batch_start + batch_size]
        batch_end = min(batch_start + batch_size, total)
        print(f"处理第 {batch_start+1}-{batch_end}/{total} 条数据...", end='', flush=True)

        try:
            t_start = time.time()
            batch_results = process_batch(batch, prompt_template, tokenizer, generator)
            duration = time.time() - t_start
            durations.append(duration)

            batch_errors = sum(1 for r in batch_results if "error" in r)
            error_count += batch_errors
            success_count += len(batch_results) - batch_errors
            results.extend(batch_results)
            print(f" [成功 {len(batch_results)-batch_errors}/{len(batch_results)}] ({duration:.2f}s, 均 {duration/len(batch):.2f}s/条)")

            if args.verbose:
                for r in batch_results:
                    print(f"  结果: {json.dumps(r, ensure_ascii=False)[:100]}...")

        except Exception as e:
            error_count += len(batch)
            print(f" [异常: {str(e)}]")
            for item in batch:
                results.append({"order_id": item.get("order_id", "unknown"), "error": str(e)})

    print(f"\n保存结果到: {output_path}")
    with open(output_path, 'w', encoding='utf-8') as f:
        for result in results:
            f.write(json.dumps(result, ensure_ascii=False) + '\n')

    print("\n" + "=" * 60)
    print("处理完成!")
    print(f"  总计: {len(results)} 条")
    print(f"  成功: {success_count} 条")
    print(f"  失败: {error_count} 条")
    if durations:
        avg = sum(durations) / total
        print(f"  平均响应时长: {avg:.2f}s/条")
        print(f"  总耗时: {sum(durations):.2f}s")
    print("=" * 60)


if __name__ == "__main__":
    main()
