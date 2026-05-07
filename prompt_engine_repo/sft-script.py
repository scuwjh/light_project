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
from tqdm import tqdm, trange
from rich.prompt import Prompt as rich_input
from copy import deepcopy

import difflib
from pydantic import BaseModel
import requests
import pandas as pd
import httpx
import backoff

from typing import TypedDict


from template.ctx_label import es_list_pvp_user_prompt_v2, label2instruct_definition, pvp_rank_system_prompt_0718, pvp_rank_system_prompt_0718_shortened, normal_list_pvp_user_prompt_v2

os.environ["CONSOLE_LOG_LEVEL"] = '30'

from pytools.tools import cprint
from pytools import tools, psychic_tool, gpt_api_provider, gen_utils
from pytools.batch_official_script import extract_json_from_response

from template.sft import pvp_rank_user_prompt, elo_system_prompt_0528_for_train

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

def convert_base_msg(msg):
    key = "from_user" if "from_user" in msg else "is_user"
    msg_key = "message" if "message" in msg else "text"
    ts_ms_key = "ts_ms" if "ts_ms" in msg else "created_at"
    is_easy = 'is_easy'
    return dict(from_user=msg[key], text=msg[msg_key], ts_ms=msg[ts_ms_key], is_easy=is_easy, order_id=msg['order_id'])


async def req_clf_api(url, history):
    try:
        label = await asyncio.wait_for(_req_clf_api(url, history), timeout=10)
    except asyncio.TimeoutError:
        logging.error(f"req clf api timeout", url)
        label = -1
    except:
        label = -1
    return label

async def _req_clf_api(url, history):
    req_dict = dict(history=history)
    async with httpx.AsyncClient(timeout=None) as client:
        resp = await client.post(url, json=req_dict)
        if resp.status_code != 200:
            raise Exception(f"req clf api failed, status code: {resp.status_code}, response: {resp.text}")
        return resp.json()['predict_label']


@script.command("ctx_classify")
@make_sync
async def ctx_classify():
    base_url = "http://192.168.12.226:18101/api/v0/psy_clf/"
    data = tools.load_jsonl("./tmp/base_train_raw_data_dpo.jsonl")
    sub_items = [
        'positive_and_negative/clf/history',
        'energy_connection/clf/history',
        'reply_user_question/clf/history',
        'detailed_description/clf/history',
        'empathy/clf/history',
    ]
    data = data
    urls = [f"{base_url}{i}" for i in sub_items]
    pbar = tqdm(total=len(data), desc="processing")
    
    final_data = []
    for idx, item in enumerate(data):
        history = item['conversation']
        url2bels = {}
        
        async def fetch_labels(url):
            try:
                async with httpx.AsyncClient(timeout=None) as client:
                    rsp = await client.post(url, json=dict(history=history))
                    return url, [i['predict_label'] for i in rsp.json()['batch_results']]
            except Exception as e:
                logging.exception(e)
                return url, [-1] * len(history)
        
        # tasks = [fetch_labels(url) for url in urls]
        # results = await asyncio.gather(*tasks)
        results = [await fetch_labels(url) for url in urls]
        
        for url, labels in results:
            url2bels[url] = labels
        item['url2labels'] = url2bels
        final_data.append(item)

        pbar.update(1)
        if idx > 10 and idx % 1000 == 0:
            tools.save2jsonl(final_data, "./tmp/base_train_raw_data_dpo_with_labels.jsonl")

    tools.save2jsonl(final_data, "./tmp/base_train_raw_data_dpo_with_labels.jsonl")

def extract_first_order_msg(msc):
    msgs = []
    order_id = ""
    for i in msc:
        if i['order_id'] and not order_id:
            order_id = i['order_id']
        if i['order_id'] != order_id:
            break
        msgs.append(i)
    return msgs

_embed_model = None
def get_embed_model():

    from sentence_transformers import SentenceTransformer
    global _embed_model
    if _embed_model is None:
        _embed_model = SentenceTransformer("/data2/public/models/all-MiniLM-L6-v2", device="cuda:0")
    return _embed_model

# 过滤逻辑问题，筛选
@script.command("logic_filter_prompt_debug_data")
def logic_filter_prompt_debug_data():
    base_corpus = tools.load_jsonl("/data2/public/data/corpus_merge_data.jsonl.0415")
    pair_id2pair_msgs = {i['info']['pair_id']: i['conversation'] for i in base_corpus}

    path = "/tmp/interpret_stage_normal_distribution.results.sum.jsonl"
    data = tools.load_jsonl(path, max_size=10000)
    tasks = []
    for item in random.choices(data, k=1000):
        pair_id = item['unique_label']['pair_id']
        msg_idx = item['unique_label']['msg_idx']
        if pair_id not in pair_id2pair_msgs:
            continue
        msc_dict = pair_id2pair_msgs[pair_id][max(0, msg_idx-random.randint(20, 25)):msg_idx]
        msc  = [[i['from_user'], i['text'], i['ts_ms']] for i in msc_dict]
        output = item['output']
        msc_prompt = psychic_tool.build_msc_prompt(msc)
        response_prompt = []
        for idx, ii in enumerate(output):
            response_prompt.append(f"[{idx}] {ii}")
        tasks.append(dict(
            order_id=msc_dict[-1]['order_id'],
            msc_dict=msc_dict,
            msc=msc,
            msc_prompt=msc_prompt,
            global_data_idx=len(tasks),
            response_prompt=response_prompt,
            tagger="?",
            label="",
        ))
    tools.save2jsonl(tasks, "../algforge/data_source/解读阶段自然分布数据.jsonl", time_str="%m%d")

def dedup_texts(texts):
    aa = set()
    ok_texts = []
    for i in texts:
        if i.lower() in aa:
            continue
        aa.add(i.lower())
        ok_texts.append(i)
    return ok_texts

def filter_candidates_only_get_dob(candidates):
    keywords = [
        "connect with",
        "energies",
        "energy",
        "dob",
        "name",
        "welcome",
        "thank",
        "question",
        "honey",
        "date of birth",
        "check",
        "gender",
        "want to know",
        "how may i help you",
    ]
    if any(i.lower() in str(candidates).lower() for i in keywords):
        return False
    return True

def candidates_dedup(candidates, threshold=0.8):

    from sentence_transformers.util import community_detection
    """
    使用embedding聚类对candidates进行语义去重
    
    Args:
        candidates: List[str] - 需要去重的文本列表
    
    Returns:
        List[str] - 去重后的文本列表
    """
    if not candidates:
        return []
        
    # 获取embedding模型
    embed_model = get_embed_model()
    
    # 计算文本的embedding
    embedding = embed_model.encode(candidates, convert_to_tensor=True, show_progress_bar=False)
    
    # 使用community_detection进行聚类,阈值设为0.9
    try:
        cluster_idx_lists = community_detection(
            embedding, threshold=threshold, min_community_size=1
        )
    except Exception as e:
        logging.warning("community_detection error: %s, return original candidates", e)
        return candidates
        
    # 从每个聚类中选择一个代表
    deduped_candidates = []
    for cluster_idxs in cluster_idx_lists:
        # 从每个聚类中选择第一个文本作为代表
        deduped_candidates.append(candidates[cluster_idxs[0]])
        
    return deduped_candidates

def self_model_pipeline(item):
    pass

