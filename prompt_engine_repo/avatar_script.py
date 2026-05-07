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


import requests
from tqdm import tqdm, trange


from template.avatar import convert_v0, merge_before_reading
from pytools.tools import cprint, console
from pytools import tools, psychic_tool, gpt_api_provider, gen_utils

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


# 原始的真人对话语料转化为QA语料
@script.command("convert_msgs2avatar")
@click.option("--task_type", default="reading")
def convert_msgs2avatar(task_type):
    # sft like data
    path = "release_data/strategy_sft.v1.jsonl"
    data = tools.load_jsonl(path)
    data = data[30000:]
    tasks = []
    for idx, i in enumerate(data):
        conv = i['conversation'][:random.randint(12, 15)]
        conv = [i for i in conv if not i['is_easy']]
        msc_prompt = psychic_tool.build_xml_prompt_by_msc_dict(conv, only_order=True)
        if task_type == "reading":
            prompt = convert_v0.format(msc_prompt=msc_prompt)
        else:
            task_type == "before_reading"
            prompt = merge_before_reading.format(msc_prompt=msc_prompt)

        tasks.append(dict(
            prompt=prompt,
            conv=conv,
            info=i['info'],
        ))
        if len(tasks) > 10000:
            break
    
    def do_func(item):
        time.sleep(random.randint(1, 3))

        res_from_qw_max = gpt_api_provider.request_qwen_max(item['prompt'], timeout=60, max_tokens=4096)
        res_from_qw_max = tools.extract_json_from_response(res_from_qw_max)

        res = []
        res.append(dict(source='qwen_max', raw_res=res_from_qw_max))
        item['result'] = res
        return item

    # do_func(tasks[0])
    cprint(f"total tasks: {len(tasks)}")
    import pdb;pdb.set_trace()
    save_path = "./tmp/avatar.converted_for_check.{}.jsonl".format(task_type)
    tools.execute_tasks_concurrently_for_item(tasks, do_func, max_workers=10, append_path=save_path)

# 对比蒸馏模型和原始大模型的效果
@script.command("diff_distiled_and_raw")
def diff_distiled_and_raw():
    raw_path = "./tmp/avatar.converted_for_check.jsonl.0709"
    data = tools.load_jsonl(raw_path)
    urls = tools.auto_find_depoly_urls("avatar_extract")
    for i in tqdm(data):
        prompt = i['prompt'] + "/no_think"
        for url in urls:
            try:
                res = gen_utils.req_vllm_api_pipeline(dict(prompt=prompt), urls=[url], check_func=None)
                resp, model_info = res['res'], res['model_info']
                resp_json = tools.extract_json_from_response(resp)
            except Exception as e:
                logging.error(f"error when request {url}, {e}")
                continue
            i['result'].append(dict(
                source=model_info,
                raw_res=resp_json,
            ))
    tools.save2jsonl(data, raw_path)
    

def build_qwen3_nothink_sharegpt(prompt, result, system=""):
    return dict(
        conversations=[
            {"from": "human", "value": prompt.strip() + " /no_think"},
            {"from": "gpt", "value": "<think>\n\n</think>\n\n" + result},
        ],
        system=system,
        tools=None,
    )

@script.command("format_qwen_result2lora_dataset")
def format_qwen_result2lora_dataset():
    path = "./tmp/avatar.converted.jsonl.0707"
    data = tools.load_jsonl(path)
    counter = Counter()
    sharegpt_dataset = []

    for i in data:
        res = i['result'][0]['raw_res']
        is_error = False
        if not res:
            counter['empty'] += 1
            continue
        for j in range(1, len(res)):
            if is_error:
                break
            if 'role' not in res[j]:
                is_error = True
                break
            if res[j]['role'] == res[j-1]['role']:
                is_error = True
                counter['role consecutive equal'] += 1
            if res[j]['role'].lower() not in ['user', 'advisor']:
                is_error = True
                counter['role value invalid'] += 1
        if is_error:
            counter['error'] += 1
            continue
        input_str = i['prompt']
        output_str = "```json\n" + json.dumps(res, indent=4) + "\n```"
        sharegpt_dataset.append(build_qwen3_nothink_sharegpt(input_str, output_str))

    tools.rich_print_counter(counter)
    tools.save2jsonl(sharegpt_dataset, "./data/corpus_extract.for_avatar.sharegpt.jsonl")
    

if __name__ == "__main__":
    script()
