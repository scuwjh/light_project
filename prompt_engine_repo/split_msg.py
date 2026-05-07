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


from pytools.cli import script, make_sync
from pytools.tools import cprint, console
from pytools import tools, psychic_tool


template = """
角色:
你是一位专业的AI文本重构专家, 擅长将复杂的长文本, 转化为一系列语法完整、节奏自然的聊天式短句。

核心使命:
你的任务是将一段长的顾问回复，切分为一个句子列表。重构时必须同时满足以下两个核心要求：

1. 语法完整性 (最高优先级): 每个切分后的句子都必须是一个语法上完整、可以独立存在的思想单元。严禁产生任何不完整的碎句或依赖子句（例如 "because he is tired" 或 "when she arrives" 这样的句子不能单独存在）。
2. 理想长度目标: 句子的理想长度目标是 10 到 30 个单词。这是一个强烈的指导方针，而不是一个绝对的硬性规定。

执行原则:
1. 完整性优先于长度: 为了保证句子的语法完整和阅读流畅, 允许最终的句子长度在理想范围（10-30个单词）之外有少量浮动。一个9个单词的完整句子, 远比一个15个单词的碎句要好。
2. 智能断句: 在组合单词时，主动寻找最符合逻辑和语法的断句点，而不是机械地在达到字数上限时“一刀切”。
3. 处理结尾碎句 (强制规则): 如果原文的末尾部分在切分后, 形成了一个过短且不完整的碎句（少于10个单词），必须将其与前一个句子合并。即使这会导致前一个句子超过30个单词，也要优先保证句子的完整性。
4. 不得额外添加内容：为了保证句子流畅，可以调整个别单词，但是不能主动添加额外内容。


输出格式:
请严格按照以下JSON格式输出，不要包含任何额外的解释或文本。
```json
[
  {{
    "sentence": "切分后的句1"
  }},
  {{
    "sentence": "切分后的句2"
  }},
  ...
]
```

现在需要切分的句子为:
{sentence}
"""

@script.command("export_es_api_data")
def export_es_api_data():
    es_order_ids = tools.load_json('./data/es_order_ids.json')

    all_candidates = []
    for order_id in tqdm(es_order_ids):
        logs = fetch_all_by_order_id_from_227_mongo(order_id)
        es_logs = [i for i in logs if i['service'] in ['es_chat_api', 'chat_api']]
        for i in es_logs:
            msgs = i['response']['msgs']
            texts = [i['text'] for i in msgs]
            all_candidates.extend(texts)

    all_candidates.sort(key=lambda x: len(x), reverse=True)
    tools.save2jsonl(all_candidates, "/tmp/robot_candidates.jsonl")

def split_msg_by_func(sentence, model='gpt-oss-20b-fast'):
    from openai import OpenAI
    begin_time = time.time()
    client = OpenAI(
        api_key=os.getenv("LIGHT_ALG_TOKEN"),
        base_url="http://150.136.111.38:8034/v1/",
    )
    response = client.chat.completions.create(
        model=model,
        messages=[{"role": "user", "content": template.format(sentence=sentence)}],
        temperature=1,
        n=1,
    )
    cost = round(time.time() - begin_time, 1)
    content = response.choices[0].message.content
    logging.info("gpt_api cost: %s s, usage: %s", cost, response.usage)
    val = tools.extract_json_from_response(content)
    if not val:
        raise ValueError(f"extract_json_from_response failed: {content}")
    sentences = [i['sentence'] for i in val]
    return sentences

@script.command("main")
def split_msg():
    all_candidates = tools.load_jsonl("/tmp/robot_candidates.jsonl")

    all_candidates = [i for i in all_candidates if len(i.split()) > 15]
    candidates = random.choices(all_candidates, k=20)
    res = []
    for i in tqdm(candidates):
        splited_msgs_by_code = psychic_tool.split_sentence(i)
        splite_msg_by_func = split_msg_by_func(i, model='gpt-oss-20b-fast')
        splite_msg_by_func_qwen = split_msg_by_func(i, model='qwen3-32b-fast')
        res.append(dict(
            origin=i,
            split_by_code=splited_msgs_by_code,
            split_by_llm_gpt_oss=splite_msg_by_func,
            split_by_llm_qwen=splite_msg_by_func_qwen,
        ))
    tools.save2jsonl(res, "./tmp/split_msg_res.jsonl", time_str="%m%d")

api_url_227 = 'http://192.168.12.227:3000/data'
def fetch_all_by_order_id_from_227_mongo(order_id: str):

    try:
        url = f"{api_url_227}?order_id={order_id}" 
        response = requests.get(url)
        response.raise_for_status()
        return response.json()['data']

    except requests.exceptions.RequestException as e:
        print(f"Error fetching data for order_id {order_id}: {str(e)}")
        return None

if __name__ == "__main__":
    script()