# step3 自然分布走流程数据 DPO，用grok3mini跑一遍
@script.command("gen_label_for_normal_stage")
@click.option("--debug", default=False)
def gen_label_for_normal_stage(debug):
    from template.dpo import filter_by_prompt, gemini_summary_judge_system_prompt_v2
    todo_data_paths = [
        # "/tmp/nemo_out_candidates/STOPN.process_stage_normal_distribution.dpov6.jsonl--gpu_share:1",
        # "/tmp/out_candidates.0430/STOPN.norm_distribution.jsonl--gpu_share:0",
        # "/tmp/out_candidates.0430/STOPN.process_stage_normal_distribution.dpov6.jsonl--gpu_share:1",
        # "/tmp/out_candidates.0430.1/STOPN.norm_distribution.jsonl--gpu_share:1"
        # "/tmp/interpret_stage_normal_distribution.results.sum.nemo.jsonl"
        "/tmp/dpo_candidates/process_stage_normal_dist.s_None_e_None_t_0.9.20250605_2112.jsonl"
    ]

    sft_data = tools.load_jsonl("/data2/public/data/sft_data.sum.v8.1.jsonl")
    pair_id2msc_dict = {i['info']['pair_id']: i['conversation'] for i in sft_data}

    data = []
    for path in todo_data_paths:
        data.extend(tools.load_jsonl(path, max_size=100 if debug else None))
    print("len(data): ", len(data))
    epoch = 3 # N次都是bad的时候，取他为bad。
    batch_size = 5
    target_task = []

    counter = collections.Counter()
    for idx, item in enumerate(tqdm(data)):
        msg_idx = item['unique_label']['msg_idx']
        if msg_idx >= 11:
            counter['msg_idx_gt_11'] += 1
            continue
        if item['unique_label']['pair_id'] not in pair_id2msc_dict:
            counter['pair_id_not_in_pair_id2msc_dict'] += 1
            continue
        item['msc_dict'] = pair_id2msc_dict[item['unique_label']['pair_id']][:msg_idx]
        if filter_candidates_only_get_dob(item['output']):
            cprint("filter_candidates_only_get_dob: \n {}".format(item['output']))
            counter['filter_candidates_only_get_dob'] += 1
            continue
        item['output'] = list(set([i.strip() for i in item['output']]))
        if len(item['output']) < 4:
            counter['output_len_lt_4'] += 1
            continue
        candidates = dedup_texts(item['output'])
        candidates = candidates_dedup(candidates)
        counter['ctxs'] += 1
        for e in range(epoch):
            random.shuffle(candidates)
            for b_s in range(0, len(candidates), batch_size):
                batch_candidates = candidates[b_s:b_s+batch_size]
                if len(batch_candidates) < 4:
                    continue
                msc_prompt = psychic_tool.build_xml_prompt_by_msc_dict(item['msc_dict'], only_order=True)
                prompt = filter_by_prompt.format(
                    msc_prompt=msc_prompt,
                    candidates="\n".join(batch_candidates)
                )
                target_task.append(dict(
                    unique_label=item['unique_label'],
                    prompt=prompt,
                    output=batch_candidates,
                ))

    cprint(counter)
    # msc_lens = [len(i['msc_dict']) for i in target_task]
    # tools.display_distribution(msc_lens)
    # print("target_task: ", len(target_task))
    tools.save2jsonl(target_task, "/tmp/eval_process_stage_candidates_task.jsonl", time_str="%m%d")
    return
    for i in random.choices(target_task, k=10):
        res = req_pipeline(i)
        print(res['msc_dict'])
        print(res['res'])
        import pdb;pdb.set_trace()
    func = partial(req_pipeline) #, system_prompt=gemini_summary_judge_system_prompt_v2)
    batch_size = 10000
    all_res = []
    for i in trange(0, len(target_task), batch_size, desc="processing"):
        batch_target_task = target_task[i:i+batch_size]
        res1 = tools.execute_tasks_concurrently_for_item(batch_target_task, func, max_workers=80) # 20是ok的，考虑30试一下
        all_res.extend(res1)
        tools.save2jsonl(all_res, "/tmp/process_stage_nd.dpo.nemo.p2.jsonl", time_str="%m%d")

@script.command("do_task")
def do_task():
    path = tools.path_choose("/tmp", "eval_process_stage_candidates")
    target_task = tools.load_jsonl(path)
    all_res = []
    done_prompt = set([i['prompt'] for i in all_res])
    urls = tools.auto_find_depoly_urls("LightThink-Qwen-1.5B.e1.0420")
    assert len(urls) > 0, "urls: %s" % urls
    func = partial(req_pipeline, urls=urls)
    batch_size = 100000
    target_task = [i for i in target_task if i['prompt'] not in done_prompt]
    cprint("len(target_task): ", len(target_task))
    input("check?")
    for i in trange(0, len(target_task), batch_size, desc="processing"):
        batch_target_task = target_task[i:i+batch_size]
        res1 = tools.execute_tasks_concurrently_for_item(
            batch_target_task,
            func,
            max_workers=len(prod_base_url)*20,
            append_path="/tmp/new_process_stage_nd.dpo.add.jsonl",
            append_time_str="%m%d"
        )  # 20是ok的，考虑30试一下
        all_res.extend(res1)
        tools.save2jsonl(all_res, "/tmp/process_stage_nd.dpo.p2.jsonl", time_str="%m%d")
        tools.send_fs_notify("process_stage_nd.dpo.p2.jsonl, len: %s" % len(all_res))

prod_base_url = [
    "http://shiluan.space:18300/v1",
    "http://shiluan.space:18301/v1",
    "http://shiluan.space:18302/v1",
    # "http://shiluan.space:18303/v1",
    # "http://shiluan.space:18304/v1",
    # "http://shiluan.space:18305/v1",
    # "http://127.0.0.1:5000/v1",
    # "http://127.0.0.1:5001/v1",
]

@backoff.on_exception(backoff.expo, Exception, max_time=60, max_tries=5)
def req_pipeline(result_item, urls):
    while True:
        try:
            base_url = random.choice(urls)
            model_info = tools.vllm_model_info(base_url)
            assert "LightThink-Qwen-1.5B.e1.0420" in model_info, "model_info: %s not support task" % model_info
        except Exception as e:
            logging.error("base_url %s error", base_url)
            time.sleep(random.randint(5, 20))
            continue
        break
    url = base_url + "/chat/completions"
    data = {
        "model": model_info,
        "messages": [
            {"role": "user", "content": result_item['prompt'].strip()}
        ],
        "temperature": 0.7,
    }
    try:
        res = requests.post(url, json=data, verify=False)
        if res.status_code != 200:
            print("request vllm status code not 200, status code: %s, response: %s", res.status_code, res.text)
            raise Exception("request vllm status code not 200")
        val = res.json()['choices'][0]['message']['content']
    except Exception as e:
        print("error: ", e)
        raise e
    reason = val.split("</think>")[0]
    parsed_res = extract_json_from_response(val)
    if not parsed_res or not parsed_res['ranked_candidates']:
        raise Exception("parsed_res is empty")
    result_item['reason'] = reason
    result_item['res'] = parsed_res
    if len(parsed_res['ranked_candidates']) != len(result_item['output']):
        raise Exception("ranked_candidates length not equal to output length")
    return result_item

# 自然分布走流程数据，用grok3mini跑一遍, 组最终的pair
@script.command("make_dpo_pair")
def make_dpo_pair():
    from pytools.batch_official_script import extract_json_from_response
    # path = tools.path_choose("/tmp/", ["process_stage_normal_distribution"])
    #paths = [
    #    "/tmp/new_process_stage_nd.dpo.nemo.add.jsonl.0430"
    #]
    # /tmp/process_stage_nd.dpo.p2.jsonl.0607 dpo v8
    path = tools.path_choose("/tmp", "process_stage_nd")
    data = tools.load_jsonl(path)
    counter = Counter()
    final_res = []

    sft_data = tools.load_jsonl("/data2/public/data/sft_data.sum.v8.1.jsonl")
    pair_id2msc_dict = {i['info']['pair_id']: i['conversation'] for i in sft_data}
    pair_id2dpo_samples = collections.defaultdict(list)

    # code_id2model_id2scores = collections.defaultdict(lambda: collections.defaultdict(list))
    ctx_id2text2grade = collections.defaultdict(lambda : collections.defaultdict(list))
    ctx_id2text2reason = collections.defaultdict(lambda : collections.defaultdict(list))
    # 有必要的话可以尝试做一下
    # ctx_id2text2_score = collections.defaultdict(lambda x: {})
    ctx_id2origin_text = {}
    for item in data:
        if not item:
            counter['empty response'] += 1
            continue
        if "res" not in item:
            counter['no res'] += 1
            continue
        res = item['res']
        if not res:
            counter['res extract json error'] += 1
            continue
        # pair_id2msc_dict[item['unique_label']['pair_id']] = item['unique_label']['previous_attr']['offered_msc']
        conv = pair_id2msc_dict[item['unique_label']['pair_id']]
        ctx_id = item['unique_label']['pair_id'] + "_" + str(item['unique_label']['msg_idx'])
        ctx_id2origin_text[ctx_id] = conv[item['unique_label']['msg_idx']]['text']
        if "ranked_candidates" not in res:
            counter['no ranked_candidates'] += 1
            continue
        for k in res['ranked_candidates']:
            if not isinstance(k, dict):
                counter['ranked_candidates is not dict'] += 1
                continue
            if "grade" not in k:
                print("keys: ", k.keys())
                counter['no grade'] += 1
                continue
            if "reason" not in k:
                counter['no reason'] += 1
                continue
            grade = k['grade'].lower()
            text = k['text']
            ctx_id2text2grade[ctx_id][text].append(grade)
            ctx_id2text2reason[ctx_id][text].append(k['reason'])

    ctx_id2dpo_pairs = collections.defaultdict(list)
    for ctx_id, text2grade in ctx_id2text2grade.items():
        pair_id, msg_idx = ctx_id.split("_")
        msg_idx = int(msg_idx)
        good_texts = []
        bad_texts = []
        for text, grades in text2grade.items():
            if len(grades) < 3:
                counter['投票样本量小于3'] += 1
                continue
            if len(set(grades)) != 1:
                counter['多次投票结果不一致'] += 1
                continue
            vote_grade = tools.get_list_most_item(grades)
            if vote_grade.lower() == 'good':
                good_texts.append(text)
            else:
                bad_texts.append(text)

        while good_texts and bad_texts:
            chosen = good_texts.pop()
            rejected = bad_texts.pop()
            ctx_id2dpo_pairs[ctx_id].append(
                dict(
                    chosen=chosen,
                    rejected=rejected,
                    pair_type="p vs n",
                    reason=ctx_id2text2reason[ctx_id][rejected][0],
                )
            )

    dpo_pairs_count = 0
    for ctx_id, dpo_pairs in ctx_id2dpo_pairs.items():
        pair_id, msg_idx = ctx_id.split("_")
        msg_idx = int(msg_idx)
        dpo_sample = dict(msg_idx=msg_idx, origin_text=ctx_id2origin_text[ctx_id], dpo_pairs=dpo_pairs, sample_reason='process_stage_normal_distribution')
        pair_id2dpo_samples[pair_id].append(dpo_sample)
        dpo_pairs_count += len(dpo_pairs)

    for pair_id, dpo_samples in pair_id2dpo_samples.items():
        dpo_items = {"conversation": pair_id2msc_dict[pair_id], "dpo_samples": [], "info": {"pair_id": pair_id}}
        dpo_items["dpo_samples"] = dpo_samples
        final_res.append(dpo_items)

    cprint(counter)
    pairs_count = len(final_res)
    ctx_count = sum([len(i['dpo_samples']) for i in final_res])
    cprint("pairs_count: {}, ctx_count: {}, dpo_pairs_count: {}".format(pairs_count, ctx_count, dpo_pairs_count))
    # hp=high precision
    tools.save2jsonl(final_res, "/tmp/process_stage.dpo_rank.hp.final.jsonl", time_str="%m%d")


