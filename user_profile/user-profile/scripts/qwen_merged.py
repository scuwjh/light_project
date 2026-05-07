#!/usr/bin/env python3
"""
使用微调后的 Qwen 模型进行用户画像识别
支持命令行参数指定输入输出文件
"""
import json
import sys
import argparse
import time
from pathlib import Path
import torch
from transformers import AutoModelForCausalLM, AutoTokenizer

# 配置路径
PROJECT_ROOT = Path(__file__).parent.parent
MODEL_PATH = PROJECT_ROOT / "models" / "qwen3_user_profile_merged"
PROMPT_FILE = PROJECT_ROOT / "tests" / "prompt_qwen.txt"


def load_prompt():
    """加载提示词模板"""
    with open(PROMPT_FILE, 'r', encoding='utf-8') as f:
        return f.read()


def load_model():
    """加载微调后的模型"""
    print(f"正在加载微调模型: {MODEL_PATH}")
    tokenizer = AutoTokenizer.from_pretrained(str(MODEL_PATH))
    tokenizer.padding_side = "left"  # decoder-only 批量推理必须用 left padding
    model = AutoModelForCausalLM.from_pretrained(
        str(MODEL_PATH),
        torch_dtype=torch.float16,
        device_map="auto",
        low_cpu_mem_usage=True
    )
    model.eval()  # 设置为评估模式
    print("模型加载完成")
    return tokenizer, model


def build_text(item, prompt_template, tokenizer):
    """构建单条数据的模型输入文本"""
    msc_dict_str = json.dumps(item.get("msc_dict", []), ensure_ascii=False, indent=2)
    full_prompt = f"{prompt_template}\n\n对话数据:\n{msc_dict_str}"
    messages = [{"role": "user", "content": full_prompt}]
    return tokenizer.apply_chat_template(
        messages,
        tokenize=False,
        add_generation_prompt=True,
        enable_thinking=False
    )


def parse_response(response, order_id):
    """解析模型输出的 JSON"""
    cleaned = response.strip()
    if cleaned.startswith("```json"):
        cleaned = cleaned[7:]
    if cleaned.startswith("```"):
        cleaned = cleaned[3:]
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


def process_batch(items, prompt_template, tokenizer, model):
    """批量处理数据"""
    texts = [build_text(item, prompt_template, tokenizer) for item in items]
    order_ids = [item.get("order_id", "unknown") for item in items]

    with torch.no_grad():
        model_inputs = tokenizer(
            texts,
            return_tensors="pt",
            padding=True,
            truncation=True,
        ).to(model.device)
        input_lengths = model_inputs.input_ids.shape[1]
        generated_ids = model.generate(
            **model_inputs,
            max_new_tokens=256,
            do_sample=False,
        )
        # 只取新生成的 token
        new_ids = generated_ids[:, input_lengths:]
        responses = tokenizer.batch_decode(new_ids, skip_special_tokens=True)

        del model_inputs, generated_ids, new_ids
        torch.cuda.empty_cache()

    return [parse_response(resp, oid) for resp, oid in zip(responses, order_ids)]


def parse_args():
    """解析命令行参数"""
    parser = argparse.ArgumentParser(
        description="使用微调后的 Qwen 模型进行用户画像识别",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
示例用法:
  python scripts/qwen_merged.py -i data/input.jsonl -o data/output.jsonl
  python scripts/qwen_merged.py --input data/input.jsonl --output data/output.jsonl --verbose
        """
    )

    parser.add_argument(
        '-i', '--input',
        type=str,
        required=True,
        help='输入 JSONL 文件路径'
    )

    parser.add_argument(
        '-o', '--output',
        type=str,
        required=True,
        help='输出 JSONL 文件路径'
    )

    parser.add_argument(
        '-v', '--verbose',
        action='store_true',
        help='显示详细输出信息'
    )

    parser.add_argument(
        '--max-items',
        type=int,
        default=None,
        help='最多处理的数据条数（用于测试）'
    )

    parser.add_argument(
        '--batch-size',
        type=int,
        default=4,
        help='批量推理的 batch 大小（默认: 4）'
    )

    return parser.parse_args()


def main():
    args = parse_args()

    print("=" * 60)
    print("用户画像识别脚本 (微调模型版本)")
    print("=" * 60)

    # 验证输入文件
    input_path = Path(args.input)
    if not input_path.exists():
        print(f"错误: 输入文件不存在: {input_path}")
        sys.exit(1)

    # 创建输出目录
    output_path = Path(args.output)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    print(f"\n配置信息:")
    print(f"  输入文件: {input_path}")
    print(f"  输出文件: {output_path}")
    print(f"  模型路径: {MODEL_PATH}")
    print(f"  batch 大小: {args.batch_size}")
    if args.max_items:
        print(f"  最大处理数: {args.max_items}")

    # 加载提示词和模型
    print(f"\n加载提示词: {PROMPT_FILE}")
    prompt_template = load_prompt()

    tokenizer, model = load_model()

    # 读取输入数据
    print(f"\n读取输入数据: {input_path}")
    with open(input_path, 'r', encoding='utf-8') as f:
        lines = f.readlines()

    total_lines = len(lines)
    if args.max_items:
        lines = lines[:args.max_items]

    print(f"共 {total_lines} 条数据，将处理 {len(lines)} 条\n")

    # 处理数据
    results = []
    success_count = 0
    error_count = 0
    durations = []

    batch_size = args.batch_size
    items = [json.loads(line) for line in lines if line.strip()]
    total = len(items)

    for batch_start in range(0, total, batch_size):
        batch = items[batch_start:batch_start + batch_size]
        batch_end = min(batch_start + batch_size, total)
        print(f"处理第 {batch_start+1}-{batch_end}/{total} 条数据...", end='', flush=True)

        try:
            t_start = time.time()
            batch_results = process_batch(batch, prompt_template, tokenizer, model)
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

    # 保存结果
    print(f"\n保存结果到: {output_path}")
    with open(output_path, 'w', encoding='utf-8') as f:
        for result in results:
            f.write(json.dumps(result, ensure_ascii=False) + '\n')

    # 统计信息
    print("\n" + "=" * 60)
    print("处理完成!")
    print(f"  总计: {len(results)} 条")
    print(f"  成功: {success_count} 条")
    print(f"  失败: {error_count} 条")
    if durations:
        total_items = sum(len(items[i:i+batch_size]) for i in range(0, total, batch_size))
        avg_duration = sum(durations) / total_items
        print(f"  平均响应时长: {avg_duration:.2f}s/条")
        print(f"  总耗时: {sum(durations):.2f}s")
    print("=" * 60)


if __name__ == "__main__":
    main()
