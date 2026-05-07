#!/usr/bin/env python3
"""
用户画像识别脚本
使用 Qwen 模型识别对话中的用户画像信息
"""
import json
import sys
from pathlib import Path
from transformers import AutoModelForCausalLM, AutoTokenizer

# 配置路径
PROJECT_ROOT = Path(__file__).parent.parent
MODEL_PATH = PROJECT_ROOT / "models" / "Qwen" / "Qwen3-0.6B"
PROMPT_FILE = PROJECT_ROOT / "tests" / "prompt_qwen.txt"
INPUT_FILE = PROJECT_ROOT / "data" / "stat_code2text_items" / "items_1_10.jsonl"
OUTPUT_FILE = PROJECT_ROOT / "data" / "stat_code2text_items" / "items_1_10_profiles.jsonl"


def load_prompt():
    with open(PROMPT_FILE, 'r', encoding='utf-8') as f:
        return f.read()


def load_model():
    print(f"正在加载模型: {MODEL_PATH}")
    tokenizer = AutoTokenizer.from_pretrained(str(MODEL_PATH))
    model = AutoModelForCausalLM.from_pretrained(
        str(MODEL_PATH),
        dtype="auto",
        device_map="auto"
    )
    print("模型加载完成")
    return tokenizer, model


def process_item(item, prompt_template, tokenizer, model):
    # 构建完整的提示词
    msc_dict_str = json.dumps(item.get("msc_dict", []), ensure_ascii=False, indent=2)
    order_id = item.get("order_id", "unknown")

    full_prompt = f"{prompt_template}\n\n对话数据:\n{msc_dict_str}"

    # 准备模型输入
    messages = [{"role": "user", "content": full_prompt}]
    text = tokenizer.apply_chat_template(
        messages,
        tokenize=False,
        add_generation_prompt=True,
        enable_thinking=False
    )

    # 生成响应
    model_inputs = tokenizer([text], return_tensors="pt").to(model.device)
    generated_ids = model.generate(**model_inputs, max_new_tokens=1024)
    output_ids = generated_ids[0][len(model_inputs.input_ids[0]):]
    response = tokenizer.decode(output_ids, skip_special_tokens=True)

    return response
    


def main():
    print("=" * 60)
    print("用户画像识别脚本")
    print("=" * 60)

    print(f"\n加载提示词: {PROMPT_FILE}")
    prompt_template = load_prompt()

    tokenizer, model = load_model()

    print(f"\n读取输入数据: {INPUT_FILE}")
    with open(INPUT_FILE, 'r', encoding='utf-8') as f:
        lines = f.readlines()

    print(f"共{len(lines)}条数据待处理\n")

    results = []
    for idx, line in enumerate(lines, 1):
        if not line.strip():
            continue

        print(f"处理第{idx}/{len(lines)}条数据...")
        item = json.loads(line)
        result = process_item(item, prompt_template, tokenizer, model)
        results.append(result)
        print(f"识别结果:{result}...")
        print()

    print(f"保存结果到:{OUTPUT_FILE}")
    with open(OUTPUT_FILE, 'w', encoding='utf-8') as f:
        for result in results:
            f.write(json.dumps(result, ensure_ascii=False) + '\n')

    print(f"\n处理完成!共处理{len(results)}条数据")
    print("=" * 60)


if __name__ == "__main__":
    main()