eval_prod_urls = [
    # "http://localhost:18001/v1",
    "http://localhost:18001/v1",
    # "http://shiluan.space:18300/v1",
    # "http://shiluan.space:18301/v1",
    # "http://shiluan.space:18302/v1",
    # "http://shiluan.space:18303/v1",
]

@backoff.on_exception(backoff.expo, Exception, max_time=120, max_tries=10)
def light_eval_pipeline(eval_item):
    while True:
        try:
            base_url = random.choice(eval_prod_urls)
            model_info = tools.vllm_model_info(base_url)
        except Exception as e:
            logging.error("base_url %s error", base_url)
            time.sleep(random.randint(5, 20))
            continue
        break

    url = base_url + "/chat/completions"
    data = {
        "model": model_info,
        "messages": [
            {"role": "user", "content": eval_item['prompt'].strip()}
        ],
        "temperature": 0.7,
    }
    try:
        res = requests.post(url, json=data, verify=False)
        if res.status_code != 200:
            print("request vllm status code not 200, status code: {}, response: {}".format(res.status_code, res.text))
            raise Exception("request vllm status code not 200")
        val = res.json()['choices'][0]['message']['content']
    except Exception as e:
        print("error: ", e)
        raise e
    parsed_res = extract_json_from_response(val)
    if not parsed_res:
        raise Exception("json parse error")
    if len(parsed_res) != len(eval_item['eval_config']):
        raise Exception("parsed_res length not equal to eval_config length")
    try:
        parsed_res.sort(key=lambda x: x['question_id'], reverse=True)
        eval_config = sorted(eval_item['eval_config'], key=lambda x: x['id'], reverse=True)
    except Exception as e:
        raise Exception("sort error")
    for i, j in zip(parsed_res, eval_config):
        if i['question_id'] != j['id']:
            raise Exception("question_id not equal")
        if i['score'] > j['total']:
            raise Exception("eval score > total")
    eval_item['eval_res'] = parsed_res
    eval_item['model_info'] = model_info
    del eval_item['prompt']
    del eval_item['eval_config']
    return eval_item

def load_done_eval_order_ids():
    path = "/data2/public/corpus_gpt_eval/"
    paths = [os.path.join(path, i) for i in os.listdir(path) if "order_score" in i]
    done_order_ids = set()
    counter = Counter()
    for p in paths:
        res = tools.load_jsonl(p)
        for i in res:
            if not i['eval_res']:
                counter['no eval_res'] += 1
                continue
            done_order_ids.add(i['order_id'])
            counter['done'] += 1
    cprint(counter)
    return done_order_ids

@script.command("gpt_eval_filter")
@click.option("--debug", default=True)
def gpt_eval_filter(debug):
    from template.sft import eval_template
    corpus = tools.load_jsonl("/data2/public/data/corpus_merge_data.jsonl.0426", max_size=10000 if debug else None)
    eval_config = tools.load_jsonl("../finetune/data/gpt_eval_ids.jsonl")
    eval_config = [i for i in eval_config if i['count'] > 10000]
    part1_done_order_ids = load_done_eval_order_ids()
    # eval_config  = [i for i in eval_config if i['id'] in [313, 58]]
    cprint("todo eval config: ", len(eval_config))
    order_id2msgs = collections.defaultdict(list)
    for i in tqdm(corpus, desc="processing corpus"):
        for k in i['conversation']:
            if not k['order_id'] or k['is_easy']:
                continue
            order_id2msgs[k['order_id']].append(k)

    cprint("total orders: {}".format(len(order_id2msgs)))
    import pdb;pdb.set_trace()
    tasks = []
    batch_size = 11
    done_order_ids = set(part1_done_order_ids)
    for order_id, msgs in tqdm(order_id2msgs.items(), desc="processing"):
        if order_id in done_order_ids:
            continue
        msgs.sort(key=lambda x: x['ts_ms'])
        msc_prompt = psychic_tool.build_xml_prompt_by_msc_dict(msgs)
        for k in range(0, len(eval_config), batch_size):
            eval_config_part = eval_config[k:k+batch_size]
            eval_prompts = "\n".join([i['prompt'] for i in eval_config_part])
            final_prompt = eval_template.format(
                msc_prompt=msc_prompt,
                question_part=eval_prompts,
                msc_dict=msgs,
            )
            tasks.append(dict(
                order_id=order_id,
                prompt=final_prompt,
                eval_config=eval_config_part,
            ))
        done_order_ids.add(order_id)
        if len(done_order_ids) > 10000 and debug:
            break

    # tools.save2json(done_order_ids, "/data2/public/corpus_gpt_eval/done_order_ids_part1.json")
    cprint("total tasks: {}".format(len(tasks)))
    input("check it")
    batch_size = 100000
    for idx, i in enumerate(trange(0, len(tasks), batch_size)):
        if idx == 0:
            tools.save2jsonl(eval_config, f"/data2/public/corpus_gpt_eval/eval_config.jsonl")
        batch_tasks = tasks[i:i+batch_size]
        res = tools.execute_tasks_concurrently_for_item(batch_tasks, light_eval_pipeline, max_workers=50)
        # TODO: tmp -> data 等确定ok之后
        tools.save2jsonl(res, f"/data2/public/corpus_gpt_eval/order_score.s3.b{idx}.jsonl")

@script.command("merge_eval_filter")
def merge_eval_filter():
    order_id2msgs = collections.defaultdict(list)
    path = tools.path_choose("./tmp/", ["gpt_eval_filter"])
    eval_res = tools.load_jsonl(path)
    corpus = tools.load_jsonl("/data2/public/data/corpus_merge_data.jsonl.0422", max_size=10000)
    for i in corpus:
        for k in i['conversation']:
            if not k['order_id'] or k['is_easy']:
                continue
            order_id2msgs[k['order_id']].append(k)

    order_id2eval_res = collections.defaultdict(list)
    for i in eval_res:
        order_id2eval_res[i['order_id']].extend(i['eval_res'])
    final_res = []
    for order_id, msgs in order_id2msgs.items():
        msgs = sorted(msgs, key=lambda x: x['ts_ms'])
        final_res.append(dict(
            msc_dict=msgs,
            eval_res=order_id2eval_res[order_id],
        ))
    tools.save2jsonl(final_res, "/tmp/show_gpteval_filter.jsonl")


@script.command("temp")
def temp():
    todo_data_paths = [
        "/tmp/process_stage_normal_distribution.results.sum.jsonl.with_msc",
        "/tmp/nemo_out_candidates/STOPN.norm_distribution.jsonl--gpu_share:0",
        "/tmp/nemo_out_candidates/STOPN.process_stage_normal_distribution.dpov6.jsonl--gpu_share:1",
    ]
    for path in todo_data_paths:
        data = tools.load_jsonl(path)
        msg_idxs = [i['unique_label']['msg_idx'] for i in data]
        msg_idxs = [i for i in msg_idxs if i <= 11]
        cprint(path)
        tools.display_distribution(msg_idxs)


