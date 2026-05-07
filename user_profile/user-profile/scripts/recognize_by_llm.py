import time
import json
from pathlib import Path
import random
import os
import threading
import hashlib
from datetime import datetime

import click
from dotenv import load_dotenv
from sklearn.metrics import classification_report, accuracy_score
from openai import OpenAI
from tqdm import tqdm
import concurrent.futures

random.seed(42)

file_lock = threading.Lock()
CURRENT_DIR = Path(__file__).parent
ENV_PATH = CURRENT_DIR / ".env"
PROMPT_PATH = CURRENT_DIR / "instruction.txt"
RAW_DATA_PATH = CURRENT_DIR / "raw_data.json"
LABELED_DATA_PATH = CURRENT_DIR / "labeled_data.json"
PARA_DATA_PATH = CURRENT_DIR / "para_data.json"
ASSESS_RESULT_PATH = CURRENT_DIR / "restart_files"
MODEL_CONFIG = {
    "model": "deepseek-chat",
    "temperature": 0.3,
}
load_dotenv(dotenv_path=ENV_PATH)
API_KEY = os.getenv("OPENAI_API_KEY")
BASE_URL = os.getenv("OPENAI_API_BASE")
client = OpenAI(api_key=API_KEY, base_url=BASE_URL)

def load_prompt(path=PROMPT_PATH):
    with open(path, "r", encoding="utf-8") as f:
        prompt = f.read()
    return prompt

def load_labeled_data(path=LABELED_DATA_PATH):
    with open(path, "r", encoding="utf-8") as f:
        labeled_data = json.load(f)
    return labeled_data

def load_para_data(path=PARA_DATA_PATH):
    with open(path, "r", encoding="utf-8") as f:
        para_data = json.load(f)
    return para_data
    
def get_few_shot_examples(para_data, conversation_groups=5):
    book1 = para_data["en_conversations_with_god_1"]
    chapters_num = len(book1)
    selected_chapters = book1[f"Chapter {random.randint(1, chapters_num)}"]
    begin_pos = random.randint(0, len(selected_chapters) - 2 * conversation_groups)
    return selected_chapters[begin_pos:begin_pos + 2 * conversation_groups]

def get_context(chapter_data, sentence_id, window_size=3):
    forward_context = []
    backward_context = []
    if sentence_id < window_size:
        forward_context = chapter_data[0:sentence_id]
        backward_context = chapter_data[sentence_id + 1:sentence_id + 1 + window_size]
        return backward_context, forward_context
    if sentence_id + window_size > len(chapter_data):
        forward_context = chapter_data[sentence_id - window_size:sentence_id]
        backward_context = chapter_data[sentence_id + 1:len(chapter_data)]
        return backward_context, forward_context
    forward_context = chapter_data[sentence_id - window_size:sentence_id]
    backward_context = chapter_data[sentence_id + 1:sentence_id + 1 + window_size]
    return backward_context, forward_context

def build_prompt(few_shot_examples, backward_context, current_sentence, forward_context):
    prompt = load_prompt()
    prompt += "\n ### Real Examples from the book (Study the transition):\n"
    for example in few_shot_examples:
        prompt += f"{example['character']}: {example['text']}\n"
    prompt += "### Your task is to provide character of current sentence based on contexts(god or author): \n"
    prompt += "Forward contexts:"
    for ctx in forward_context:
        prompt += f"{ctx['text']} "
    prompt += f"\nCurrent Sentence: {current_sentence}\n"
    prompt += "Backward contexts: "
    for ctx in backward_context:
        prompt += f"{ctx['text']} "
    prompt += f"\nCharacter: "
    return prompt

def call_llm_api(prompt):
    start = time.time()
    response = client.chat.completions.create(
        messages=[
            {"role": "user", "content": prompt}
        ],
        **MODEL_CONFIG
    )
    end = time.time()
    if hasattr(response, 'usage'):
        print(f"Token usage: {response.usage}, Time taken: {end - start:.2f} seconds")
    return response.choices[0].message.content.strip()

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

# 并发执行所有 LLM API 调用，支持断点续跑
def run_llm_tasks(prompts, max_concurrent=20, timeout=120, file_name=None):
    if file_name is None:
        file_name = create_result_file(ASSESS_RESULT_PATH)        
    id_list = [generate_task_id(prompt) for prompt in prompts]
    completed_ids = get_completed_task_ids(os.path.join(ASSESS_RESULT_PATH, file_name))
    tasks_to_run = [prompts[i] for i in range(len(prompts)) if id_list[i] not in completed_ids]
    if not tasks_to_run:
        print("所有任务均已完成，无需继续执行")
        return os.path.join(ASSESS_RESULT_PATH, file_name) 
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
                append_result(os.path.join(ASSESS_RESULT_PATH, file_name), task_id, prompt, output)
            except Exception as e:
                print(f"任务 {task_id} 执行失败: {e}")
    return os.path.join(ASSESS_RESULT_PATH, file_name) 

