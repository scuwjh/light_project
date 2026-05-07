import time
import threading
import json
import os
import random
import re
import hashlib
from datetime import datetime
from collections import Counter
from pathlib import Path

import click
from dotenv import load_dotenv
from rich.console import Console
from sklearn.metrics import accuracy_score, classification_report
from openai import OpenAI
from tqdm import tqdm
import concurrent.futures

random.seed(42)
file_lock = threading.Lock()
cprint = Console().print

current_dir = Path(__file__).parent
env_path = current_dir.parent / ".env.dev"
load_dotenv(dotenv_path=env_path)
MODEL_CONFIG = {
    "model": "deepseek-chat",
    "temperature": 0.3,
    "max_tokens": 1000
}
API_KEY = os.getenv("OPENAI_API_KEY")
BASE_URL = os.getenv("OPENAI_API_BASE")
client = OpenAI(api_key=API_KEY, base_url=BASE_URL)

# 加载 System Instruction，默认路径可通过环境变量指定
def load_system_instruction(prompt_path):
    system_instruction_path = os.getenv("SYSTEM_INSTRUCTION_PATH", prompt_path)
    with open(system_instruction_path, 'r', encoding='utf-8') as f:
        return f.read()

# 从数据文件加载并处理数据
def load_and_process_data(file_path):
    all_samples = []
    with open(file_path, 'r', encoding='utf-8') as f:
        for line in f:
            data = json.loads(line.strip())
            context_data = data.get('msc_dict', [])
            sample_data = data.get('reward_samples', [])
            all_samples.append({
                'context': context_data,
                'samples': sample_data
            })
    return all_samples

# 选取context，保证每个context有足够的fewshot和测试样本
def select_context(all_samples, n_context_number, test_size, n_shots_per_class=10):
    remaining = [item for item in all_samples if len(item['samples']) >= test_size + n_shots_per_class]
    if len(all_samples) <= n_context_number:
        return remaining
    else:
        return random.sample(remaining, n_context_number)
    
# 选取fewshot和测试集
def split_fewshot_test(sample_data, n_shots_per_class, test_size):
    few_shot_data = []
    test_data = []
    grouped = {'p': [], 'n': [], 'm': []}
    for sample in sample_data:
        grouped[sample['reply_score']].append(sample)
    few_shot_indices = set()
    m_num = round(0.1*n_shots_per_class)
    n_num = round(0.5*n_shots_per_class)
    p_num = n_shots_per_class - m_num - n_num
    pnm_num = [p_num, n_num, m_num]
    for index, label in enumerate(['p', 'n', 'm']):
        available = grouped[label]
        n_available = len(available)
        if n_available < pnm_num[index]:
            print(f'{label}样本不足，预期 {pnm_num[index]} 个，仅有 {n_available} 个')
            selected = random.sample(grouped[label], n_available)
            selected.extend(random.sample(grouped['p'], k=pnm_num[index]-n_available)) 
        else:
            selected = random.sample(available, pnm_num[index])
        for item in selected:
            few_shot_indices.add(id(item))
        few_shot_data.extend(selected)
    remaining = [item for item in sample_data if id(item) not in few_shot_indices]
    if test_size is None or test_size > len(remaining):
        print(f"测试集大小超出范围，使用全部剩余数据 ({len(remaining)} 条)")
        test_data = remaining
    else:
        test_data = random.sample(remaining, test_size)
    print(f"Fewshot 集大小: {n_shots_per_class}")
    print(f"测试集大小: {len(test_data)}")
    return few_shot_data, test_data

# 在context粒度构建Prompt 
def build_prompt(context_data, n_shots_per_class, test_size, system_instruction):
    example_str = (
        f"### Example\n"
        f"Context: {context_data['context']}\n"
    )
    target_str = (
        f"### Your task\n"
        f"Context: {context_data['context']}\n"
    )
    few_shot_data, test_data = split_fewshot_test(context_data['samples'], n_shots_per_class, test_size)
    for idx, ex in enumerate(few_shot_data):
        try:
            example_str += (
                f"Response {idx}: {ex['reply_text']}\n"
                f"Reason {idx}: {ex.get('reason', '')}\n"
                f"Label {idx}: {ex['reply_score']}\n"
            )
        except Exception as e:
            print(f"Error processing few-shot example: {e}")
    test_label = []
    for idx, ts in enumerate(test_data):
        test_label.append(
            {
                'label': ts['reply_score'],
                'reason': ts.get('reason', '')
            }
        )
        target_str += (
            f"Response {idx}: {ts['reply_text']}\n"
            f"Reason {idx}: \n"
            f"Label {idx}: \n"
    )
    return test_label, system_instruction + "\n" + example_str + "\n" + target_str