@script.command("build_dpo_normal_reading_task")
@click.option("--max_group_num", default=10) # 一个ctx下组几个
@click.option("--max_file_size", default=5000)
def build_dpo_normal_reading(max_group_num, max_file_size):
    base_dir = "/data2/weiboshu/project/data_pipeline_refactor/data/dpo/v8/candi_result"
    paths = [
        "reply_user_question.0410.s_None_e_None_t_0.9.20250607_0224.jsonl",
        # "ask_interpret_question.s_None_e_None_t_0.9.20250530_0505.jsonl",
        # "continuation_of_interaction.s_None_e_None_t_0.9.20250530_1850.jsonl",
        # "detailed_description_fold.s_None_e_None_t_0.9.20250531_1548.jsonl",
        # "detailed_description.s_None_e_None_t_0.9.20250530_0913.jsonl",
        # "layer_reading_fold_ctx_no_fold_gen.s_None_e_None_t_0.9.20250530_2017.jsonl",
        # "layer_reading_fold.s_None_e_None_t_0.9.20250601_0350.jsonl",
        # "positive_and_negative.s_0_e_50000_t_0.9.20250531_0616.jsonl",
        # "question_analysis.s_0_e_50000_t_0.9.20250530_2202.jsonl",
    ]
    paths = [os.path.join(base_dir, i) for i in paths]
    paths = [
        "/tmp/interpret_stage_normal_distribution_v2.round1.candi_result.m489.jsonl.0910"
    ]
    file_path = "/data3/public/data/sft_data.sum.v8.1.jsonl.with_sum"
    sft_data = tools.load_jsonl(file_path)
    pair_id2msc_dict = {i['info']['pair_id']: i['conversation'] for i in sft_data}
    pair_id2summaries = {i['info']['pair_id']: i['summaries'] for i in sft_data}
    candidates = []
    for path in tqdm(paths):
        item_data = tools.load_jsonl(path, max_size=max_file_size)
        base_name = os.path.basename(path).split(".")[0]
        cprint(base_name)
        for j in item_data:
            j['unique_label']['sample_reason'] = base_name
        candidates.extend(item_data)

    del sft_data
    tasks = []

    gen_config = dict(
        require_keys=['text_A', 'grade_A', 'text_B', 'grade_B', 'reason', 'rank'],
        key2vaild_values={
            'grade_A': ['good', 'bad'],
            'grade_B': ['good', 'bad'],
            'rank': ['A>B', 'B>A', 'A=B'],
        },
        gen_type='dict', # list_of_dict, dict, None
        system_prompt=elo_system_prompt_0528_for_train,
        model_keywords="psy-qw3-4b.pvp_sharegpt.0604.e1.25",
    )
    save_path = "/data/shi/gen/pvp.normal_reading.vote5.jsonl"
    config_path = save_path.replace(".jsonl", ".json.config")
    counter = Counter()
    for idx, i in enumerate(tqdm(candidates)):
        unique_label = i['unique_label']
        msg_idx = unique_label['msg_idx']
        if msg_idx <= 12:
            continue
        if unique_label['pair_id'] not in pair_id2msc_dict:
            counter['pair_id not in pair_id2msc_dict'] += 1
            continue
        msc_dict = pair_id2msc_dict[unique_label['pair_id']][:unique_label['msg_idx']]
        msc_dict = msc_dict[-23:]
        pair_groups = gen_utils.shuffle_text2group(list(set(i['output'])), repeat=5, max_batch_size=2, min_batch_size=2)
        summaries = pair_id2summaries[unique_label['pair_id']]
        datetime_str = gen_utils.format_ts_ms_for_train(msc_dict[-1]['ts_ms'])

        for group in pair_groups[:max_group_num]:
            assert len(group) == 2
            text_a, text_b = group
            final_prompt = pvp_rank_user_prompt.format(
                summary=gen_utils.get_summary_desc(msg_idx, summaries),
                datetime=datetime_str,
                msc_xml=psychic_tool.build_msc_with_time_pass(msc_dict, None),
                text_a=text_a,
                text_b=text_b,
            )
            tasks.append(dict(unique_label=unique_label, prompt=final_prompt, texts=[text_a, text_b]))
        if idx % 100 == 0:
            cprint("now tasks lens: ", len(tasks))

    cprint(counter)
    cprint("tasks: ", len(tasks))
    input("continue to save file.")
    tools.save2json(gen_config, config_path, time_str="%m%d")
    tools.save2jsonl(tasks, save_path, time_str="%m%d")


# 不同的阈值下，组出来的pvp dpo pair分布
def auto_cal_param_to_output_size(unique_id2text2rank_score, unique_id2text2vote_count, rank_min_count, score_gap_threshold, word_len_max_gap, return_data=False):
    counter = Counter()
    max_diff_scores = []
    pair_id2msg_idx2dpo_pairs = collections.defaultdict(lambda : collections.defaultdict(list))
    pair_id_set = set()
    ctx_set = set()
    for unique_id, text2rank_score in unique_id2text2rank_score.items():
        text2rank_count = unique_id2text2vote_count[unique_id]
        text_with_scores = []
        for text, rank_score in text2rank_score.items():
            rank_count = text2rank_count[text]
            if rank_count < rank_min_count:
                # counter['text rank count <= rank_min_count'] += 1
                continue
            text_with_scores.append((text, rank_score))
        text_with_scores.sort(key=lambda x: x[1], reverse=True)
        if len(text_with_scores) > 1:
            max_diff_scores.append(text_with_scores[0][1] - text_with_scores[-1][1])
        user_id, star_id, msg_idx = unique_id.split("|")
        pair_id = f"{user_id}|{star_id}"
        dpo_pairs = []

        for i in text_with_scores:
            for j in text_with_scores[::-1]:
                if i[1] - j[1] >= score_gap_threshold:
                    if len(i[0].split()) - len(j[0].split()) > word_len_max_gap:
                        # counter['word len max gap'] += 1
                        continue
                    dpo_pairs.append(dict(
                        chosen=i[0],
                        rejected=j[0],
                        pair_type="pvp vote",
                        pair_score_gap=i[1] - j[1],
                    ))
                    if len(i[0].split()) > len(j[0].split()):
                        counter['chosen len > rejected len'] += 1
                    else:
                        counter['chosen len < rejected len'] += 1
                else:
                    break
        counter['pair_count'] += len(dpo_pairs)
        pair_id_set.add(pair_id)
        ctx_set.add(unique_id)
        if not return_data:
            continue
        pair_id2msg_idx2dpo_pairs[pair_id][msg_idx].extend(dpo_pairs)

    if counter['pair_count'] < 40000:
        cprint("pair_count < 40000, return None")
        return None

    pair_count = counter['pair_count']
    del counter['pair_count']
    cprint("="*30)
    cprint("rank_min_count: ", rank_min_count)
    cprint("score_gap_threshold: ", score_gap_threshold)
    cprint("word_len_max_gap: ", word_len_max_gap)
    cprint(counter)
    cprint("pair_count: {}, ctx_count: {}, dpo_pair_count: {}".format(
        len(pair_id_set),
        len(ctx_set),
        pair_count,
    ))
    cprint("="*30)
    if return_data:
        return pair_id2msg_idx2dpo_pairs

