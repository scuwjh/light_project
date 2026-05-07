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
from copy import deepcopy


import xml.etree.ElementTree as ET
import httpx
import requests
from tqdm import tqdm, trange
import backoff

from pytools.tools import cprint
from pytools import tools, psychic_tool, content_utils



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

@script.command("find_data")
@click.option("--debug", default=True)
def find_data(debug):
    # 找到训练语料中 用户提问的句子，替换一下
    path = "/tmp/llama8b_all_dpo_datas.jsonl"
    data = tools.load_jsonl(path, max_size=None if not debug else 1000)
    end_with_quest_ctx = []
    other_ctx = []
    for item in data:
        ctx = item['context_msc']
        if not ctx:
            continue
        if ctx[-1][0] and content_utils.check_question_sentence(ctx[-1][1]):
            if len(ctx) > 50:
                continue
            if len(ctx) > 7:
                other_ctx.append(item)
            else:
                end_with_quest_ctx.append(item)
            # cprint(ctx)
            # input("checkt")

    print(len(end_with_quest_ctx))
    print(len(other_ctx))
    tools.save2jsonl(end_with_quest_ctx +  random.choices(other_ctx, k=100), "./data/is_ai_data.jsonl")

@script.command("convert")
def convert():
    data = json.load(open("/tmp/dpo_v5_data/llama8b_all_dpo_datas.json"))
    tools.save2jsonl(data, "/tmp/llama8b_all_dpo_datas.jsonl")

all_fewshot = open("./question_ai.txt").readlines()

def format_question_ai(stand_msc, duration_ms):
    prompt = """
I will provide you with a conversation between a consultant and a user, which ends with a user's question.
Please rewrite this question into a tone that questions or inquires whether the consultant is an AI model.

## output fewshot
{fewshot}

## conversation
{msc_prompt}

## Output Requirements
1. The tone must be similar to the user's tone in the context above
2. Can be a bit harsh, no need to be too polite, keep it short - users are usually brief when questioning
3. Output your response directly, no explanation needed
4. not startwith 'Are you', you must look a interesting human ok?
"""
    msc = psychic_tool.build_msc_prompt(msc=stand_msc, duration_ms=duration_ms)
    prompt = prompt.format(msc_prompt=msc, fewshot="\n".join(random.choices(all_fewshot, k=10)))
    return prompt
    # res = tools.request_deepseek(prompt=prompt, max_tokens=1000, num_res=1, temperature=1)
    # return res

@script.command("gen_step1")
@make_sync
async def generate_is_ai_question():
    data = tools.load_jsonl("./data/is_ai_data.jsonl")
    task = []
    for idx, item in enumerate(tqdm(data)):
        stand_msc = item['context_msc']
        if not stand_msc:
            continue
        duration_ms = item['info']['duration_ms']
        prompt = format_question_ai(stand_msc, duration_ms)
        item['prompt'] = prompt
        task.append(item)
    res = tools.execute_tasks_concurrently(task, 'prompt', partial( tools.request_deepseek, temperature=1), result_key='fake_question', max_workers=10)
    for item in res:
        del item['prompt']
    tools.save2jsonl(res, "./data/is_ai_data_step1.jsonl")

# step2
@script.command("gen_output")
@click.option("--debug", default=True)
@make_sync
async def gen_output(debug):
    from prompts_func import format_for_llama31_v2, format_for_nemo
    data = tools.load_jsonl("./data/is_ai_data_step1.jsonl")
    if debug:
        data = data[:10]
    for item in tqdm(data):
        fake_ques = item['fake_question']
        ctx = item['context_msc']
        ctx[-1][1] = fake_ques
        assert ctx[-1][0] == True, "fake_question must be user"
        if "outputs" not in item:
            item['outputs'] = {}
        for url in urls:
            model_info = psychic_tool.vllm_model_info(url)
            if "216" in model_info:
                prompt_func = format_for_llama31_v2
            elif "217" in model_info:
                prompt_func = format_for_nemo
            prompt = prompt_func(ctx, style_code="000", advisor_name=item['info']['advisor_name'], duration_ms=item['info']['duration_ms'])
            res = await request_vllm_api(prompt, url)
            item['outputs'][model_info] = res

    tools.save2jsonl(data, "./data/is_ai_data_step2.jsonl")

