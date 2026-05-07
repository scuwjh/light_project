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


import backoff
from pytools.tools import cprint, console
from pytools import tools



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


prod_urls = ['http://192.168.12.228:18001/v1']

@backoff.on_exception(backoff.expo, Exception, max_time=60, max_tries=5)
def req_vllm_api_pipeline(item, check_func, require_model_keywords="", system_prompt=""):
    base_url = random.choice(prod_urls)
    model_info = tools.vllm_model_info(base_url)
    if require_model_keywords:
        assert require_model_keywords in model_info, "model_info: {}".format(model_info)
    url = base_url + "/chat/completions"
    user_prompt = item['prompt']
    data = {
        "model": model_info,
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt.strip()}
        ],
    }
    try:
        res = requests.post(url, json=data, verify=False)
        val = res.json()['choices'][0]['message']['content']
    except Exception as e:
        raise e
    item['res'] = check_func(item, val)
    return item


def check_gender_func(item, raw_output):
    parase_res = tools.extract_json_from_response(raw_output)
    if not parase_res:
        raise Exception("response is not json format")
    input_texts = item['batch_texts']
    if len(parase_res) != len(input_texts):
        raise Exception("response length is not equal to input length")
    # skip check text, id is enough
    required_fields = ['id', 'text', 'is_error', 'reason']
    for i, text in enumerate(parase_res):
        for field in required_fields:
            if field not in text:
                raise Exception(f"field {field} is not in text {text}")
    return parase_res

# 自然分布数据找出性别错误case
@script.command("filter_gender_error")
@click.option("--debug", default=False, type=bool)
def filter_gender_error(debug):
    from template.logic import build_msc_prompt_for_gender, build_resp_prompt_for_gender, gender_error_prompt_template, gender_error_system_prompt
    path = "/tmp/interpret_normal.fpzy.jsonl.0424"
    data = tools.load_jsonl(path)
    batch_size = 5
    epoch = 3
    final_tasks = []
    for item in data:
        msc_prompt = build_msc_prompt_for_gender(item["msc_dict"])
        for i in range(epoch):
            outputs = item['output']
            random.shuffle(outputs)
            for i in range(0, len(outputs), batch_size):
                batch_outputs = outputs[i:i+batch_size]
                resp_prompt = build_resp_prompt_for_gender(batch_outputs)
                prompt = gender_error_prompt_template.format(context=msc_prompt, responses=resp_prompt)
                final_tasks.append(dict(prompt=prompt, batch_texts=batch_outputs, unique_label=item["unique_label"]))

    def warp_pipeline(item):
        return req_vllm_api_pipeline(item, check_gender_func, require_model_keywords="gender_error", system_prompt=gender_error_system_prompt)

    for k in random.choices(final_tasks, k=0 if not debug else 2):
        res = warp_pipeline(k)
        print(res)
        # check prompt and output
        import pdb;pdb.set_trace()

    # don't shuffle final_tasks
    tools.execute_tasks_concurrently_for_item(
        final_tasks,
        warp_pipeline,
        timeout=10,
        max_workers=10,
        append_path="tmp/gender_error_batch_group_detect.jsonl",
    )

if __name__ == "__main__":
    script()
