import os
import sys
import json
import time
import click
import shutil
import datetime
from collections import Counter
import random
import asyncio
import logging
import collections
import functools
import itertools
from functools import partial
import traceback
from pathlib import Path


import requests
from tqdm import tqdm, trange
from openai import OpenAI

from pytools.tools import cprint, console
from pytools import tools, psychic_tool

@click.group()
def script():
    pass

_original_command = click.Group.command

def custom_command(self, *args, **kwargs):
    def decorator(f):
        f = with_rich_exception(f)
        f = time_decorator(f)
        return _original_command(self, *args, **kwargs)(f)
    return decorator

click.Group.command = custom_command

@click.group()
def script():
    pass

def with_rich_exception(f):
    @functools.wraps(f)
    def wrapper(*args, **kwargs):
        try:
            return f(*args, **kwargs)
        except Exception as e:
            console.print_exception(show_locals=False)
            sys.exit(1)
    return wrapper

def time_decorator(func):
    @functools.wraps(func)
    def wrapper(*args, **kwargs):
        start_time = time.time()
        result = func(*args, **kwargs)
        end_time = time.time()
        execution_time = end_time - start_time
        msg = (f"函数名称: {func.__name__}, 执行时间: {execution_time:.1f}秒")
        try:
            if execution_time > 60:
                tools.send_fs_notify(msg=msg, title=f"{func.__name__} 执行结束")
        except Exception as e:
            logging.exception(e)
        return result
    return wrapper

def make_sync(func):
    @functools.wraps(func)
    def wrapper(*args, **kwargs):
        return asyncio.run(func(*args, **kwargs))
    return wrapper

client = OpenAI(
    # 若没有配置环境变量，可用百炼API Key将下行替换为：api_key="sk-xxx"。但不建议在生产环境中直接将API Key硬编码到代码中，以减少API Key泄露风险。
    api_key="sk-3b38eee2f10741fd9f1755ef9714a0e4",
    base_url="https://dashscope.aliyuncs.com/compatible-mode/v1"  # 百炼服务的base_url
)

def upload_file(file_path):
    print(f"正在上传包含请求信息的JSONL文件...")
    file_object = client.files.create(file=Path(file_path), purpose="batch")
    print(f"文件上传成功。得到文件ID: {file_object.id}\n")
    return file_object.id

def create_batch_job(input_file_id):
    print(f"正在基于文件ID，创建Batch任务...")
    # 请注意：选择Embedding文本向量模型进行调用时，endpoint的值需填写"/v1/embeddings"。
    batch = client.batches.create(input_file_id=input_file_id, endpoint="/v1/chat/completions", completion_window="24h")
    print(f"Batch任务创建完成。 得到Batch任务ID: {batch.id}\n")
    return batch.id

def check_job_status(batch_id):
    print(f"正在检查Batch任务状态...")
    batch = client.batches.retrieve(batch_id=batch_id)
    print(f"Batch任务状态: {batch.status}, 进度: {batch.request_counts}\n")
    return batch.status

def get_output_id(batch_id):
    print(f"正在获取Batch任务中执行成功请求的输出文件ID...")
    batch = client.batches.retrieve(batch_id=batch_id)
    print(f"输出文件ID: {batch.output_file_id}\n")
    return batch.output_file_id

def get_error_id(batch_id):
    # print(f"正在获取Batch任务中执行错误请求的输出文件ID...")
    batch = client.batches.retrieve(batch_id=batch_id)
    # print(f"错误文件ID: {batch.error_file_id}\n")
    return batch.error_file_id

def download_results(output_file_id, output_file_path):
    print(f"正在打印并下载Batch任务的请求成功结果...")
    content = client.files.content(output_file_id)
    # 打印部分内容以供测试
    # print(f"打印请求成功结果的前1000个字符内容: {content.text[:1000]}...\n")
    # 保存结果文件至本地
    content.write_to_file(output_file_path)
    # print(f"完整的输出结果已保存至本地输出文件result.jsonl\n")

def download_errors(error_file_id, error_file_path):
    print(f"正在打印并下载Batch任务的请求失败信息...")
    content = client.files.content(error_file_id)
    # 打印部分内容以供测试
    print(f"打印请求失败信息的前1000个字符内容: {content.text[:1000]}...\n")
    # 保存错误信息文件至本地
    content.write_to_file(error_file_path)
    print(f"完整的请求失败信息已保存至本地错误文件error.jsonl\n")

@script.command("do")
@click.option("--file_path", type=str)
def do_batch_job(file_path):
    input_file_path = file_path  # 可替换为您的输入文件路径
    output_file_path = file_path.replace(".jsonl", ".result.jsonl")  # 可替换为您的输出文件路径
    error_file_path = file_path.replace(".jsonl", ".error.jsonl")  # 可替换为您的错误文件路径
    try:
        input_file_id = upload_file(input_file_path)
        batch_id = create_batch_job(input_file_id)
        status = ""
        while status not in ["completed", "failed", "expired", "cancelled"]:
            status = check_job_status(batch_id)
            print(f"等待任务完成...")
            time.sleep(10)  # 等待10秒后再次查询状态
        if status == "failed":
            batch = client.batches.retrieve(batch_id)
            print(f"Batch任务失败。错误信息为:{batch.errors}\n")
            print(f"参见错误码文档: https://help.aliyun.com/zh/model-studio/developer-reference/error-code")
            return
        output_file_id = get_output_id(batch_id)
        if output_file_id:
            download_results(output_file_id, output_file_path)
        error_file_id = get_error_id(batch_id)
        if error_file_id:
            download_errors(error_file_id, error_file_path)
            print(f"参见错误码文档: https://help.aliyun.com/zh/model-studio/developer-reference/error-code")
    except Exception as e:
        print(f"An error occurred: {e}")
        print(f"参见错误码文档: https://help.aliyun.com/zh/model-studio/developer-reference/error-code")