def llm_evaluation(conversation_groups, window_size, model, temperature, max_tokens, file_name):
    labeled_data = load_labeled_data()
    para_data = load_para_data()
    few_shot_examples = get_few_shot_examples(para_data, conversation_groups)
    MODEL_CONFIG['model'] = model
    MODEL_CONFIG['temperature'] = temperature
    MODEL_CONFIG['max_tokens'] = max_tokens

    prompts = []
    gt_map = {}

    chapter_restrict = 13  # 限制处理的章节数，防止消耗太多token
    for chapter_id in range(1, len(labeled_data["en_conversations_with_god_1"]) + 1 - chapter_restrict):
        chapter_data = labeled_data["en_conversations_with_god_1"][f"Chapter {chapter_id}"]
        for sentence_id, sentence in enumerate(chapter_data):
            backward_context, forward_context = get_context(chapter_data, sentence_id, window_size)
            prompt = build_prompt(few_shot_examples, backward_context, sentence['text'], forward_context)
            prompts.append(prompt)
            t_id = generate_task_id(prompt)
            gt_map[t_id] = sentence['character']

    result_file = run_llm_tasks(prompts, max_concurrent=20, timeout=120, file_name=file_name)

    predictions = []
    ground_truths = []
    with open(result_file, 'r', encoding='utf-8') as f:
        for line in f:
            log_entry = json.loads(line.strip())
            task_id = log_entry['task_id']
            pred_output = log_entry['output']
            if task_id in gt_map:
                predictions.append(pred_output)
                ground_truths.append(gt_map[task_id])
                if pred_output != gt_map[task_id]:
                    current_sentence = log_entry['prompt'].split("Current Sentence:")[1].split("\n")[0].strip()
                    print(f"Mismatch - GT: {gt_map[task_id]}, Pred: {pred_output}, Sentence: {current_sentence}")

    print("Classification Report:")
    print(classification_report(ground_truths, predictions))
    print("Accuracy:", accuracy_score(ground_truths, predictions))

# ========== 用户画像识别功能 ==========

def read_jsonl(path):
    """读取 JSONL 文件"""
    data = []
    with open(path, 'r', encoding='utf-8') as f:
        for line in f:
            data.append(json.loads(line))
    return data


def write_jsonl(path, data):
    """写入 JSONL 文件"""
    with open(path, 'w', encoding='utf-8') as f:
        for item in data:
            f.write(json.dumps(item, ensure_ascii=False) + '\n')


def parse_llm_response(response):
    """解析 LLM 响应，提取 JSON"""
    try:
        # 尝试直接解析
        return json.loads(response)
    except json.JSONDecodeError:
        # 尝试从 Markdown 代码块中提取
        if '```json' in response:
            json_str = response.split('```json')[1].split('```')[0].strip()
        elif '```' in response:
            json_str = response.split('```')[1].split('```')[0].strip()
        else:
            # 尝试找到第一个 { 和最后一个 }
            start = response.find('{')
            end = response.rfind('}')
            if start != -1 and end != -1:
                json_str = response[start:end+1]
            else:
                return None
        return json.loads(json_str)
    except Exception:
        return None


