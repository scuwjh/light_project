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

import torch
import requests
import pandas as pd
import numpy as np
from tqdm import tqdm, trange
from sentence_transformers import SentenceTransformer


from template import r1_order as prompt_template
from pytools.tools import cprint
from pytools import tools, psychic_tool, gpt_api_provider


def get_device_config():
    """
    根据环境变量获取设备配置
    环境变量 USE_CUDA=1 时使用 CUDA，否则使用 CPU
    """
    use_cuda = os.environ.get('USE_CUDA', '0') == '1'
    device = "cuda:0" if use_cuda and torch.cuda.is_available() else "cpu"
    return device

embed_model = None
corpus_data = None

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

@script.command("extract_qa")
@time_decorator
@click.option("--debug", default=True)
def extract_qa(debug):
    from pytools import corpus_star_cluster
    # 以用户问题驱动为主，提取顾问的回复逻辑
    # 对问题做个聚类
    order = tools.load_jsonl("../light-data/data/healux_order_msc.jsonl", max_size=None if not debug else 1000)
    order_id2attrs = json.load(open("../light-data/data/order_attrs.json", "r"))
    print("load data done")

    question2order = {}

    counter = collections.Counter()
    for item in tqdm(order):
        counter['total'] += 1
        order_id = item['order_id']

        if order_id2attrs[order_id]['ai'] == "True":
            continue

        # if order_id2attrs[order_id]['ticktime'] < 3:
        #     continue

        counter['try_find'] += 1
        msc = item['msc_dict']

        for idx, i in enumerate(msc):
            if not i['from_user']:
                continue
            if idx < 5:
                continue
            if tools.sentence_is_question(i['text']):
                question2order[i['text']] = item

    print("len(question2order): ", len(question2order))
    print(counter)
    all_questions = list(question2order.keys())
    cluster = corpus_star_cluster.Cluster("/data2/public/models/all-MiniLM-L6-v2/", limit=50000)
    texts = cluster.cluster(all_questions, threshold=0.9, min_community_size=2)
    final_text2order = {}

    for group in texts:
        ques_group = [all_questions[i] for i in group]
        # remain = min(len(ques_group) // 100, 1)
        remain = 1
        for i in range(remain):
            final_text2order[ques_group[i]] = question2order[ques_group[i]]

    tools.save2json(final_text2order, "./tmp/question2order.json")
    tools.save2json(list(final_text2order.keys()), "./tmp/question2order.json.keys")

@script.command("reply_strategy")
@time_decorator
def gen_reply_strategy():
    from pytools import gpt_api_provider
    
    final_text2order = tools.load_json("./tmp/question2order.json")

    tasks = []
    for text, order in final_text2order.items():
        msc_prompt = psychic_tool.build_xml_prompt_by_msc_dict(order['msc_dict'])
        prompt = prompt_template.analysis_user_quest.format(msc_prompt=msc_prompt, user_question=text)
        tasks.append(dict(prompt=prompt, order=order, question=text))

    # tasks = tasks[:2]
    print("len(tasks): ", len(tasks))
    input("check task")
    func = gpt_api_provider.request_qwen_max_json
    res = tools.execute_tasks_concurrently(tasks, 'prompt', func, result_key='res', max_workers=10)
    tools.save2jsonl(res, "./data/reply_strategy_qwmax.jsonl")


@script.command("build_summary_embeding")
def build_summary_embeding():
    base_curpos = "../light-data/data/corpus_summary.jsonl"
    device = get_device_config()
    embed_model = SentenceTransformer("/data2/public/models/all-MiniLM-L6-v2/", device=device)
    data = tools.load_jsonl(base_curpos)
    data = [
        i
        for i in data
        if i.get("summary", {})
        and len(i["summary"]["level_summary"]["overall_detail_summary"]) > 100
    ]

    final_data = []
    for k in data:
        msc_dict = k['order_msc']
        advisor_easy_num = sum(1 for k in msc_dict if k['is_easy'] and not k['from_user'])
        if advisor_easy_num > 3:
            final_data.append(k)

    data = final_data
    cprint("after filter: ", len(data))
    input("check data")
    texts = [i['summary']['level_summary']['overall_detail_summary'] for i in data]
    texts_embedding = embed_model.encode(texts)
    for i in range(len(texts)):
        data[i]['embedding'] = texts_embedding[i].tolist()  # 将NumPy数组转换为Python列表

    tools.save2jsonl(data, "./tmp/corpus_summary_with_embedding.jsonl")


