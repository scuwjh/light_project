import json
import os
import re
import click
from pathlib import Path
from dotenv import load_dotenv
from sklearn.metrics import classification_report, accuracy_score
from chainforge_local_provider import LocalDeepSeekCompletion

from pathlib import Path
from rich.console import Console
import asyncio
import random
from collections import Counter

cprint = Console().print

current_dir = Path(__file__).parent
env_path = current_dir.parent / ".env.dev"
load_dotenv(dotenv_path=env_path)
MODEL_CONFIG = {
    "model": "deepseek-chat",
    "temperature": 0.3,
    "max_tokens": 1000
}

# 加载 System Instruction，默认路径可通过环境变量指定
def load_system_instruction(prompt_path):
    system_instruction_path = os.getenv("SYSTEM_INSTRUCTION_PATH", "system_instruction_detailed.md")
    with open(system_instruction_path, 'r', encoding='utf-8') as f:
        return f.read()

def process_single_sample(context_data, sample):
    try:
        return {
            'context': context_data,
            'response': sample['reply_text'],
            'label': sample['reply_score'],
            'reason': sample.get('reason', None)
        }   
    except Exception as e:
        print(e)
        cprint(sample)
        return None

# 从数据文件加载并处理数据
def load_and_process_data(file_path):
    all_samples = []
    with open(file_path, 'r', encoding='utf-8') as f:
        for line in f:
            data = json.loads(line.strip())
            context_data = data.get('msc_dict', {})
            for sample in data.get('reward_samples', []):
                item = process_single_sample(context_data, sample)
                if item:
                    all_samples.append(item)
    return all_samples

# 划分 fewshot 和 test 集
def split_fewshot_test(all_samples, n_shots_per_class, test_size, random_seed=42, continuous=False):
    random.seed(random_seed)

    grouped = {'p': [], 'n': [], 'm': []}
    for item in all_samples:
        if item['label'] in grouped:
            grouped[item['label']].append(item)

    few_shot_data = []
    few_shot_indices = set()  # 记录 fewshot 的索引，防止重复

    for label in ['p', 'n', 'm']:
        available = grouped[label]
        n_available = len(available)

        if n_available < n_shots_per_class:
            print(f'样本不足，预期 {n_shots_per_class} 个，仅有 {n_available} 个')
            selected = available[:]
        else:
            selected = random.sample(available, n_shots_per_class)

        # 记录被选中的 fewshot 样本索引（使用 id() 确保唯一性）
        for item in selected:
            few_shot_indices.add(id(item))
        few_shot_data.extend(selected)

    # 从剩余样本中选取 test 数据（排除 fewshot）
    remaining = [item for item in all_samples if id(item) not in few_shot_indices]

    if test_size is None or test_size > len(remaining):
        print(f"测试集大小超出范围，使用全部剩余数据 ({len(remaining)} 条)")
        test_data = remaining
    else:
        if continuous:
            test_data = remaining[:test_size]
            print(f"使用连续数据模式: 取前 {test_size} 条")
        else:
            test_data = random.sample(remaining, test_size)

    random.shuffle(few_shot_data)

    print(f"Fewshot 集大小: {len(few_shot_data)} (每类约 {n_shots_per_class} 个)")
    print(f"测试集大小: {len(test_data)}")

    return few_shot_data, test_data


# 构建Prompt - 从文件加载的 System Instruction
def build_prompt(context, response, few_shot_data):
    example_str = ""
    for ex in few_shot_data:
        example_str += (
            f"### Example\n"
            f"Context: {json.dumps(ex['context'], ensure_ascii=False)}\n"
            f"Response: {ex['response']}\n"
            f"Reason: {ex['reason']}\n"
            f"Label: {ex['label']}\n"
        )

    target_str = (
        f"### Your task\n"
        f"Context: {json.dumps(context, ensure_ascii=False)}\n"
        f"Response: {response}\n"
        f"Reason: \n"
        f"Label: \n"
    )
    # 从全局变量获取 system instruction
    return SYSTEM_INSTRUCTION + "\n\n" + example_str + target_str


# 从模型输出中解析score和reason
def parse_output(output_text):
    # 同时匹配大小写字母
    score_pattern = r"Label:\s*([pnmPNM])"
    reason_pattern = r"Reason:\s*(.*)"

    score_match = re.search(score_pattern, output_text, re.IGNORECASE)
    reason_match = re.search(reason_pattern, output_text, re.IGNORECASE | re.DOTALL)

    pred_score = score_match.group(1).lower() if score_match else "Unknown"
    pred_reason = reason_match.group(1).strip() if reason_match else ""

    return pred_score, pred_reason


# 调用大模型api - 异步版本
async def call_llm_api(prompt):
    loop = asyncio.get_event_loop()
    return await loop.run_in_executor(
        None,
        lambda: LocalDeepSeekCompletion(
            prompt=prompt,
            model=MODEL_CONFIG["model"],
            temperature=MODEL_CONFIG["temperature"],
            max_tokens=MODEL_CONFIG["max_tokens"]
        )
    )