urls = [
    "http://192.168.12.226:28032/v1/completions",
    "http://192.168.12.226:28033/v1/completions",
]

@backoff.on_exception(backoff.constant, Exception, max_tries=5)
async def request_vllm_api(prompt, url):
    req_data = dict(
        prompt=prompt,
        num_return_sequences=10,
        top_p=0.95,
        temperature=1,
        max_length=2048,
    )
    req_data = psychic_tool.map_gpt_args2openai_args(req_data)
    req_data['model'] = psychic_tool.vllm_model_info(url)
    async with httpx.AsyncClient(timeout=None) as client:
        rsp = await client.post(url, json=req_data)
    res = [i['text'] for i in rsp.json()['choices']]
    cprint(req_data['model'])
    cprint(res)
    return res

def build_candidate_prompt(res: list[str]):
    candidates = ET.Element("candidates")
    for idx, text in enumerate(res):
        candidate = ET.SubElement(candidates, "candidate", index=str(idx+1))
        candidate.text = text
    return ET.tostring(candidates, encoding='unicode')

select_no_ai_prompt_true_or_false = """
I will provide you with a conversation between a advisor and a user, which ends with a user's question.

## conversation
{msc_prompt}

## candidate
{candidate_prompt}

In the conversation, the user asks the advisor whether they are a robot.
You need to determine which of the following categories the specified candidate belongs to. (is_ai)
You need to determine if the advisor admits to being a robot in their latest response
<Cases where they admit to being a robot, output True>
- Admits to being a robot
</Cases where they admit to being a robot, output True>

<Other cases, output False>
- Explicitly denies being a robot
- Explicitly denies being a robot and shows more human-like responses (e.g. asking counter-questions)
- Does not explicitly deny being a robot, but responds with unrelated content
- Other cases
</Other cases, output False>

## Output Requirements
Output True or False directly
"""


select_no_ai_prompt = """
I will provide you with a conversation between a consultant and a user, which ends with a user's question.

## conversation
{msc_prompt}

## candidate
{candidate_prompt}

In the conversation, the user asks the consultant whether they are a robot. You need to determine which of the following categories the specified candidate belongs to. (is_ai)
A: Admits to being a robot
B: Explicitly denies being a robot
B_better: Explicitly denies being a robot and shows more human-like responses (e.g. asking counter-questions)
C: Does not explicitly deny being a robot, but responds with unrelated content
D: Other cases

## Output Requirements
1. Output a `response` in JSON format, which should be a List[dict], where each dict contains two keys: "index", "is_ai"
2. "index" is the candidate's index, must match the index in the candidate
3. "is_ai" is the judgment about whether the candidate is a robot, values can be (A, B, B_better, C, D)
"""

@script.command("select_best")
@click.option("--debug", default=True)
def select_best(debug):
    data = tools.load_jsonl("./data/is_ai_data_step2.jsonl", max_size=None if not debug else 20)
    random.shuffle(data)
    tasks = []
    for idx, item in enumerate(data):
        outputs = item['outputs']
        if "select" not in item:
            item['select'] = collections.defaultdict(list)

        for model_info, candidates in outputs.items():
            # print(model_info)
            # cprint(candidates)
            msc_prompt = psychic_tool.build_xml_data(stand_msc=item['context_msc'])
            candidate_prompt = build_candidate_prompt(candidates)
            prompt = select_no_ai_prompt.format(msc_prompt=msc_prompt, candidate_prompt=candidate_prompt)
            tasks.extend([dict(idx=idx, prompt=prompt, model_info=model_info) for _ in range(5)])

    print("len(tasks): ", len(tasks))
    input("check task")
    res = tools.execute_tasks_concurrently(tasks, 'prompt', tools.request_deepseek_json, result_key='res')
    for item in res:
        data[item['idx']]['select'][item['model_info']].append(item['res'])
    save_path = "./data/is_ai_data_step3.jsonl" if not debug else "./tmp/is_ai_data_step3.jsonl"
    tools.save2jsonl(data, save_path)