def retrieve_similar_orders(summary, top_k=10):
    """
    根据输入的summary检索相似的订单
    Args:
        summary: 输入的summary文本
        top_k: 返回最相似的top_k个订单
    Returns:
        list: 包含top_k个最相似订单的列表
    """
    global embed_model
    global corpus_data
    if not embed_model:
        device = get_device_config()
        embed_model = SentenceTransformer("/data2/public/models/all-MiniLM-L6-v2/", device=device)
    if not corpus_data:
        corpus_data = tools.load_jsonl("./tmp/easy_retrieve_chunk.jsonl")

    corpus_embeddings = np.array([item["embedding"] for item in corpus_data])

    # 计算输入summary的embedding
    query_embedding = embed_model.encode(summary)

    # 计算余弦相似度
    similarities = np.dot(corpus_embeddings, query_embedding) / (
        np.linalg.norm(corpus_embeddings, axis=1) * np.linalg.norm(query_embedding)
    )

    # 获取top_k个最相似的索引
    top_indices = np.argsort(similarities)[-top_k:][::-1]

    # 返回相似订单及其相似度
    similar_orders = []
    for idx in top_indices:
        order_info = {"order": corpus_data[idx], "similarity": float(similarities[idx])}
        similar_orders.append(order_info)

    return similar_orders

@script.command("test_retrieval")
@time_decorator
def test_retrieval():
    """测试检索功能"""

    global embed_model
    global corpus_data
    if not embed_model:
        device = get_device_config()
        embed_model = SentenceTransformer("/data2/public/models/all-MiniLM-L6-v2/", device=device)

    if not corpus_data:
        corpus_data = tools.load_jsonl("./tmp/easy_retrieve_chunk.jsonl")

    while True:
        try:
            text = input("输入text: ".encode('utf-8').decode(sys.stdin.encoding))
        except UnicodeError:
            text = input("Enter text: ")
        similar_orders = retrieve_similar_orders(text, top_k=10)
        print("\n相似订单:")
        for rank, order_info in enumerate(similar_orders, 1):
            similarity = order_info["similarity"]
            order = order_info["order"]
            print(f"\nRank {rank} (相似度: {similarity:.3f}):")
            print(f"Text: {order['fold_text']}")
            reply = psychic_tool.build_msc_prompt(order['ctx_chunk'], msc_type='dict', msg_key='text')
            print(f"Reply: \n{reply}")
            print("-" * 50)
        input("check")


@script.command("build_easy_retrieve")
def build_easy_retrieve():
    order_id2summary = {}
    base_curpos = "../light-data/data/corpus_summary.jsonl"
    data = tools.load_jsonl(base_curpos)
    for i in data:
        order_id2summary[i['order_id']] = i['summary']['level_summary']['overall_detail_summary']

    better_corpus = tools.load_jsonl("/data/shi/repos/light-easy/data/better_easy_orders.jsonl")
    counter = collections.Counter()
    final_res = []
    for i in better_corpus:
        order_id = i['order_id']
        if order_id not in order_id2summary:
            counter['not found summary'] += 1
            continue
        summary = order_id2summary[order_id]
        i['summary'] = summary
        if not summary:
            counter['summary empty'] += 1
            continue
        final_res.append(i)

    final_chunk = []
    for k in final_res:
        msc = k['easy_msgs']
        start, end = 0, 0

        for j in range(len(msc)):
            if msc[j]['from_user']:
                if not start:
                    start = j
                    end = j
                else:
                    end = j
            else:
                if start and end:
                    fold_text = " ".join([i['text'] for i in msc[start:end+1]])
                    ctxs = msc[max(0, start-3):end+4]
                    final_chunk.append(dict(
                        fold_text=fold_text,
                        ctx_chunk=ctxs,
                        order_id=k['order_id'],
                        order_desc=k['summary'],
                    ))
                    start, end = 0, 0


    global embed_model
    if not embed_model:
        device = get_device_config()
        embed_model = SentenceTransformer("/data2/public/models/all-MiniLM-L6-v2/", device=device)

    texts = [i['fold_text'] for i in final_chunk]
    texts_embedding = embed_model.encode(texts)
    for i in range(len(texts)):
        final_chunk[i]['embedding'] = texts_embedding[i].tolist()

    print(counter)
    tools.save2jsonl(final_chunk, "./tmp/easy_retrieve_chunk.jsonl")