# 自然分布pvp模型构造dpo数据
"""
1. 对短回复但是chosen的文本权重加高
2. 过滤chosen>reject 但是chosen 单词数远大于reject的pair，用word_len_max_gap控制
3. 使用积分制，rank_mini_count 表示投几次能入局
"""
@script.command("make_dpo_normal_reading_dpo_pairs")
# @click.option("--rank_min_count", default=4) #至少参与过几次比较才能最终出局, vote5 取4
# @click.option("--score_gap_threshold", default=15) # text相差多少分可以组pair, vote5取18分
@click.option("--debug", default=False)
# @click.option("--word_len_max_gap", default=12) # chosen和reject之间单词数最大不能超过多少
def make_dpo_normal_reading_dpo_pairs(debug):
    paths = [
        # "/data/shi/gen/dpo_normal_reading_pvp.jsonl.0606.done",
        # "/data/shi/gen/dpo_normal_reading_pvp.jsonl.done",
        # "/data/shi/gen/dpo_pvp.reply_user_q.jsonl.0618.done"
        "/data/shi/gen/pvp.normal_reading.vote5.jsonl.0625.done"
    ]
    data = []
    for path in paths:
        data.extend(tools.load_jsonl(path, max_size=100000 if debug else None))

    counter = Counter()

    unique_id2text2vote_count = collections.defaultdict(lambda : collections.defaultdict(int))
    unique_id2text2rank_score = collections.defaultdict(lambda : collections.defaultdict(int))
    for i in data:
        msg_idx = i['unique_label']['msg_idx']
        pair_id = i['unique_label']['pair_id']
        textA = i['prompt'].split("<text_A>")[-1].split("</text_A>")[0].strip()
        textB = i['prompt'].split("<text_B>")[-1].split("</text_B>")[0].strip()
        unique_id = f"{pair_id}|{msg_idx}"
        # conv = pair_id2items[i['unique_label']['pair_id']]['conversation']
        pvp_res = i['res']
        scoreA, scoreB = 0, 0
        if pvp_res['rank'] == "A>B":
            scoreA += 1
            scoreB -= 1
            if len(textA.split()) <= len(textB.split()):
                scoreA += 0.3
        elif pvp_res['rank'] == "B>A":
            scoreA -= 1
            scoreB += 1
            if len(textB.split()) <= len(textA.split()):
                scoreB += 0.3
        elif pvp_res['rank'] == "A=B":
            scoreA += 0
            scoreB += 0
        
        if pvp_res['grade_A'] == 'good' and pvp_res['grade_B'] == 'bad':
            scoreA += 1
            scoreB -= 1
        elif pvp_res['grade_A'] == 'bad' and pvp_res['grade_B'] == 'good':
            scoreA -= 1
            scoreB += 1

        unique_id2text2rank_score[unique_id][textA] += scoreA
        unique_id2text2rank_score[unique_id][textB] += scoreB
        unique_id2text2vote_count[unique_id][textA] += 1
        unique_id2text2vote_count[unique_id][textB] += 1

    rank_min_counts = [4]
    score_gap_thresholds = [11, 12, 13, 15]
    word_len_max_gaps = [8, 10, 12, 14, 15]
    for word_len_max_gap in word_len_max_gaps:
        for score_gap_threshold in score_gap_thresholds:
            for rank_min_count in rank_min_counts:
                _ = auto_cal_param_to_output_size(unique_id2text2rank_score, unique_id2text2vote_count, rank_min_count, score_gap_threshold, word_len_max_gap, return_data=False)

    rank_min_count = int(rich_input.ask("请输入rank_min_count: ", choices=[str(i) for i in rank_min_counts]))
    score_gap_threshold = int(rich_input.ask("请输入score_gap_threshold: ", choices=[str(i) for i in score_gap_thresholds]))
    word_len_max_gap = int(rich_input.ask("请输入word_len_max_gap: ", choices=[str(i) for i in word_len_max_gaps]))

    pair_id2msg_idx2dpo_pairs = auto_cal_param_to_output_size(unique_id2text2rank_score, unique_id2text2vote_count, rank_min_count, score_gap_threshold, word_len_max_gap, return_data=True)
    
    sft_data = tools.load_jsonl("/data2/public/data/sft_data.sum.v8.1.jsonl.with_sum")
    pair_id2items = {i['info']['pair_id']: i for i in sft_data}
    del sft_data
    dpo_data = []
    dpo_ctxs_num, dpo_pairs_num = 0, 0
    for pair_id, msg_id2dpo_pairs in pair_id2msg_idx2dpo_pairs.items():
        base_dict = pair_id2items[pair_id]
        conv = base_dict['conversation']
        samples = []
        ctx_sample_type2dpo_pairs = collections.defaultdict(list)

        for msg_idx, dpo_pairs in msg_id2dpo_pairs.items():
            # for j in dpo_pairs:
            #     ctx_sample_type2dpo_pairs[j['ctx_sample_type']].append(j)
            # for ctx_sample_type, pairs in ctx_sample_type2dpo_pairs.items():
            #     for k in pairs:
            #         if "ctx_sample_type" in k:
            #             del k['ctx_sample_type']
            msg_idx = int(msg_idx)
            dpo_sample = dict(
                msg_idx=msg_idx,
                origin_text=conv[msg_idx]["text"],
                dpo_pairs=dpo_pairs,
                sample_reason="normal_reading pvp",
            )
            samples.append(dpo_sample)
            dpo_pairs_num += len(dpo_pairs)
            dpo_ctxs_num += 1
        base_dict['dpo_samples'] = samples
        dpo_data.append(base_dict)
    
    cprint(
        "dpo final: len(pair): {} len(ctx): {}, len(dpo_pairs): {}".format(
            len(dpo_data),
            dpo_ctxs_num ,
            dpo_pairs_num,
        )
    )
    cprint(counter)
    tools.save2jsonl(dpo_data, "./release_data/dpo_pvp_vote_rank.hp.jsonl", time_str="%m%d")


def rank_text_by_request_reward_api(msc_dict, texts, conversation_stage):
    # "http://127.0.0.1:12649/api/v0/chat_rerank/",
    api_url = "http://127.0.0.1:8100/api/v0/chat_rerank/"
    # api_url = "http://127.0.0.1:8010/api/v0/chat_rerank/"
    reward_req = {
        "user_id": "shiluan_test",
        "history": [
            {"from_user": item['from_user'], "msg": item['text'], "ts_ms": item['ts_ms']}
            for item in msc_dict
        ],
        "candidate": texts,
        "conversation_stage": conversation_stage,
    }
    response = requests.post(api_url, json=reward_req)
    resp = response.json()
    return resp


@script.command("batch_filter_dpo_by_reward_api")
def batch_filter_dpo_by_reward_api():
    base_path = "/data/shi/repos/light-reward/dpo_data/"
    paths = [
        'dpo_detail_description_13911.jsonl.adjust_dist.filter_stage1',
        'negative_response_rewrite.jsonl.part2.filter_stage1',
        'dpo_ask_repeat_question.v2.jsonl.0612.adjust_dist.filter_stage0',
        'correct_marriage_career_reply_quickly_2000.jsonl.filter_stage1',
        'dpo_before_reading.0806.v1.1.link.jsonl.filter_stage0',
        'negative_response_rewrite.jsonl.filter_stage1',
        'hujun_reward_label.jsonl.fix_ts_ms.filter_stage1',
        'dpo_gender_error.v2.jsonl.0612.adjust_dist.filter_stage1',
        'dpo_delay_energy_connection.pzy.jsonl.0609.adjust_dist.filter_stage1',
        'pvp_v2.1_dpo_data.jsonl.0712.adjust_dist.filter_stage1',
        'process_stage.dpo_pairs.nemo.final.0430.jsonl.filter_stage0',
        'process_stage.dpo_rank.hp.final.jsonl.0609.filter_stage0',
    ]
    paths = [os.path.join(base_path, i) for i in paths]
    for path in paths:
        _filter_dpo_by_reward_api(path, debug=False)


@script.command("filter_dpo_by_reward_api")
@click.option("--path", required=True)
@click.option("--debug", default=False)
def filter_dpo_by_reward_api(path, debug):
    _filter_dpo_by_reward_api(path, debug)

def _filter_dpo_by_reward_api(path, debug):
    # path = "/data/shi/repos/light-reward/tmp/dpo_before_reading.for422.jsonl"
    # path = "/data/shi/repos/light-reward/tmp/dpo_before_reading.0708.v1.jsonl"
    data = tools.load_jsonl(path, max_size=100 if debug else None)
    counter = Counter()
    all_dpo_pairs = 0
    for pair_data in data:
        for sample in pair_data["dpo_samples"]:
            all_dpo_pairs += len(sample["dpo_pairs"])

    pbar = tqdm(total=all_dpo_pairs)
    reward_model_info = ""
    for pair_data in data:
        for sample in pair_data["dpo_samples"]:
            for i in sample["dpo_pairs"]:
                pbar.update(1)
                msc_dict = pair_data["conversation"][:sample["msg_idx"]]
                resp = rank_text_by_request_reward_api(msc_dict, [i["chosen"], i["rejected"]], sample['stage'])
                ranked_idx, ranked_score = resp["ranked_idx"], resp["ranked_score"]
                pos_score = ranked_score if ranked_idx == [0, 1] else ranked_score[::-1]
                i['reward_score'] = pos_score
                i['reward_model'] = resp['model_info']
                if not reward_model_info:
                    cprint("reward model: ", i['reward_model'])
                reward_model_info = i['reward_model']
                counter['chosen > reject {}'.format(pos_score[0] > pos_score[1])] += 1

        if sum(counter.values()) % 1000 == 0:
            tools.rich_print_counter(counter)
            save_path = os.path.join("./tmp/", os.path.basename(path))
            save_path = save_path.replace(".jsonl", ".reward_{}.jsonl".format(reward_model_info))
            tools.save2jsonl(data, save_path)

    tools.rich_print_counter(counter)
    save_path = os.path.join("./reward_clean/", os.path.basename(path))
    save_path = save_path.replace(".jsonl", ".reward_{}.jsonl".format(reward_model_info))
    tools.save2jsonl(data, save_path)

# 继续过滤
@script.command("adjust_dpo_pairs_by_reward_score")
def test():
    path = tools.path_choose("./tmp", "reward.jsonl")
    data = tools.load_jsonl(path)
    counter = Counter()
    bad_counter = Counter()
    from copy import deepcopy
    for i in data:
        for j in i["dpo_samples"]:
            dpo_pairs = j["dpo_pairs"]
            filtered_dpo_pairs = []
            for k in dpo_pairs:
                if k["reward_score"][0] <= k["reward_score"][1]:
                    bad_counter['chosen <= reject {}'.format(k['pair_type'])] += 1
                    continue
                elif k["reward_score"][0] - 0.4 > k["reward_score"][1]:
                    bad_counter['chosen > reject but score gap < 0.4'] += 1
                    continue
                else:
                    bad_counter['not bad'] += 1
                    filtered_dpo_pairs.append(k)

            filtered_dpo_pairs.sort(key=lambda x: x["reward_score"][0] - x["reward_score"][1], reverse=True)
            j["dpo_pairs"] = filtered_dpo_pairs
            for k in filtered_dpo_pairs:
                counter[k['pair_type']] += 1
                del k['reward_score']
            continue

    tools.rich_print_counter(bad_counter)
    tools.rich_print_counter(counter)
    path = path.replace(".jsonl", ".filtered.jsonl")
    path = os.path.join("/tmp", os.path.basename(path))
    tools.save2jsonl(data, path)