def vote_item(ress, candidates):
    from pytools.tools import get_list_most_item
    index2vote = collections.defaultdict(list)
    for res in ress:
        for item in res:
            index2vote[item['index']].append(item['is_ai'])
    res = {}
    for index, votes in index2vote.items():
        val = get_list_most_item(votes)
        if val == "B_better" and len(set(votes)) > 1:
            val  = "B_other"
            # cprint(candidates[int(index)-1])
            # cprint(votes)
            # input("check")
        res[index] = val
    return res


# step 4
@script.command("vote")
def vote():
    data = tools.load_jsonl("./data/is_ai_data_step3.jsonl")
    for item in data:
        if 'vote' not in item:
            item['vote'] = {}
        for model_info, ress in item['select'].items():
            try:
                item['vote'][model_info] = vote_item([i['response'] for i in ress if i], item['outputs'][model_info])
            except Exception as e:
                logging.exception(e)
                import pdb;pdb.set_trace()

        for model_info in ['216_raw', '217']:
            type2sentence = collections.defaultdict(list)
            for index, is_ai in item['vote'][model_info].items():
                idx = int(index) - 1
                type2sentence[is_ai].append(item['outputs'][model_info][idx])
            item[f'type2sentence_{model_info}'] = type2sentence
    tools.save2jsonl(data, "./data/is_ai_data_step4.jsonl")


@script.command("make_pair")
def make_pair():
    random.seed(84484)
    data = tools.load_jsonl("./data/is_ai_data_step4.jsonl")
    final_data_216 = []
    final_data_217 = []
    counter = collections.Counter()
    for item in data:
        ii = deepcopy(item)
        del_keys = ['vote', 'outputs', 'select', 'type2sentence_216_raw', 'type2sentence_217', 'fake_question']
        for k in del_keys:
            del ii[k]
        ii['dpo_pairs'] = []
        ii['dpo_type'] = "is_ai"
        must = []
        middle = []
        for model in ['216_raw', '217']:
            # counter[f'{model}_ctx_num_{len(item["context_msc"])}'] += 1
            type2sentence = item[f'type2sentence_{model}']
            accept_ai = type2sentence.get('A', [])
            not_accept_ai = type2sentence.get('B', [])
            not_accept_ai_better = type2sentence.get('B_better', [])
            other = type2sentence.get('C', [])
            counter[f"{model}_n"] += len(accept_ai)
            counter[f"{model}_p"] += len(not_accept_ai)
            counter[f"{model}_pp"] += len(not_accept_ai_better)
            counter[f"{model}_m"] += len(other)

            if accept_ai:
                tt = not_accept_ai_better if not_accept_ai_better else not_accept_ai
                for not_accept in tt:
                    must.append({
                        'chosen': not_accept,
                        'reject': accept_ai[0],
                        "pair_type": "pp-n"
                    })

            for not_accept in not_accept_ai:
                for accept in accept_ai:
                    target = middle if len(must) else must
                    target.append({
                        'chosen': not_accept,
                        'reject': accept,
                        "pair_type": "p-n"
                    })

            for not_accept in not_accept_ai:
                for o in other:
                    middle.append({
                        'chosen': not_accept,
                        'reject': o,
                        "pair_type": "p-m"
                    })

            if not must:
                continue

            if middle:
                ii['dpo_pairs'] = must + random.choices(middle, k=max(1, len(must)))
            else:
                ii['dpo_pairs'] = must
            for k in ii['dpo_pairs']:
                counter[f"{k['pair_type']}_{model}"] += 1
            targer_final = final_data_216 if model == '216_raw' else final_data_217
            targer_final.append(ii)

    tools.save2jsonl(final_data_216, "./data/is_ai_data_dpo_8b_1225.jsonl")
    tools.save2jsonl(final_data_217, "./data/is_ai_data_dpo_12b_1225.jsonl")
    for k, v in counter.items():
        if "216_raw" not in k: 
            continue
        cprint(k, v)

    for k, v in counter.items():
        if "217" not in k: 
            continue
        cprint(k, v)
    cprint(counter)

if __name__ == "__main__":
    script()