@script.command("extract_testcase")
def r1_reply():
    path = "./test_case"
    txt_file = os.listdir(path)
    mscs = []
    for f in txt_file:
        content = open(os.path.join(path, f)).read()
        msc = []
        for i in content.split("\n"):
            if "role" not in i:
                continue

            pattern = r'<message index="\d+" role="(?P<role>[^"]+)" is_easy="(?P<is_easy>[^"]+)">(?P<text>.*?)</message>'
            match = re.search(pattern, i)
            if match:
                role = match.group("role")
                is_easy = match.group("is_easy")
                text = match.group("text")
                msc.append(dict(from_user=True if role == "User" else False, text=text, is_easy=eval(is_easy)))

        mscs.append(dict(msc_dict=msc, file_name=f))

    tools.save2jsonl(mscs, "./tmp/test_case.jsonl")


def reply_easy_end2end(msc_dict):
    last_user_msg = ""
    for k in msc_dict[::-1]:
        if k['from_user']:
            last_user_msg = k['text']
            break
    references = retrieve_similar_orders(last_user_msg, top_k=8)
    reference_prompt = ""
    for idx, k in enumerate(references):
        msc_prompt = psychic_tool.build_xml_prompt_by_msc_dict(k['order']['ctx_chunk'])
        reference_prompt += f"<reference {idx}>\n{msc_prompt}\n</reference {idx}>\n"
    
    order_msc_prompt = psychic_tool.build_xml_prompt_by_msc_dict(msc_dict)
    content_prompt = prompt_template.msc_prompt_with_reference.format(reference=reference_prompt, msc_prompt=order_msc_prompt)
    final_prompt = prompt_template.easy_reply_with_reference.format(content=content_prompt)
    r1_reply, r1_think = gpt_api_provider.request_qwen_r1(final_prompt, timeout=120)
    think_prompt = prompt_template.easy_reply_with_r1_think.format(content=content_prompt, think=r1_think)
    qwen_max_reply = gpt_api_provider.request_qwen_max(think_prompt, timeout=30)
    return r1_reply, qwen_max_reply, r1_think


def reply_easy_think_and_reply(msc_dict):

    order_msc_prompt = psychic_tool.build_xml_prompt_by_msc_dict(msc_dict)
    date = tools.now_date()

    # think 
    final_prompt = prompt_template.think_reply_strategy_v2.format(msc_prompt=order_msc_prompt, date=date)
    think_strategy, think_reason = gpt_api_provider.request_qwq(final_prompt, timeout=300)

    # reply
    advisor_name = "Advisor"
    reply_prompt = prompt_template.reply_by_think_strategy.format(msc_prompt=order_msc_prompt, reply_strategy=think_strategy, advisor_name=advisor_name, date=date)
    reply = gpt_api_provider.request_qwen_max(reply_prompt, timeout=300, temperature=0.8)

    return reply, think_strategy, think_reason


@script.command("imiate_easy_end2end")
@click.option("--debug", default=True)
def imiate_easy_end2end(debug):
    if debug:
        logging.info("DEBUG MODE")

    # test_case = tools.load_jsonl("./data/random_test_case.jsonl.0312")
    test_case = tools.load_jsonl("./data/test_case_new.jsonl")
    if debug:
        case = [i for i in test_case if "me" in str(i['msc_dict'])]
        print("筛选之后剩余case: ", len(case))
        res = reply_easy_think_and_reply(random.choice(case)['msc_dict'])
        tools.save2json(res, "/tmp/debug_output.json")
        return
    res = tools.execute_tasks_concurrently(test_case, 'msc_dict', reply_easy_think_and_reply, result_key='res', max_workers=10, timeout=300)
    tools.save2jsonl(res, "./run_case/imiate_easy_reply_qwq_qwen_max.jsonl", add_timestamp=True)
    return

