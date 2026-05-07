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
    "max_tokens": 1000,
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

@click.group()
def cli():
    pass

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