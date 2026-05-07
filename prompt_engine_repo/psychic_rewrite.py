import re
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
import pandas as pd
from tqdm import tqdm


from template import rewrite_ai as prompt_template
from template import easy_suggest as easy_suggest_template
from pytools.tools import cprint
from pytools import tools, psychic_tool



@click.group()
def script():
    pass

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
                tools.send_fs_notify(msg=msg, title="notify")
        except Exception as e:
            logging.exception(e)
        return result
    return wrapper

def make_sync(func):
    @functools.wraps(func)
    def wrapper(*args, **kwargs):
        return asyncio.run(func(*args, **kwargs))

    return wrapper

def has_unicode(text):
    # 匹配任何Unicode字符和中文字符
    pattern = re.compile(r'\\u[0-9a-fA-F]{4}|[\u4e00-\u9fff]')
    return bool(pattern.search(text))

@script.command("analysis")
@click.option("--debug", default=True)
def analysis(debug):
    data = tools.load_jsonl("tmp/easy_output.jsonl", max_size=10000 if debug else None)[10000:]
    final_data = []
    long_sentence = []
    raw_rsp = []
    for item in data:
        dev_words = ['wzl', 'test', 'dev', 'asd', '18', 'nihao']
        if len(item['msc']) <= 10:
            continue
        all_content = [str(i[1]) for i in item['msc'] if not i[0]]
        if all(len(i.split()) < 3 for i in all_content):
            continue
        if any(word in "".join(all_content) for word in dev_words):
            continue
        if has_unicode(item['resp'][0]) or has_unicode("\n".join(all_content)):
            continue
        raw_rsp.append(item['resp'][0])
        final_data.append(dict(msc=item['msc'], resp=item['resp']))
        for i in all_content:
            if len(i.split(" ")) > 20 and "?" not in i:
                long_sentence.append(i)

    tools.save2jsonl(final_data, "tmp/easy_output_final.jsonl")
    tools.save2jsonl(list(set(long_sentence)), "tmp/long_sentence.txt")
    tools.save2jsonl(list(set(raw_rsp)), "tmp/raw_rsp.txt")

@script.command("rewrite")
def rewrite():
    texts = open("tmp/raw_rsp.txt", "r").readlines()
    for txt in texts:
        txt = txt.strip("\"")
        print(txt)
        print("==="*10)
        prompt = prompt_template.rewrite_ai_to_human.format(raw=txt)
        res = tools.request_deepseek(prompt, temperature=1)
        print(res)
        res2 = tools._request_gptapi(prompt, temperature=1)
        print(res2)
        input("check")
        print("==="*10)

@script.command("diff")
@click.option("--num", default=2)
def diff(num):
    data = tools.load_jsonl("tmp/easy_output_final.jsonl")
    data = random.sample(data, num)
    final_data = []
    for item in tqdm(data):
        msc_prompt = psychic_tool.build_msc_prompt(item['msc'])
        new_prompt = easy_suggest_template.engage_prompt_template.format(msc_prompt=msc_prompt)
        old_prompt = easy_suggest_template.old_engage_prompt_template.format(msc_prompt=msc_prompt)
        res = []
        res.append(dict(channel='4o-mini', output=tools._request_gptapi(old_prompt), desc='old prompt'))
        res.append(dict(channel='4o-mini', output=tools.request_4omini_json(new_prompt), desc='new prompt'))
        res.append(dict(channel='deepseek', output=tools.request_deepseek_json(new_prompt), desc='new prompt'))
        final_data.append(dict(msc=item['msc'], res=res))
    tools.save2jsonl(final_data, "tmp/diff.jsonl")


if __name__ == "__main__":
    script()