@script.command("build_es_pvp_for_bonse_reply_user_question")
@click.option("--max_group_num", default=10) # 一个ctx下组几个
@click.option("--max_file_size", default=10000)
def build_dpo_normal_reading(max_group_num, max_file_size):

    from template.ctx_label import advisor_label_system_prompt_en_for_train, user_prompt_template_en_for_extract_train, elo_system_prompt_0528, es_pvp_user_prompt, label2instruct_definition
    base_dir = "/data2/weiboshu/project/data_pipeline_refactor/data/dpo/v8/candi_result"
    paths = [
        "reply_user_question.0410.s_None_e_None_t_0.9.20250607_0224.jsonl",
    ]
    paths = [os.path.join(base_dir, i) for i in paths]
    file_path = "/data2/public/data/sft_data.sum.v8.1.jsonl.with_sum"
    sft_data = tools.load_jsonl(file_path)
    pair_id2msc_dict = {i['info']['pair_id']: i['conversation'] for i in sft_data}
    pair_id2summaries = {i['info']['pair_id']: i['summaries'] for i in sft_data}
    candidates = []
    for path in tqdm(paths):
        item_data = tools.load_jsonl(path, max_size=max_file_size)
        base_name = os.path.basename(path).split(".")[0]
        cprint(base_name)
        for j in item_data:
            j['unique_label']['sample_reason'] = base_name
        candidates.extend(item_data)

    del sft_data
    tasks = []

    gen_config = dict(
        gen_type="dict",
        require_keys=['text_A', 'grade_A', 'text_B', 'grade_B', 'reason', 'rank'],
        key2vaild_values={
            'grade_A': ['good', 'bad'],
            'grade_B': ['good', 'bad'],
            'rank': ['A>B', 'B>A', 'A=B'],
        },
        model_keywords="psy-qw3-4b.pvp_sharegpt.0604.e1.25",
        system_prompt=elo_system_prompt_0528,
    )
    save_path = "/data/shi/gen/es_pvp.bonse_reply_user_question.vote3.jsonl"
    config_path = save_path.replace(".jsonl", ".json.config")
    counter = Counter()
    for idx, i in enumerate(tqdm(candidates)):
        unique_label = i['unique_label']
        msg_idx = unique_label['msg_idx']
        if msg_idx <= 12:
            continue
        if unique_label['pair_id'] not in pair_id2msc_dict:
            counter['pair_id not in pair_id2msc_dict'] += 1
            continue
        msc_dict = pair_id2msc_dict[unique_label['pair_id']][:unique_label['msg_idx']]
        msc_dict = msc_dict[-23:]
        pair_groups = gen_utils.shuffle_text2group(list(set(i['output'])), repeat=3, max_batch_size=2, min_batch_size=2)
        summaries = pair_id2summaries[unique_label['pair_id']]
        datetime_str = gen_utils.format_ts_ms_for_train(msc_dict[-1]['ts_ms'])
        msc_prompt = psychic_tool.build_msc_with_time_pass(msc_dict)
        strategy_definition = label2instruct_definition["A3.1"]

        for group in pair_groups[:max_group_num]:
            assert len(group) == 2
            text_a, text_b = group
            prompt = es_pvp_user_prompt.format(
                msc_prompt=msc_prompt,
                strategy_definition=strategy_definition,
                strategy_direction="reply user question",
                text_A=text_a,
                text_B=text_b
            )
            tasks.append(dict(unique_label=unique_label, prompt=prompt, texts=[text_a, text_b]))
        if idx % 100 == 0:
            cprint("now tasks lens: ", len(tasks))

    cprint(counter)
    cprint("tasks: ", len(tasks))
    input("continue to save file.")
    tools.save2json(gen_config, config_path, time_str="%m%d")
    tools.save2jsonl(tasks, save_path, time_str="%m%d")

def request_reward_api(api_url, msc_dict, texts):
    reward_req = {
        "user_id": "shiluan_dpo_test",
        "history": [
            {"from_user": item['from_user'], "msg": item['text'], "ts_ms": item['ts_ms']}
            for item in msc_dict
        ],
        "candidate": texts,
        "conversation_stage": 1,
    }
    response = requests.post(api_url, json=reward_req)
    resp = response.json()
    if resp['model_info'] != "DEV4":
        raise Exception("model_info != DEV4")
    return resp

@script.command("rank_candidates_by_reward_api")
@click.option("--debug", default=False)
def rank_candidates_by_reward_api(debug):
    path = "/data3/public/data/dpo_v8.4_candi/layer_reading.fold_recall_results.27k.jsonl"
    data = tools.load_jsonl(path)
    sft_data = tools.load_jsonl("/data3/public/data/sft_data.sum.v8.1.jsonl", max_size=1000 if debug else None)
    pair_id2conv = {i['info']['pair_id']: i['conversation'] for i in sft_data}
    # for item in tqdm(data):
    reward_api_urls = [
        "http://127.0.0.1:9100/api/v0/chat_rerank/",
        "http://127.0.0.1:9101/api/v0/chat_rerank/",
    ]
    for idx, i in enumerate(data):
        i['idx'] = idx

    def warp_func(item):
        pair_id = item['unique_label']['pair_id']
        msg_idx = item['unique_label']['msg_idx']
        if pair_id not in pair_id2conv:
            return
        msc_dict = pair_id2conv[pair_id][:msg_idx]

        reward_api_url = reward_api_urls[item['idx'] % len(reward_api_urls)]
        resp = request_reward_api(reward_api_url, msc_dict, item['output'])
        ranked_res = []
        for score, idx in zip(resp['ranked_score'], resp['ranked_idx']):
            text = item['output'][idx]
            ranked_res.append(dict(
                text=text,
                score=score,
                idx=idx,
            ))
        item['ranked_res'] = ranked_res
        item['conversation'] = pair_id2conv[pair_id]
        return item
    path = "./tmp/{}.ranked.jsonl".format(os.path.basename(path).split(".jsonl")[0])
    tools.execute_tasks_concurrently_for_item(data, warp_func, max_workers=4, append_path=path, append_time_str="")

@script.command("make_dpo_pair_by_ranked_candidates")
def make_dpo_pair_by_ranked_candidates():
    """对 rank_candidates_by_reward_api 的结果，进行dpo pair的构建"""
    path = tools.path_choose("./tmp/", "ranked.jsonl")
    name_for_show = os.path.basename(path).split(".jsonl")[0]
    data = tools.load_jsonl(path)
    pair_id2msg_idx2dpo_pairs = collections.defaultdict(lambda : collections.defaultdict(list))
    pair_id2conv = {}
    counter = Counter()
    for item in data:
        if not item:
            continue
        pair_id = item['unique_label']['pair_id']
        pair_id2conv[item['unique_label']['pair_id']] = item['conversation']
        msg_idx = item['unique_label']['msg_idx']
        pair_set = set()
        for idx in range(4):
            pair_score_diff = item['ranked_res'][idx]['score'] - item['ranked_res'][-idx-1]['score']
            if pair_score_diff <= 0.2:
                counter['pair_score_diff <= 0.2'] += 1
                continue
            dpo_pair = dict(
                chosen=item['ranked_res'][idx]['text'],
                rejected=item['ranked_res'][-idx-1]['text'],
                pair_type='reward_dev4 for pvp pair'
            )
            pair_set.add((dpo_pair['chosen'], dpo_pair['rejected']))

            pair_id2msg_idx2dpo_pairs[pair_id][msg_idx].append(dpo_pair)

        for i in range(len(item['ranked_res'])):
            chosen, reject = item['ranked_res'][i]['text'], item['ranked_res'][-i-1]['text']
            score_diff = item['ranked_res'][i]['score'] - item['ranked_res'][-i-1]['score']
            if (chosen, reject) in pair_set:
                continue
            if len(chosen) <= len(reject) and score_diff >= 0.3:
                dpo_pair = dict(
                    chosen=chosen,
                    rejected=reject,
                    pair_type='reward_dev4 for pvp pair | chosen < reject'
                )
                pair_set.add((chosen, reject))
                pair_id2msg_idx2dpo_pairs[pair_id][msg_idx].append(dpo_pair)

    dpo_data = []
    for pair_id, msg_idx2dpo_pairs in pair_id2msg_idx2dpo_pairs.items():
        dpo_samples = []
        for msg_idx, dpo_pairs in msg_idx2dpo_pairs.items():
            filtered_dpo_pairs = []
            for dpo_pair in dpo_pairs:
                if len(dpo_pair['chosen'].split()) - len(dpo_pair['rejected'].split()) > 10:
                    counter['skip chosen > reject 10 words'] += 1
                    continue

                if len(dpo_pair['chosen']) >= len(dpo_pair['rejected']):
                    counter['chosen >= rejected'] += 1
                else:
                    counter['chosen < rejected'] += 1
                filtered_dpo_pairs.append(dpo_pair)
            if not filtered_dpo_pairs:
                continue
            dpo_sample = dict(
                msg_idx=msg_idx,
                origin_text=pair_id2conv[pair_id][msg_idx]['text'],
                dpo_pairs=filtered_dpo_pairs,
                sample_reason=os.path.basename(path).split(".jsonl")[0]
            )
            dpo_samples.append(dpo_sample)


        if not dpo_samples:
            continue
        dpo_data.append(dict(
            conversation=pair_id2conv[pair_id],
            info=dict(
                pair_id=pair_id,
            ),
            dpo_samples=dpo_samples,
        ))

    tools.rich_print_counter(counter)
    input("check to save_data")
    tools.save2jsonl(dpo_data, "/tmp/{}.dpo_pairs.jsonl".format(name_for_show))