# 并发执行所有 LLM API 调用
async def run_llm_tasks(prompts):
    tasks = [call_llm_api(prompt) for prompt in prompts]
    return await asyncio.gather(*tasks)


@click.command()
@click.option("-p", "--prompt_path", default="system_instruction_detailed.md",
              help="提示词文件路径", type=str)
@click.option("-s", "--n_shots_per_class", default=3,
              help="每类 Fewshot 样本数量", type=int)
@click.option("-t", "--test_size", default=100,
              help="测试集大小", type=int)
@click.option("-d", "--data_path", default=None,
              help="数据文件路径 (默认: reward_samples.eval.merged.with_reason.jsonl)", type=str)
@click.option("-m", "--model", default="deepseek-chat",
              help="模型名称", type=str)
@click.option("-T", "--temperature", default=0.3,
              help="模型 temperature 参数", type=float)
@click.option("-M", "--max_tokens", default=1000,
              help="模型 max_tokens 参数", type=int)
@click.option("-S", "--seed", default=42,
              help="随机种子", type=int)
@click.option("-c", "--continuous", is_flag=True, default=False,
              help="测试集是否选择连续数据 (否则随机选取)", type=bool)
def main(prompt_path, n_shots_per_class, test_size, data_path, model, temperature, max_tokens, seed, continuous):
    """对话质量评估脚本 - 支持命令行参数配置"""

    # 更新模型配置
    MODEL_CONFIG["model"] = model
    MODEL_CONFIG["temperature"] = temperature
    MODEL_CONFIG["max_tokens"] = max_tokens

    # 加载 System Instruction
    global SYSTEM_INSTRUCTION
    SYSTEM_INSTRUCTION = load_system_instruction(prompt_path)
    print(f"已加载 System Instruction (约 {len(SYSTEM_INSTRUCTION)} 字符)")
    print(f"模型: {model}, temperature: {temperature}, max_tokens: {max_tokens}")
    print(f"随机种子: {seed}")

    # 确定数据文件路径
    if data_path is None:
        data_path = os.getenv("MY_DATA_PATH", "reward_samples.eval.merged.with_reason.jsonl")

    try:
        all_data = load_and_process_data(data_path)
    except FileNotFoundError:
        print(f"文件不存在: {data_path}")
        print("请检查文件路径或使用 --data_path 参数指定")
        return

    print(f"总共找到 {len(all_data)} 条样本")

    # 划分数据集
    few_shot_data, test_data = split_fewshot_test(
        all_data, n_shots_per_class, test_size,
        random_seed=seed, continuous=continuous
    )

    predict_data = []
    actual_data = []

    # 预构建所有 prompt
    print("正在构建 prompts...")
    prompts = []
    for item in test_data:
        prompt = build_prompt(item['context'], item['response'], few_shot_data)
        prompts.append(prompt)

    # 异步并发调用 LLM API
    print(f"开始并发调用 LLM API (共 {len(prompts)} 条)...")

    # 使用 asyncio.run() 执行异步任务
    llm_outputs = asyncio.run(run_llm_tasks(prompts))

    print("正在解析结果...")
    for i, llm_output in enumerate(llm_outputs):
        pred_score, pred_reason = parse_output(llm_output)
        predict_data.append(pred_score)
        actual_data.append(test_data[i]['label'])

        # 调试：输出前10条预测详情
        if i < 10:
            print(f"[调试 {i}] 预测: {pred_score}, 实际: {test_data[i]['label']}")
            print(f"response: {test_data[i]['response']}")
            print(f"原始输出: {llm_output}")
            print(f"实际reason: {test_data[i]['reason']}")

    print(f"Processed {len(llm_outputs)} / {len(llm_outputs)} samples.")

    # 标签分布统计
    print("\n=== 标签分布 ===")
    pred_dist = Counter(predict_data)
    actual_dist = Counter(actual_data)
    print(f"预测分布: {dict(pred_dist)}")
    print(f"实际分布: {dict(actual_dist)}")

    # 计算指标
    total_samples = len(predict_data)
    valid_indices = [i for i, x in enumerate(predict_data) if x in ['p', 'n', 'm']]
    valid_preds = [predict_data[i] for i in valid_indices]
    valid_actual = [actual_data[i] for i in valid_indices]

    parse_success_rate = len(valid_preds) / total_samples if total_samples > 0 else 0
    print(f"\n模型解析成功率: {parse_success_rate:.2%} ({len(valid_preds)}/{total_samples})")

    if len(valid_preds) > 0:
        print("\n=== 分类报告 ===")
        print(classification_report(valid_actual, valid_preds, labels=['p', 'n', 'm'], zero_division=0))
        print(f"整体准确率 (Accuracy): {accuracy_score(valid_actual, valid_preds):.4f}")
    else:
        print("没有成功解析的预测结果")


if __name__ == "__main__":
    asyncio.run(main())