# 从模型输出中解析label和reason
def parse_output(output_text):
    pattern = (
        r'Label \d+:\s*([pnmPNM])'
        r'.*?'
        r'Reason \d+:\s*(.*?)'
        r'(?=(?:Label \d+:)|$)'
    )
    results = []
    for label, reason in re.findall(pattern, output_text, re.IGNORECASE | re.DOTALL):
        results.append({
            'label': label.lower(),
            'reason': reason.strip()
        })
    return results

# 生成id唯一的请求标识符
def generate_task_id(prompt):
    config_str = f"{MODEL_CONFIG['model']}_{MODEL_CONFIG['temperature']}_{MODEL_CONFIG['max_tokens']}"
    content = f"{prompt}_{config_str}"
    md5_hash = hashlib.md5(content.encode('utf-8')).hexdigest()
    return md5_hash

# 获取已完成的任务id
def get_completed_task_ids(log_file):
    completed_ids = set()
    if not os.path.exists(log_file):
        return completed_ids
    with open(log_file, 'r', encoding='utf-8') as f:
        for line in f:
            try:
                log_entry = json.loads(line.strip())
                completed_ids.add(log_entry['task_id'])
            except json.JSONDecodeError:
                continue
    return completed_ids

# 保存断点续传结果
def append_result(log_file, task_id, prompt, output):
    with file_lock:
        with open(log_file, 'a', encoding='utf-8') as f:
            log_entry = {
                'task_id': task_id,
                'prompt': prompt,
                'output': output
            }
            f.write(json.dumps(log_entry, ensure_ascii=False) + '\n')    

# 创建result.json文件
def create_result_file(dir_path):
    time_str = datetime.now().strftime("%m%d%H%M%S")
    file_name = f"result_{time_str}.json"
    file_path = os.path.join(dir_path, file_name)
    with open(file_path, 'w', encoding='utf-8') as f:
        f.write("") 
    return file_name

# 调用大模型api 
def call_llm_api(prompt):
    start = time.time()
    chat_completion = client.chat.completions.create(
        messages=[
            {"role": "user", "content": prompt}
        ],
        model=MODEL_CONFIG["model"],
        temperature=MODEL_CONFIG["temperature"], 
        max_tokens=MODEL_CONFIG["max_tokens"]
    )
    spend = time.time() - start
    useage_info = {}
    if hasattr(chat_completion, 'usage'):
        useage_info = {
            "prompt_tokens": getattr(chat_completion.usage, "prompt_tokens", 0),
            "completion_tokens": getattr(chat_completion.usage, "completion_tokens", 0),
            "total_tokens": getattr(chat_completion.usage, "total_tokens", 0)
        }

        print(f"token使用: {useage_info}调用模型耗时: {spend:.2f} 秒")
    return chat_completion.choices[0].message.content

# 并发执行所有 LLM API 调用，支持断点续跑
def run_llm_tasks(prompts, max_concurrent=20, timeout=120, file_name=None):
    file_path = os.getenv("RESTART_FILE_PATH")
    if file_name is None:
        file_name = create_result_file(file_path)        
    id_list = [generate_task_id(prompt) for prompt in prompts]
    completed_ids = get_completed_task_ids(os.path.join(file_path, file_name))
    tasks_to_run = [prompts[i] for i in range(len(prompts)) if id_list[i] not in completed_ids]
    if not tasks_to_run:
        print("所有任务均已完成，无需继续执行")
        return os.path.join(file_path, file_name) 
    print(f"需要处理的任务数量: {len(tasks_to_run)}")

    with concurrent.futures.ThreadPoolExecutor(max_workers=max_concurrent) as executor:
        futures = {
            executor.submit(call_llm_api, prompt): prompt for prompt in tasks_to_run
        }
        for future in tqdm(concurrent.futures.as_completed(futures), total=len(tasks_to_run), desc="Processing LLM tasks"):
            prompt = futures[future]
            task_id = generate_task_id(prompt)
            try:
                output = future.result(timeout=timeout)
                append_result(os.path.join(file_path, file_name), task_id, prompt, output)
            except Exception as e:
                print(f"任务 {task_id} 执行失败: {e}")
    return os.path.join(file_path, file_name) 