@script.command("imiate_r1")
def imiate_r1():
    test_case = tools.load_jsonl("./data/test_case_new.jsonl")
    tasks = []
    for idx, i in enumerate(test_case):
        last_user_msg = ""
        for k in i['msc_dict'][::-1]:
            if k['from_user']:
                last_user_msg = k['text']
                break

        references = retrieve_similar_orders(last_user_msg, top_k=5)
        reference_prompt = ""
        for idx, k in enumerate(references):
            msc_prompt = psychic_tool.build_xml_prompt_by_msc_dict(k['order']['ctx_chunk'])
            reference_prompt += f"<reference {idx}>\n{msc_prompt}\n</reference {idx}>\n"
        
        order_msc_prompt = psychic_tool.build_xml_prompt_by_msc_dict(i['msc_dict'])
        content_prompt = prompt_template.msc_prompt_with_reference.format(reference=reference_prompt, msc_prompt=order_msc_prompt)

        final_prompt = prompt_template.easy_reply_with_reference.format(content=content_prompt)
        # with open(f"./tmp/{idx}.txt", "w") as f:
        #     f.write(final_prompt)

        tasks.append(dict(
            msc_dict=i['msc_dict'],
            prompt=final_prompt,
            reference_prompt=reference_prompt,
            idx=idx,
        ))

    func = gpt_api_provider.request_qwen_r1
    # tasks = tasks[:3]
    res = tools.execute_tasks_concurrently(tasks, 'prompt', func, result_key='res', max_workers=10, timeout=120)

    for _, i in enumerate(res):
        idx = i['idx']
        reference_prompt = i['reference_prompt']
        order_msc_prompt = psychic_tool.build_xml_prompt_by_msc_dict(i['msc_dict'])
        content_prompt = prompt_template.msc_prompt_with_reference.format(reference=reference_prompt, msc_prompt=order_msc_prompt)
        think_prompt = prompt_template.easy_reply_with_r1_think.format(content=content_prompt, think=i['res'][-1])
        i['think_prompt'] = think_prompt

    func = gpt_api_provider.request_qwen_max
    think_res = tools.execute_tasks_concurrently(res, 'think_prompt', func, result_key='res_think', max_workers=10, timeout=120)

    tools.save2jsonl(think_res, "./run_case/imiate_easy_reply_r1_and_qwen_max.jsonl", add_timestamp=True)


@script.command("merge_result")
def merge_result():
    files = os.listdir("./run_case")
    msc_dict_idx = []
    idx2result = collections.defaultdict(list)
    idx2msc_dict = {}
    files = [os.path.join("./run_case", k) for k in files]
    files += ["./data/random_test_case.jsonl.0312"]

    for f in files:
        if "jsonl" not in f:
            continue
        source = f.split("reply_")[1] if "reply_" in f else f
        data = tools.load_jsonl(f)
        for item in data:
            msc = item["msc_dict"]
            if str(msc) in msc_dict_idx:
                idx = msc_dict_idx.index(str(msc))
            else:
                msc_dict_idx.append(str(msc))
                idx = len(msc_dict_idx) - 1

            res = item['res']
            if not res:
                continue

            reply_by_chat_model = ""
            if len(res) ==3:
                reply, reply_by_chat_model, thought = res[0], res[1], res[2]
            elif len(res) == 2:
                reply, thought = res[0], res[1]
            else:
                reply, thought = res, ""

            idx2result[idx].append(dict(reply=reply, thought=thought, source=source, reply_by_chat_model=reply_by_chat_model))
            if idx in idx2msc_dict:
                if not idx2msc_dict[idx] == item['msc_dict']:
                    logging.error("idx: %s msc dict not equal", idx)
            else:
                idx2msc_dict[idx] = item['msc_dict']

    data = []
    for idx, msc in idx2msc_dict.items():
        res = sorted(idx2result[idx], key=lambda x: -int(x['source'].split(".")[-1]))
        data.append(dict(idx=idx, msc=msc, res=res))

    tools.save2jsonl(data, "./data/merge_result.jsonl")


def split_by_user_chunk(msc_dict):
    ctx = []
    prev = None
    for idx, k in enumerate(msc_dict):
        if not k['is_easy']:
            ctx.append(k)
        else:
            if prev and k['from_user'] != prev['from_user'] and prev['from_user'] == True:
                break
            else:
                ctx.append(k)
            prev = k

    next_reply = msc_dict[len(ctx):]
    return ctx, psychic_tool.build_msc_prompt(next_reply, msc_type='dict', msg_key='text')

@script.command("add_test_case")
def add_test_case():
    from t import filter_order_ids_0312
    path = "../light-data/data/healux_order_msc.jsonl"
    data = tools.load_jsonl(path)
    append_data = []
    for i in data:
        order_id = i['order_id']
        if order_id not in filter_order_ids_0312:
            continue
        ctx, next_reply = split_by_user_chunk(i['msc_dict'])
        if not ctx or not next_reply:
            continue
        append_data.append(dict(order_id=order_id, msc_dict=ctx, res=[next_reply]))
    
    append_data = random.choices(append_data, k=30)
    tools.save2jsonl(append_data, "./data/random_test_case.jsonl", time_str="%m%d")


def extract_reply(text):
    res = []
    for texts in text.split("\n"):
        if texts.strip().startswith("-"):
            res.append(texts.strip().strip("- "))
        else:
            if len(texts.strip()) > 10:
                logging.warning("found not safe reply: %s, full_text: %s", texts.strip(), text)
    return res

@script.command("test")
def test():
    data = tools.load_jsonl(tools.path_choose("./run_case", "qwq_qwen"))
    for i in data:
        if not i['res']:
            continue
        resp = i['res'][0]
        extract_reply(resp)


if __name__ == "__main__":
    script()