@backoff.on_exception(backoff.expo, Exception, max_time=60, max_tries=3)
def req_es_suggest(msc_dict, must_start_with=""):
    url = "http://192.168.12.226:8020/api/v0/es_suggest/"
    req = dict(
        msgs=msc_dict,
        log_id="test_es_api",
        user_id='test_user_id',
        star_id="test_es_api",
        star_name="test_es_api",
        style_id="test_es_api",
        must_start_with=must_start_with,
    )
    res = requests.post(url, json=req)
    return res.json()

# 回应用户问题的dpo数据，但是用es_pvp 组
@script.command("make_reply_user_question_tasks")
@click.option("--repeat_count", default=4)
def make_reply_user_question_tasks(repeat_count):

    # data = tools.load_jsonl("./data/reply_user_question_filter_candidates_58k.jsonl")
    data = tools.load_jsonl("/tmp/interpret_stage_normal_distribution_v2.round1.candi_result.m489.jsonl.0910")

    counter = Counter()

    # sft_data = tools.load_pkl("/data3/public/data/sft_data.sum.v8.1.with_sum.pkl")
    base_data = tools.load_jsonl("/data3/public/data/v6_v8_src/base_train.sum.v8.jsonl")
    pair_id2sft_data = {i['info']['pair_id']: i for i in base_data}
    tasks = []

    random.shuffle(data)
    for item in tqdm(data[:]):
        pair_id = item['unique_label']['pair_id']
        if pair_id not in pair_id2sft_data:
            counter['pair_id not in pair_id2sft_data'] += 1
            continue
        msc_dict = pair_id2sft_data[pair_id]['conversation']
        msg_idx = item['unique_label']['msg_idx']
        msc_dict = msc_dict[:msg_idx][-23:]

        # if item['unique_label']['attr']['position'] == 'origin':
        #     if msc_dict[-1]['from_user']:
        #         counter['origin last is user'] += 1
        #     else:
        #         counter['origin last not user'] += 1

        msc_prompt = psychic_tool.build_msc_with_time_pass(msc_dict)
        time_desc = tools.format_ts_ms_for_train(msc_dict[-1]['ts_ms'])

        # counter[item['unique_label']['attr']['position']] += 1

        # 固定
        strategy_definition = label2instruct_definition["A3.1"]
        strategy_direction = "reply user question"

        # cprint(msc_dict[-5:])
        # cprint("===")
        # while True:
        #     es_sug_res = req_es_suggest(msc_dict, must_start_with="")
        #     cprint("strategy: ", es_sug_res['now_predict'])
        #     es_replys = [i['text'] for i in es_sug_res['msgs']]
        #     cprint(es_replys)
        #     import pdb;pdb.set_trace()
        #     strategy_direction = es_sug_res['now_predict']['strategy']
        #     cprint("===")

        output = item['output']
        random.shuffle(output)
        output = output[:15]

        group_texts = gen_utils.shuffle_text2group(output, repeat=repeat_count, max_batch_size=6, min_batch_size=4)
        for texts in group_texts:
            text_list = "\n".join([f"<text>{i}</text>" for i in texts])
            prompt = normal_list_pvp_user_prompt_v2.format(
                time_desc=time_desc,
                msc_prompt=msc_prompt,
                # strategy_definition=strategy_definition,
                # strategy_direction=strategy_direction,
                text_list=text_list,
            )
            old_info = deepcopy(item['unique_label'])
            tasks.append(
                dict(
                    prompt=prompt.strip(),
                    text_group=texts,
                    origin_texts=output,
                    **old_info
                )
            )

    tools.rich_print_counter(counter)
    input("continue to save data")
    gen_config = dict(
        gen_type="list_of_dict",
        require_keys=['text', 'grade'],
        key2vaild_values={
            'grade': ['good', 'bad'],
        },
        model_keywords="qwq",
        system_prompt=pvp_rank_system_prompt_0718,
    )

    gen_config_pvp_distil = dict(
        gen_type="list_of_dict",
        require_keys=['text', 'grade'],
        key2vaild_values={
            'grade': ['good', 'bad'],
        },
        model_keywords="qw3.1.7b.pvp.0911.sft/",
        system_prompt=pvp_rank_system_prompt_0718_shortened,
    )

    tools.save2jsonl(tasks, "/data/shi/gen/reply_user_question.dpo_tasks.jsonl", time_str="%m%d")
    tools.save2json(gen_config_pvp_distil, "/data/shi/gen/normal_pvp_0718.json.config", time_str="%m%d")
    tools.save2json(gen_config, "/data/shi/gen/normal_pvp_0718.by_qwq.json.config", time_str="%m%d")

class ResponseItem(TypedDict):
    text: str
    grade: str

class pvp_list_vote_schema(BaseModel):
    pair_id: str
    msg_idx: int
    res: list[ResponseItem]
    text_group: list[str]


def find_most_similar_text(text, target_texts, threshold=0.8):
    most_similar_text = text
    most_similar_similarity = 0
    for existing_text in target_texts:
        similarity = difflib.SequenceMatcher(None, text, existing_text).ratio()
        if similarity > most_similar_similarity and similarity > threshold:
            most_similar_similarity = similarity
            most_similar_text = existing_text
    return most_similar_text