def run_evaluation(prompt_path, n_shots_per_class, n_context_number, test_size, data_path, model, temperature, max_tokens, file_name):
    # 更新模型配置
    MODEL_CONFIG["model"] = model
    MODEL_CONFIG["temperature"] = temperature
    MODEL_CONFIG["max_tokens"] = max_tokens

    # 加载 System Instruction
    system_instruction = load_system_instruction(prompt_path)
    print(f"已加载 System Instruction (约 {len(system_instruction)} 字符)")
    print(f"模型: {model}, temperature: {temperature}, max_tokens: {max_tokens}")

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

    # 随机选取 context 数据
    context_datas = select_context(all_data, n_context_number, test_size, n_shots_per_class)
    
    # 预构建所有 prompt
    print("正在构建 prompts...")
    prompts = []
    test_labels = []
    for item in context_datas:
        test_label, prompt = build_prompt(item, n_shots_per_class, test_size, system_instruction)
        prompts.append(prompt)
        test_labels.extend(test_label)

    # 执行异步任务
    res_path = run_llm_tasks(prompts, 20, 120, file_name)
    results_map = {}
    with open(res_path, 'r', encoding='utf-8') as f:
        for line in f:
            try:
                data = json.loads(line.strip())
                results_map[data['task_id']] = data['output']
            except:
                continue
    llm_outputs = []    
    for prompt in prompts:
        task_id = generate_task_id(prompt)
        llm_outputs.append(results_map.get(task_id, ""))
    print(f"len(llm_outputs): {len(llm_outputs)}")
    print("正在解析结果...")
    predict_data = []
    for llm_output in llm_outputs:
        print(type(llm_output))
        result = parse_output(llm_output)
        predict_data.extend(result)

    # 标签分布统计
    print("\n=== 标签分布 ===")
    pred_dist = Counter([item['label'] for item in predict_data])
    actual_dist = Counter([item['label'] for item in test_labels])
    print(f"预测分布: {dict(pred_dist)}")
    print(f"实际分布: {dict(actual_dist)}")

    # 计算指标
    total_samples = len(predict_data)
    valid_indices = [i for i, x in enumerate(predict_data) if x['label'] in ['p', 'n', 'm']]
    valid_preds = [predict_data[i]['label'] for i in valid_indices]
    valid_actual = [test_labels[i]['label'] for i in valid_indices]
    parse_success_rate = len(valid_preds) / total_samples if total_samples > 0 else 0
    print(f"\n模型解析成功率: {parse_success_rate:.2%} ({len(valid_preds)}/{total_samples})")  
    if len(valid_preds) > 0:
        print("\n=== 分类报告 ===")
        print(classification_report(valid_actual, valid_preds, labels=['p', 'n', 'm'], zero_division=0))
        print(f"整体准确率 (Accuracy): {accuracy_score(valid_actual, valid_preds):.4f}")
    else:
        print("没有成功解析的预测结果")

@click.group()
def cli():
    pass

@cli.command(name="eval")
@click.option("-p", "--prompt_path", default="system_instruction_detailed.md",
              help="提示词文件路径", type=str)
@click.option("-s", "--n_shots_per_class", default=10,
              help="每类 Fewshot 样本数量", type=int)
@click.option("-C", "--n_context_number", default=5,
              help="context的数量", type=int)
@click.option("-t", "--test_size", default=60,
              help="测试集大小", type=int)
@click.option("-d", "--data_path", default=None,
              help="数据文件路径 (默认: reward_samples.eval.merged.with_reason.jsonl)", type=str)
@click.option("-m", "--model", default="deepseek-chat",
              help="模型名称", type=str)
@click.option("-T", "--temperature", default=0.3,
              help="模型 temperature 参数", type=float)
@click.option("-M", "--max_tokens", default=1000,
              help="模型 max_tokens 参数", type=int)
@click.option("-f", "--file_name", default=None,
              help="断点续跑的文件名称", type=str)
def eval_command(prompt_path, n_shots_per_class, n_context_number, test_size, data_path, model, temperature, max_tokens, file_name):
    run_evaluation(
        prompt_path,
        n_shots_per_class,
        n_context_number,
        test_size,
        data_path,
        model,
        temperature,
        max_tokens,
        file_name
    )

if __name__ == "__main__":
    cli()