def process_profile_recognition(input_path, output_path, prompt_path, max_concurrent, model, temperature, max_tokens):
    """用户画像识别主函数"""
    # 读取数据
    print(f"读取数据: {input_path}")
    data = read_jsonl(input_path)
    print(f"总数据量: {len(data)}")

    # 读取提示词
    print(f"读取提示词: {prompt_path}")
    with open(prompt_path, 'r', encoding='utf-8') as f:
        prompt_template = f.read()

    # 更新模型配置
    MODEL_CONFIG['model'] = model
    MODEL_CONFIG['temperature'] = temperature
    if max_tokens is not None:
        MODEL_CONFIG['max_tokens'] = max_tokens
    else:
        MODEL_CONFIG.pop('max_tokens', None)

    # 准备输出目录
    output_dir = os.path.dirname(output_path)
    if output_dir and not os.path.exists(output_dir):
        os.makedirs(output_dir)

    # 失败日志路径
    fail_log_path = output_path.replace('.jsonl', '_fail_log.jsonl')

    # 检查已处理的数据（断点续传）
    processed_order_ids = set()
    if os.path.exists(output_path):
        print(f"发现已有输出，检查断点续传...")
        existing_data = read_jsonl(output_path)
        for item in existing_data:
            processed_order_ids.add(item['order_id'])
        print(f"已处理 {len(processed_order_ids)} 条数据，跳过")

    # 构建任务列表
    tasks_to_process = []
    for item in data:
        if item['order_id'] not in processed_order_ids:
            tasks_to_process.append(item)

    if not tasks_to_process:
        print("所有数据均已处理完成")
        return

    print(f"需要处理 {len(tasks_to_process)} 条数据")

    # 构建 prompts
    prompts = []
    prompt_to_item = {}
    for item in tasks_to_process:
        prompt = f"{prompt_template}\n\n输入数据:\n{json.dumps(item['msc_text'],ensure_ascii=False, indent=2)}"
        prompts.append(prompt)
        prompt_to_item[id(prompt)] = item

    # 并发处理
    results = []
    completed_count = 0
    error_count = 0

    with concurrent.futures.ThreadPoolExecutor(max_workers=max_concurrent) as executor:
        future_to_prompt = {executor.submit(call_llm_api, prompt): prompt for prompt in prompts}

        for future in tqdm(concurrent.futures.as_completed(future_to_prompt), total=len(prompts), desc="识别用户画像"):
            prompt = future_to_prompt[future]
            item = prompt_to_item[id(prompt)]

            response = None
            try:
                response = future.result(timeout=120)
                profile = parse_llm_response(response)

                if profile:
                    item['profile'] = profile
                    results.append(item)
                    completed_count += 1

                    # 实时追加写入（防止程序中断丢失数据）
                    with open(output_path, 'a', encoding='utf-8') as f:
                        f.write(json.dumps(item, ensure_ascii=False) + '\n')
                else:
                    print(f"解析失败: {item['order_id']}")
                    error_count += 1
                    with open(fail_log_path, 'a', encoding='utf-8') as f:
                        f.write(json.dumps({
                            'order_id': item['order_id'],
                            'reason': 'parse_failed',
                            'prompt': prompt,
                            'raw_output': response,
                        }, ensure_ascii=False) + '\n')

            except Exception as e:
                print(f"处理失败 {item['order_id']}: {e}")
                error_count += 1
                with open(fail_log_path, 'a', encoding='utf-8') as f:
                    f.write(json.dumps({
                        'order_id': item['order_id'],
                        'reason': str(e),
                        'prompt': prompt,
                        'raw_output': response,
                    }, ensure_ascii=False) + '\n')

    print(f"\n=== 处理完成 ===")
    print(f"成功: {completed_count} 条")
    print(f"失败: {error_count} 条")
    print(f"输出文件: {output_path}")


@click.group()
def cli():
    pass


@cli.command()
@click.option('--input', 'input_path', required=True, help='Input data file')
@click.option('--output', 'output_path', default=None, help='Output file (默认: 输入文件名_llm_result.jsonl)')
@click.option('--prompt', 'prompt_path', default='scripts/prompt.txt', help='Prompt file')
@click.option('--max_concurrent', default=20, help='Max concurrent requests')
@click.option('--model', default='deepseek-chat', help='LLM model to use')
@click.option('--temperature', default=0.3, help='Temperature setting')
@click.option('--max_tokens', default=None, type=int, help='Max tokens for response (默认不设置，使用模型默认最大值)')
def recognize(input_path, output_path, prompt_path, max_concurrent, model, temperature, max_tokens):
    """调用大模型识别用户画像信息"""
    # 如果没有指定输出路径，自动生成
    if output_path is None:
        input_dir = os.path.dirname(input_path)
        input_filename = os.path.basename(input_path)

        # 去掉 .jsonl 后缀
        if input_filename.endswith('.jsonl'):
            base_filename = input_filename[:-6]
        else:
            base_filename = input_filename

        output_filename = base_filename + '_llm_result.jsonl'
        output_path = os.path.join(input_dir, output_filename)

        print(f"输出文件: {output_path}")

    process_profile_recognition(input_path, output_path, prompt_path, max_concurrent, model, temperature, max_tokens)


@cli.command()
@click.option('--conversation_groups', default=5, help='Number of conversation groups for few-shot examples.')
@click.option('--window_size', default=3, help='Context window size.')
@click.option('--model', default='deepseek-chat', help='LLM model to use.')
@click.option('--temperature', default=0.3, help='Temperature setting for LLM.')
@click.option('--max_tokens', default=1000, help='Max tokens for LLM response.')
@click.option('--file_name', default=None, help='Result file name for logging.')
def evaluate(conversation_groups, window_size, model, temperature, max_tokens, file_name):
    llm_evaluation(conversation_groups, window_size, model, temperature, max_tokens, file_name)


if __name__ == "__main__":
    cli()
