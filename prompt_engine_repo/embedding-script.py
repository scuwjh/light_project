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
from sentence_transformers import SentenceTransformer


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

def get_detailed_instruct(task_description: str, query: str) -> str:
    return f'Instruct: {task_description}\nQuery: {query}'

def cal_task_similarity(query: str, documents: list[str]) -> float:
    task = 'Given a web search query, retrieve relevant passages that answer the query'
    queries = [
        get_detailed_instruct(task, query),
    ]
    input_texts = queries + documents

    model = SentenceTransformer('/data2/public/models/multilingual-e5-large-instruct', device="cuda:0")

    embeddings = model.encode(
        input_texts,
        convert_to_tensor=True,
        normalize_embeddings=True,
        device="cuda:0",
        batch_size=256,
    )
    scores = (embeddings[:1] @ embeddings[1:].T) * 100
    return scores.tolist()[0]

def make_sync(func):
    @functools.wraps(func)
    def wrapper(*args, **kwargs):
        return asyncio.run(func(*args, **kwargs))
    return wrapper

def build_prompt(msc_dict: list[dict], only_user=False, only_advisor=False) -> str:
    prompt = ""
    for i in msc_dict:
        if only_user and not i['from_user']:
            continue
        if only_advisor and i['from_user']:
            continue
        role = "User: " if i['from_user'] else "Advisor: "
        prompt += f"{role}{i['text']}\n"
    return prompt.strip()

@script.command("search_order")
@click.option("--max_num", default=0)
def search_order(max_num: int):
    healux_orders = tools.load_jsonl("../light-data/data/healux_order_msc.jsonl")
    target_orders = []
    target_order_ids = []
    for item in healux_orders:
        if len(item['msc_dict']) < 5:
            continue
        msc_prompt = build_prompt(item['msc_dict'])
        target_orders.append(msc_prompt)
        target_order_ids.append(item['order_id'])
        if max_num and len(target_orders) > max_num:
            break

    query = "User expressed sad emotions and advisor used empathetic language to comfort them"
    scores = cal_task_similarity(query, target_orders)
    K = 1000
    top_k_indices = sorted(range(len(scores)), key=lambda i: scores[i], reverse=True)[:K]

    top_k_order_ids = [target_order_ids[i] for i in top_k_indices]
    res = []
    for i, order_id in enumerate(top_k_order_ids):
        res.append({
            "order_id": order_id,
            "score": scores[top_k_indices[i]],
        })
    tools.save2jsonl(res, "./tmp/top_k_order_ids.jsonl")


if __name__ == "__main__":
    script()