@script.command("make_dpo_data_by_pvp_rank_vote_list")
def make_dpo_data_by_pvp_rank_vote_list():
    def get_expected_score(rating_a, rating_b):
        """计算预期胜率，基于ELO算法"""
        return 1 / (1 + 10 ** ((rating_b - rating_a) / 400))

    def calculate_elo_change(rating_a, rating_b, expected_a, actual_a, k=32):
        """计算ELO分数变化
        
        Args:
            rating_a: 选手A的当前rating
            rating_b: 选手B的当前rating
            expected_a: 选手A的预期胜率
            actual_a: 选手A的实际得分(1表示胜，0表示负)
            k: K因子，控制得分变化幅度
        
        Returns:
            tuple: (new_rating_a, new_rating_b)
        """
        expected_b = 1 - expected_a
        new_rating_a = rating_a + k * (actual_a - expected_a)
        new_rating_b = rating_b + k * ((1 - actual_a) - expected_b)
        return new_rating_a, new_rating_b

    # path = "/data/shi/gen/reply_user_question.dpo_tasks.jsonl.0828.done"
    path = "/data/shi/gen/normal_pvp_0718.dpo_tasks.jsonl.0910.done"
    path = "/data/shi/gen/normal_pvp_0718.dpo_tasks.jsonl.0910.done.qwq32b"
    path = "/data/shi/gen/normal_pvp_0718.dpo_tasks.jsonl.0910.done.1.7b"
    data = []
    counter = Counter()
    for i in tools.yield_jsonl(path):
        try:
            item = pvp_list_vote_schema.model_validate(i)
            data.append(i)
            counter['success'] += 1
        except Exception as e:
            cprint(e)
            counter['error'] += 1
    tools.rich_print_counter(counter, "符合规范的数据数量")
    
    counter = Counter()
    
    # 处理pvp vote数据，构建elo排名
    unique_id2text2elo = collections.defaultdict(lambda: collections.defaultdict(float))
    unique_id2text2vote_count = collections.defaultdict(lambda: collections.defaultdict(int))
    
    for item in tqdm(data, desc="processing pvp votes"):
        pair_id = item['pair_id']
        msg_idx = item['msg_idx']
        unique_id = f"{pair_id}_{msg_idx}"
        
        texts = item['text_group']
        votes = item['res']
        for vote in votes:
            if vote['text'] not in texts:
                fix_text = find_most_similar_text(vote['text'], texts, threshold=0.8)
                vote['text'] = fix_text
        
        text2elo = collections.defaultdict(lambda: 1000.0)
        
        ranked_texts = votes
        for i in range(len(ranked_texts)):
            for j in range(i + 1, len(ranked_texts)):
                winner = ranked_texts[i]['text']
                loser = ranked_texts[j]['text']
                
                # 获取当前elo分数
                winner_elo = text2elo[winner]
                loser_elo = text2elo[loser]
                
                # 计算预期胜率
                expected_winner = get_expected_score(winner_elo, loser_elo)
                
                # 实际结果：胜者得1分，败者得0分
                actual_winner = 1.0
                
                # 计算新的elo分数
                new_winner_elo, new_loser_elo = calculate_elo_change(
                    winner_elo, loser_elo, expected_winner, actual_winner
                )
                
                # 更新分数
                text2elo[winner] = new_winner_elo
                text2elo[loser] = new_loser_elo
                
                # 记录投票次数
        for vote in votes:
            unique_id2text2vote_count[unique_id][vote['text']] += 1
        
        # 保存最终的elo分数
        for text, elo in text2elo.items():
            unique_id2text2elo[unique_id][text] = elo
    
    rank_min_count = 3  # 最少投票次数
    score_gap_threshold = 120  # elo分数差距阈值
    
    pair_id2msg_idx2dpo_pairs = collections.defaultdict(lambda: collections.defaultdict(list))
    
    elo_gaps = []
    for unique_id, text2elo in unique_id2text2elo.items():
        text2vote_count = unique_id2text2vote_count[unique_id]
        
        # 过滤投票次数不足的文本
        valid_texts = []
        for text, elo in text2elo.items():
            if text2vote_count[text] >= rank_min_count:
                valid_texts.append((text, elo))
            else:
                counter['text 比较次数 < {}'.format(rank_min_count)] += 1
        
        if len(valid_texts) < 2:
            continue
            
        # 按elo分数排序
        valid_texts.sort(key=lambda x: x[1], reverse=True)
        
        # 构建DPO pairs
        pair_id, msg_idx = unique_id.split("_")
        msg_idx = int(msg_idx)
        
        used_texts = set()
        for i in range(len(valid_texts)):
            chosen_text, chosen_elo = valid_texts[i]
            if chosen_text in used_texts:
                continue
            for j in range(i+1, len(valid_texts)):
                rejected_text, rejected_elo = valid_texts[j]
                if rejected_text in used_texts:
                    continue
                
                if chosen_elo - rejected_elo >= score_gap_threshold:
                    diff = len(chosen_text.split()) - len(rejected_text.split())
                    if abs(diff) > 15:
                        continue
                    counter['chosen > rejected {}'.format(diff>0)] += 1
                    dpo_pair = dict(
                        chosen=chosen_text,
                        rejected=rejected_text,
                        pair_type="pvp vote by elo ranking",
                        pair_score_gap=chosen_elo - rejected_elo,
                    )
                    used_texts.add(chosen_text)
                    used_texts.add(rejected_text)
                    elo_gaps.append(chosen_elo - rejected_elo)
                    counter['dpo_pair'] += 1
                    pair_id2msg_idx2dpo_pairs[pair_id][msg_idx].append(dpo_pair)
                    if len(used_texts) > 5:
                        break

    tools.display_distribution(elo_gaps, "elo_gaps")
    tools.rich_print_counter(counter)
    input("check distribution of elo_gaps")

    # sft_data = tools.load_jsonl("/data3/public/data/sft_data.sum.v8.1.jsonl.with_sum")
    # base_data = tools.load_jsonl("/data3/public/")
    base_data = tools.load_jsonl("/data3/public/data/v6_v8_src/base_train.sum.v8.jsonl")
    pair_id2items = {i['info']['pair_id']: i for i in base_data}
    
    dpo_data = []
    dpo_pairs_count = 0
    dpo_ctxs_count = 0
    
    for pair_id, msg_idx2dpo_pairs in pair_id2msg_idx2dpo_pairs.items():
        if pair_id not in pair_id2items:
            continue
            
        base_dict = pair_id2items[pair_id]
        conv = base_dict['conversation']
        dpo_samples = []
        
        for msg_idx, dpo_pairs in msg_idx2dpo_pairs.items():
            if not dpo_pairs:
                continue
                
            dpo_sample = dict(
                msg_idx=msg_idx,
                origin_text=conv[msg_idx]["text"],
                dpo_pairs=dpo_pairs,
                sample_reason="pvp vote by elo ranking",
            )
            dpo_samples.append(dpo_sample)
            dpo_pairs_count += len(dpo_pairs)
            dpo_ctxs_count += 1
        
        if dpo_samples:
            dpo_item = dict(
                conversation=conv,
                info=dict(pair_id=pair_id),
                dpo_samples=dpo_samples,
            )
            dpo_data.append(dpo_item)
    
    save_file_name = os.path.basename(path).replace(".done", "").replace(".jsonl", "") + ".dpo_data.jsonl"
    # 保存最终DPO数据
    tools.save2jsonl(dpo_data, "/tmp/" + save_file_name)
    
    cprint("="*50)
    cprint("DPO数据构建完成:")
    cprint(f"总pair数量: {len(dpo_data)}")
    cprint(f"总ctx数量: {dpo_ctxs_count}")
    cprint(f"总DPO pairs数量: {dpo_pairs_count}")
    cprint("="*50)


# 调整一下回应用户问题的ctx踩点
@script.command("temp_adjust_reply_user_dpo_ctx")
def temp_adjust_reply_user_dpo_ctx():

    dpo_data = tools.load_jsonl("/tmp/reply_user_question.dpo_pairs.by_pvp_vote.jsonl.0901")
    new_sample_pos = tools.load_jsonl("./tmp/reply_user_question_filter_candidates_47k.jsonl")
    all_sample_ctx_ids = set()
    for i in new_sample_pos:
        all_sample_ctx_ids.add(i['unique_label']['pair_id'] + "_" + str(i['unique_label']['msg_idx']))
    filtered_dpo_data = []
    for i in dpo_data:
        pair_id = i['info']['pair_id']
        ok_samples = []
        for j in i['dpo_samples']:
            ctx_id = pair_id + "_" + str(j['msg_idx'])
            if ctx_id in all_sample_ctx_ids:
                ok_samples.append(j)
        i['dpo_samples'] = ok_samples
        if ok_samples:
            filtered_dpo_data.append(i)
    tools.save2jsonl(filtered_dpo_data, "./tmp/reply_user_question.dpo_pairs.by_pvp_vote.jsonl.filter_ctx.jsonl", time_str="%m%d")


@script.command('format_normal_pvp_dpo_data')
def format_normal_pvp_dpo_data():
    """es 做数据的pvp think 模型, 从qwq32b 蒸馏到8b左右的量级上"""
    path = "/data/shi/gen/normal_pvp_0718.dpo_tasks.jsonl.0910.done"
    data = tools.load_jsonl(path)

    counter = Counter()
    lens = []
    openai_dataset_shortened = []
    for i in tqdm(data):
        if len(i['think'].split()) < 20 and len(i['think']) < 20:
            cprint(i['think'])
            counter['think len < 20'] += 1
            continue
        if "排序" not in i['think']:
            counter['排序 not in think'] += 1
            continue
        if len(i['think']) > 3000:
            counter['think len > 3000'] += 1
            continue
        lens.append(len(i['think']))

        texts = i['text_group']
        votes = i['res']
        text_not_match = False
        for vote in votes:
            if vote['text'] not in texts:
                fix_text = find_most_similar_text(vote['text'], texts, threshold=0.8)
                vote['text'] = fix_text
            if vote['text'] not in texts:
                text_not_match = True
                break

        if text_not_match:
            counter['text not match'] += 1
            continue

        openai_dataset_shortened.append(dict(
            conversations=[
                {"role": "system", "content": pvp_rank_system_prompt_0718_shortened},
                {"role": "user", "content": i['prompt'].strip()},
                {"role": "assistant", "content": i['think'] + "</think>\n\n" + json.dumps(i['res'], indent=4, ensure_ascii=False)},
            ],
        ))
    tools.rich_print_counter(counter)
    tools.display_distribution(lens)
    tools.save2jsonl(openai_dataset_shortened, "./release_data/pvp_finetune.0718.openai.jsonl")


@script.command("find_much_people_ctx")
@click.option("--debug", default=False)
def find_much_people_ctx(debug):
    """找语料中的多人对话场景，三者问题等等"""

    file_path = "/data3/public/data/sft_data.sum.v8.1.jsonl.with_sum"
    data = tools.yield_jsonl(file_path)

    many_people_pair_ids = []

    counter = Counter()
    for item in data:
        if not item['summaries']:
            continue
        if len(item['summaries'][0]['summary']['others_profiles']) > 1:
            many_people_pair_ids.append(item['info']['pair_id'])
            lens = len(item['summaries'][0]['summary']['others_profiles'])
            counter[lens] += 1

    tools.rich_print_counter(counter)
    tools.save2jsonl(many_people_pair_ids, "./tmp/many_people_pair_ids.jsonl")

if __name__ == "__main__":
    script()