def extract_json_from_response(ss):
    try:
        ss = eval(ss)
        return ss
    except:
        pass
    try:
        ss = json.loads(ss)
        return ss
    except:
        pass
    if ss.startswith("```json"):
        ss = ss[len("```json"):]
    if ss.endswith("```"):
        ss = ss[:-len("```")]
    if "```" in ss:
        ss = ss[:ss.index("```")]

    try:
        ss = json.loads(ss)
        return ss
    except:
        pass

    try:
        ss = eval(ss)
        return ss
    except:
        pass
    return None

@script.command("auto_merge")
@click.option("--extract_json", default=True)
def auto_merge(extract_json):
    path = tools.path_choose("./batch_jobs", "tasks.jsonl")
    base_task = os.path.basename(path).split(".tasks")[0]
    result_files = [i for i in os.listdir("./batch_jobs") if i.startswith(base_task) and ".result.jsonl" in i]
    # results
    cprint(f"found {len(result_files)} result files")
    tasks = tools.load_jsonl(path)
    results = []
    for result_file in result_files:
        result = tools.load_jsonl(os.path.join("./batch_jobs", result_file))
        results.extend(result)
    custom_id2result = {}
    error_counter = Counter()

    for i in results:
        custom_id = i['custom_id']
        try:
            # content = i['response']['choices'][0]['message']['content']
            raw_content = i['response']['body']['choices'][0]['message']['content']
        except:
            error_counter['get reponse error'] += 1
            import pdb;pdb.set_trace()
            continue

        if extract_json:
            content = extract_json_from_response(raw_content)
            if not content:
                error_counter['extract_json_error'] += 1
                continue
        custom_id2result[custom_id] = content

    ok_tasks = []
    for task in tasks:
        custom_id = tools.compute_md5_hash(task['prompt'])
        if custom_id not in custom_id2result:
            error_counter['result not found'] += 1
            continue
        task['result'] = custom_id2result[custom_id]
        ok_tasks.append(task)
    print("total tasks: ", len(tasks))
    print(error_counter)
    tools.save2jsonl(ok_tasks, path.replace(".tasks", ".task.done"))

@script.command("test")
def test():
    data = tools.load_jsonl("./batch_jobs/empathy_ctx_vs_result.3.result.jsonl.0328", max_size=100)
    for i in data:
        try:
            content = i['response']['body']['choices'][0]['message']['content']
        except:
            import pdb;pdb.set_trace()
            continue
        jsond = extract_json(content)
        if not jsond:
            cprint(content)
            input("=========check")

def gen_jobs_data(
    tasks,
    task_name,
    prompt_field="prompt",
    model_name="qwen-max-latest",
    system_prompt=None,
    temperature=0.7,
    max_tokens=4096,
    json_mode=False,
    save_base_dir="./batch_jobs",
):
    if not os.path.exists(save_base_dir):
        print(f"save_base_dir {save_base_dir} not exists, create it")
        os.makedirs(save_base_dir)

    jsonl_data = []
    data_ids = set()
    for i in tasks:
        if system_prompt and "system_prompt" not in i:
            i['system_prompt'] = system_prompt
        prompt = i[prompt_field]
        prompt_md5 = tools.compute_md5_hash(prompt)
        if prompt_md5 in data_ids:
            continue
        data_ids.add(prompt_md5)
        item = {
                "custom_id": prompt_md5,
                "method": "POST",
                "url": "/v1/chat/completions",
                "body": {
                    "model": model_name,
                    "messages": [
                        {"role": "user", "content": prompt},
                    ],
                },
                "temperature": temperature,
                "max_tokens": max_tokens,
            }
        if json_mode:
            item['response_format'] = {"type": "json_object"}

        if system_prompt:
            item['body']['messages'].insert(0, {"role": "system", "content": system_prompt})
        jsonl_data.append(item)

    max_records = 50000  # 每个文件最多5万条记录
    max_file_size = 500 * 1024 * 1024  # 每个文件最大500MB
    
    config = {"task_name": task_name, "model_name": model_name, "temperature": temperature, "max_tokens": max_tokens, "json_mode": json_mode, "system_prompt": system_prompt}
    tools.save2json(config, f"{save_base_dir}/{task_name}.config.json", time_str="%m%d")
    tools.save2jsonl(tasks, f"{save_base_dir}/{task_name}.tasks.jsonl", time_str="%m%d")
    
    file_index = 0
    start_idx = 0
    
    while start_idx < len(jsonl_data):
        batch_data = []
        current_size = 0
        
        for i in range(start_idx, min(start_idx + max_records, len(jsonl_data))):
            item = jsonl_data[i]
            item_size = len(json.dumps(item).encode('utf-8'))
            
            # 如果添加这条记录会超过文件大小限制，就停止添加
            if current_size + item_size > max_file_size and batch_data:
                break
                
            batch_data.append(item)
            current_size += item_size
        
        if batch_data:
            tools.save2jsonl(batch_data, f"{save_base_dir}/{task_name}.{file_index}.jsonl", time_str="%m%d")
            file_index += 1
            start_idx += len(batch_data)
        else:
            # 如果单条记录就超过了大小限制，强制拆分该记录（实际情况中可能需要特殊处理）
            print(f"警告：第{start_idx}条记录超过了500MB的大小限制")
            start_idx += 1

if __name__ == "__main__":
    script()
