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
import numpy as np
import re

import requests
from tqdm import tqdm, trange

from pytools.tools import cprint, console
from pytools import tools, psychic_tool, gen_utils
from pytools.deduplicate_text import levenshtein_dist_rate

from template.ctx_label import advisor_label_system_prompt_en_for_train, user_prompt_template_en_for_extract_train, elo_system_prompt_0528, emotion_support_strategy_predict_prompt
from template.ctx_label import es_predict_line_user_prompt, es_gen_reply_system_prompt, es_gen_reply_user_prompt, label2instruct_definition, es_pvp_user_prompt, es_label2words_interval, start_with_template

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

def format_ts_ms_for_train(ts_ms):
    import datetime

    dt_object = datetime.datetime.fromtimestamp(ts_ms / 1e3)
    format_str = dt_object.strftime("%Y-%m-%d %H:%M:%S")
    return format_str

def get_summary_desc(msg_idx, summaries):
    if not summaries:
        return "This is a new conversation, no summary."
    target_summary = None
    for s in summaries:
        # if s['start_idx'] <= msg_idx <= s['end_idx']:
        if msg_idx >= s['end_idx']:
            target_summary = s
    if not target_summary:
        return "This is a new conversation, no summary."
    sum = deepcopy(target_summary['summary'])
    for i in sum['others_profiles']:
        del i['idx']
    sum['overall_summary'] = sum['level_summary']['overall_detail_summary']
    save_keys = ['user_profile', 'others_profiles', 'user_summary', 'overall_summary']
    final_sum = {k: sum[k] for k in save_keys}
    return json.dumps(final_sum, ensure_ascii=False, indent=4)

# 从语料中构造提取任务数据，两种 1种是给qwq做生产的，2中是从蒸馏模型中海量提取的
@script.command("gen_corpus")
@click.option("--debug", default=False)
@click.option("--min_words", default=20)
@click.option("--max_words", default=60)
@click.option("--train_format", default=False, type=bool) # train_format 从语料中提取大量的数据，而不出只提取优质订单的
def gen_corpus(debug, min_words, max_words, train_format):
    from transformers import AutoTokenizer
    # min_continue_speak 顾问至少连续说几句话
    from template.ctx_label import user_prompt_template, format_template, user_prompt_template_en, format_template_en_v2,  user_prompt_template_en_for_extract_train, advisor_label_system_prompt_en_for_train
    file_path = "/data2/public/data/sft_data.sum.v8.1.jsonl"
    pair_id2standard_summary = gen_utils.load_pair_id2summary()
    best_order_ids_path = "/tmp/good_order_ids_sub2.json.0521"
    bset_order_ids = set(tools.load_json(best_order_ids_path))

    pair_id2sft_msg_idxs = collections.defaultdict(list)
    sft_data = tools.load_jsonl(file_path)
    for i in sft_data:
        for k in i['sft_samples']:
            pair_id2sft_msg_idxs[i['info']['unique_id']].append(k['msg_idx'])
        pair_id = i['info']['pair_id']
        if pair_id in pair_id2standard_summary and not i['summaries']:
            i['summaries'] = pair_id2standard_summary[pair_id]

    target_data = []
    advisor_reply_msc_lens = []
    for item in tqdm(sft_data):
        continue_speak_count = 0
        conv = item['conversation']
        order_start_idx = 0
        continue_speak_msc_lens = 0
        for msg_idx, msc in enumerate(conv[8:-1], 8):
            # if msc['order_id'] not in bset_order_ids and not train_format:
            #     continue_speak_count = 0
            #     continue_speak_msc_lens = 0
            #     continue

            if msc['from_user'] == False:
                continue_speak_count += len(msc['text'].split())
                continue_speak_msc_lens += 1
            else:
                continue_speak_count = 0
                continue_speak_msc_lens = 0
            
            if conv[msg_idx]['order_id'] == conv[msg_idx+1]['order_id']:
                order_start_idx += 1
            else:
                order_start_idx = 0
            

            if min_words <= continue_speak_count and conv[msg_idx+1]['from_user'] == True:
                msc = conv[max(0, msg_idx-23-continue_speak_msc_lens): msg_idx-continue_speak_msc_lens+1]

                if train_format:
                    reply_msg_idxs = list(range(msg_idx-continue_speak_count+1, msg_idx+1))
                    if not (set(reply_msg_idxs) & set(pair_id2sft_msg_idxs[item['info']['unique_id']])):
                        continue_speak_count = 0
                        continue_speak_msc_lens = 0
                        continue
                advisor_reply_msc = conv[msg_idx-continue_speak_msc_lens+1: msg_idx+1]

                pop_msc_count = 0
                while msc and msc[-1]['from_user'] == False:
                    pop_msc_count += 1
                    advisor_reply_msc.insert(0, msc.pop())

                if pop_msc_count > 0:
                    cprint("从ctx中pop出了{}句顾问的话到回复中".format(pop_msc_count))
                if len(advisor_reply_msc) > 10:
                    continue_speak_count = 0
                    continue_speak_msc_lens = 0
                    continue

                advisor_reply_msc_lens.append(len(advisor_reply_msc))

                summary_desc = get_summary_desc(msg_idx, item['summaries'])
                msc_xml = psychic_tool.build_msc_prompt_by_msc_dict(msc)
                advisor_reply_msc_xml = psychic_tool.build_msc_prompt_by_msc_dict(advisor_reply_msc)

                datetime_str = format_ts_ms_for_train(conv[msg_idx]['ts_ms'])
                if not train_format:
                    user_prompt = user_prompt_template_en.format(
                        summary=summary_desc,
                        datetime=datetime_str,
                        msc_xml=msc_xml.strip(),
                        advisor_reply=advisor_reply_msc_xml.strip(),
                    ) + format_template_en_v2
                else:
                    user_prompt = user_prompt_template_en.format(
                        summary=summary_desc,
                        datetime=datetime_str,
                        msc_xml=msc_xml.strip(),
                        advisor_reply=advisor_reply_msc_xml.strip(),
                    )
                    user_prompt = user_prompt.split("The meanings", 1)[0] + user_prompt_template_en_for_extract_train

                target_data.append(dict(
                    info=item['info'],
                    msg_idx=msg_idx,
                    prompt=user_prompt,
                ))

                continue_speak_count = 0
                continue_speak_msc_lens = 0

    # render completion prompt
    return
    # 下面这个要改一下的，搞错了
    for i in tqdm(target_data, desc='render prompt'):
        i['formated_prompt'] = gen_utils.gen_formated_prompt(
            i['prompt'],
            advisor_label_system_prompt_en_for_train, 
            "/data2/public/shiluan_models/psy-l3.1-8b.full.es_predict.v1.1.e1/",
            "llama3"
        )
        del i['prompt']

    tools.display_distribution(advisor_reply_msc_lens)
    input("check")
    save_path = "/tmp/shiluan_gen_tasks/es.extract.jsonl" if train_format else "/tmp/ctx_label_corpus_en.jsonl"
    tools.save2jsonl(target_data, save_path, time_str="%m%d")

    # oss://psychic-ai/llm/es/psy-qw3-4b.sft.emotion_strategy.extract.250527.e1.5
    gen_config = {
        "type": "completions", #"/chat/completions",
        "require_keys": ['Strategy', 'Primary_label', 'Secondary_label'],
        "key2vaild_values": {
            "Primary_label": ['A1', "A2", "A3", "A4", "A5", "A6"],
            "Secondary_label": ['A1.1', 'A1.2', 'A1.3', 'A1.4', 'A1.5', 'A2.1', 'A2.2', 'A2.3', 'A2.4', 'A2.5', 'A3.1', 'A3.2', 'A4.1', 'A4.2', 'A5.1', 'A5.2', 'A5.3', 'A6.1'],
        },
        "gen_type": "dict",
        "system_prompt": advisor_label_system_prompt_en_for_train,
        "model_keywords": "psy-qw3-4b.sft.emotion_strategy.extract",
    }
    tools.save2json(gen_config, "/tmp/shiluan_gen_tasks/es.extract.json.config", time_str="%m%d")


def check_predict_gen_func(item, val):
    # cprint("raw response", val)
    think_part = val.split("</think>")[0]
    res = tools.extract_json_from_response(val)
    require_keys = ['Strategy', 'Primary_label', 'Secondary_label']
    primary_label_values = ['A1', "A2", "A3", "A4", "A5", "A6"]
    seconde_label_values = ['A1.1', 'A1.2', 'A1.3', 'A1.4', 'A1.5', 'A2.1', 'A2.2', 'A2.3', 'A2.4', 'A2.5', 'A3.1', 'A3.2', 'A4.1', 'A4.2', 'A5.1', 'A5.2', 'A5.3', 'A6.1']
    for i in res:
        for k in require_keys:
            if k not in i:
                raise Exception(f"json error, {k} not in {i}")
        if i['Primary_label'] not in primary_label_values:
            raise Exception(f"primary_label error, {i['Primary_label']}")
        if i['Secondary_label'] not in seconde_label_values:
            raise Exception(f"secondary_label error, {i['Secondary_label']}")
    return dict(res=res, think=think_part)

@script.command("gen")
@click.option("--train_format", default=False, type=bool)
@click.option("--debug_check_lens", default=0, type=int)
def gen(train_format, debug_check_lens):
    from template.ctx_label import advisor_label_system_prompt, advisor_label_system_prompt_en, advisor_label_system_prompt_en_for_train

    path = tools.path_choose("/tmp", "ctx_label_corpus")
    data = tools.load_jsonl(path)

    pair_id2sft_msg_idxs = collections.defaultdict(list)
    sft_data = tools.load_jsonl("/data2/public/data/sft_data.sum.v8.1.jsonl")
    for i in sft_data:
        for k in i['sft_samples']:
            pair_id2sft_msg_idxs[i['info']['unique_id']].append(k['msg_idx'])


    if not train_format:
        urls = tools.auto_find_depoly_urls("qwq")
    else:
        urls = tools.auto_find_depoly_urls("emotion_strategy_extract.4B.v0.lora.r64.e1")
    assert len(urls) > 0, "no match url for qwq"

    def warp_func(item):
        sys_prompt = advisor_label_system_prompt_en if not train_format else advisor_label_system_prompt_en_for_train
        item = gen_utils.req_vllm_api_pipeline(item, check_predict_gen_func, urls, system_prompt=sys_prompt, temperature=0.6)
        return item

    save_path = path.replace("/tmp", "./save")
    done_path = save_path + ".done"
    done_path = "./save/ctx_label_corpus_en.extract.jsonl.0526.done"
    if os.path.exists(done_path):
        done_prompts = set([i['prompt'] for i in tools.load_jsonl(done_path)])
    else:
        done_prompts = set()

    counter = collections.Counter()
    # filter
    todo_data = []
    for i in data:
        if i['prompt'] in done_prompts:
            counter["done"] += 1
            continue
        base_msg_idx = i['msg_idx'] # 有几句顾问的话就往前扣几句
        advisor_msgs_lens = len(i['prompt'].split("<advisor_reply>")[1].split("</advisor_reply>")[0].split("Advisor:"))
        all_msg_idxs = list(range(base_msg_idx-advisor_msgs_lens, base_msg_idx+1))
        sft_msg_idxs = pair_id2sft_msg_idxs[i['info']['unique_id']]
        if set(all_msg_idxs) & set(sft_msg_idxs):
            todo_data.append(i)
        else:
            counter['not_sft_samples'] += 1
    cprint(counter)
    cprint("todo data len: ", len(todo_data))
    input("check")

    for k in random.choices(todo_data, k=debug_check_lens):
        cprint("start debug check")
        res = warp_func(k)
        cprint(res['res']['res'])
        import pdb;pdb.set_trace()

    tools.execute_tasks_concurrently_for_item(
        todo_data,
        warp_func,
        max_workers=len(urls)*30,
        timeout=20,
        append_path=save_path+".done",
        append_time_str="",
    )

# 蒸馏模型的结果，check一下
@script.command("gen_finetune_result")
def gen_finetune_result():
    # test_file_path = "../finetune/data/dataset/emotion_support_strategy.test.jsonl"
    test_file_path = "./release_data/es_predict.test.jsonl"
    test_data = tools.load_jsonl(test_file_path)
    tasks = []
    system_prompt = test_data[0]['conversations'][0]['value']
    for item in test_data:
        raw_resp = item['conversations'][-1]['value']
        tasks.append(dict(
            prompt = item['conversations'][1]['value'],
            raw_resp = raw_resp,
        ))
    
    urls = tools.auto_find_depoly_urls("psy-qw3-4b.sft")
    def check_func(item, val):
        res =  tools.extract_json_from_response(val)
        if not res:
            raise ValueError("json error")
        return res

    def warp_func(item):
        all_res = []
        res = gen_utils.req_vllm_api_pipeline(item, check_func, urls, system_prompt=system_prompt, temperature=0.6, max_completion_tokens=300)
        all_res.append(res['res'])
        res = gen_utils.req_vllm_api_pipeline(item, check_func, urls, system_prompt=system_prompt, temperature=0.8, max_completion_tokens=300)
        all_res.append(res['res'])
        del res['res']
        res['all_res'] = all_res
        return res

    for k in random.choices(tasks, k=2):
        res = warp_func(k)
        cprint(res['all_res'])
        import pdb;pdb.set_trace()

    res = tools.execute_tasks_concurrently_for_item(
        tasks,
        warp_func,
        max_workers=len(urls)*30,
        timeout=30,
        append_path=test_file_path+".done",
    )

def check_extract_result(prompt, response):
    # return : is_ok, error_msg
    if not response:
        return False, "not found result"

    # 检测每个value是否为全英文
    if any('\u4e00' <= char <= '\u9fff' for char in str(response)):
        return False, "contains chinese characters"

    advisor_reply = prompt.split("<advisor_reply>")[1].split("</advisor_reply>")[0]
    advisor_reply = advisor_reply.replace("Advisor: ", "")
    reply_words = advisor_reply.split(" ")
    merged_texts = ""
    primary_label_values = ['A1', "A2", "A3", "A4", "A5", "A6"]
    seconde_label_values = ['A1.1', 'A1.2', 'A1.3', 'A1.4', 'A1.5', 'A2.1', 'A2.2', 'A2.3', 'A2.4', 'A2.5', 'A3.1', 'A3.2', 'A4.1', 'A4.2', 'A5.1', 'A5.2', 'A5.3', 'A6.1']
    for k in response:
        if not isinstance(k['Strategy'], str):
            return False, "strategy is not str"
        # if len(k['Strategy'].split()) > 15 or len(k['Strategy'].split()) < 4:
        #     return False, "strategy length > 15 or < 4"
        # if len(k['Strategy'].split()) <= 4 and random.random() < 0.5:
        #     return False, "strategy length <= 4"
        merged_texts += k['Merged_reply']
        if k['Primary_label'] not in primary_label_values:
            return False, "primary_label error"
        if k['Secondary_label'] not in seconde_label_values:
            return False, "secondary_label error"
    if abs(len(merged_texts.split(" ")) - len(reply_words)) > 10:
        tools.append2jsonl(dict(
            prompt=prompt,
            response=response,
        ), "/tmp/debug_check.jsonl")
        return False, "merged_texts length error"
    return True, ""

@script.command("es_strategy_extract_dataset")
def es_strategy_extract_dataset():
    from template.ctx_label import advisor_label_system_prompt_en_for_train, user_prompt_template_en_for_extract_train
    path = "./save/ctx_label_corpus_en.jsonl.0523.done"
    datas = tools.load_jsonl(path)
    train_items = []
    counter = collections.Counter()
    strategy_lens = []
    all_ss = []
    for i in datas:
        is_ok, error_msg = check_extract_result(i['prompt'], i['res']['res'])
        if not is_ok:
            counter[error_msg] += 1
            continue
        for k in i['res']['res']:
            strategy_lens.append(len(k['Strategy'].split()))
            all_ss.append(k['Strategy'])
        prompt = i['prompt'].split("</advisor_reply>")[0] + "<advisor_reply>\n" + user_prompt_template_en_for_extract_train
        system_prompt = advisor_label_system_prompt_en_for_train
        response = "```json\n" + json.dumps(i['res']['res'], ensure_ascii=False, indent=4) + "\n```"
        think = i['res']['think'].strip()

        train_items.append(dict(
            conversations=[
                {"from": "human", "value": prompt.strip()},
                {"from": "gpt", "value": f"<think>\n{think}\n</think>\n{response}"},
            ],
            system=system_prompt,
            tools=None,
        ))
    cprint(counter) 
    tools.display_distribution(strategy_lens)
    all_ss.sort(key=lambda x: len(x.split()))
    tools.save2jsonl(all_ss, "/tmp/debug_ss.jsonl")
    tools.save2jsonl(train_items, "./release_data/emotion_strategy.extract.train.jsonl")

forbid_tag = ['A1.1', "A1.2", "A1.5", "A1.3", "A5.3", "A6.1"] + ["A5.2"]
# 指令遵循策略输出数据
@script.command("build_sft_data")
@click.option("--debug", default=False)
def build_sft_data(debug):
    from template.ctx_label import label2instruct_definition, strategy_instruct_format, label2simple_zh

    file_path = "/data2/public/data/sft_data.sum.v8.1.jsonl"
    pair_id2standard_summary = gen_utils.load_pair_id2summary()
    sft_data = tools.load_jsonl(file_path)
    for i in sft_data:
        pair_id = i['info']['pair_id']
        if pair_id in pair_id2standard_summary and not i['summaries']:
            i['summaries'] = pair_id2standard_summary[pair_id]

    unique_id2msc_dict = {i['info']['unique_id']: i['conversation'] for i in sft_data}
    # done_tag_data = tools.load_jsonl("./save/ctx_label_corpus_en.extract.jsonl.0526.done")
    done_tag_data = tools.load_jsonl("./save/es.extract.jsonl.0610.done", max_size=10000 if debug else None)
    unique_id2instruct_samples = collections.defaultdict(list)
    counter = Counter()
    label2counter = Counter()
    label2lens = collections.defaultdict(list)
    label2strategy_lens = collections.defaultdict(list)

    unique_id2droped_samples = collections.defaultdict(list)

    need_to_rewrite_texts = []

    def handle_each_done_tag_data(i):
        unique_id = i['info']['unique_id']
        msc_dict = unique_id2msc_dict[i['info']['unique_id']]
        base_msg_idx = i['msg_idx']
        advisor_reply_lens = len(i['prompt'].split("<advisor_reply>")[1].split("</advisor_reply>")[0].split("Advisor:")) - 1
        msgs = [[base_msg_idx-advisor_reply_lens + j + 1, k['text']] for j, k in enumerate(msc_dict[base_msg_idx-advisor_reply_lens+1:base_msg_idx+1])]
        assert msc_dict[msgs[0][0]]['text'] == msgs[0][1]
        assert len(msgs) == advisor_reply_lens
        start_msg_idx = msgs[0][0]

        if base_msg_idx >= 23 and "profile" not in i['prompt']:
            counter['not found summary']
            return

        for k, strategy in enumerate(i['res']):
            instruction = strategy_instruct_format.format(
                strategy_definition=label2instruct_definition[strategy['Secondary_label']],
                strategy_direction=strategy['Strategy'],
            )
            if k==0:
                true_idx = start_msg_idx + k
            else:
                true_idx = -1
                prev_text = i['res'][k-1]['Merged_reply']
                for (m_idx, text) in msgs:
                    if levenshtein_dist_rate(text, prev_text, 0.9) > 0.9:
                        true_idx = m_idx + 1
                    elif levenshtein_dist_rate(text, prev_text.split(".")[-1], 0.9) > 0.9:
                        true_idx = m_idx + 1
                    else:
                        pass

            if true_idx == -1:
                counter['not found msg_idx'] += 1 
                continue
            
            if strategy['Secondary_label'] in forbid_tag:
                counter['forbid tag'] += 1
                continue

            if "Merged_reply" not in strategy:
                counter['not found Merged_reply'] += 1
                continue

            merged_reply = strategy['Merged_reply']

            merged_reply = merged_reply.replace("...", "").replace("\n", "")
            merged_reply = merged_reply.replace("…", "")
            if "advisor" in merged_reply.lower():
                counter['advisor in reply']
                continue

            into_trash = False
            excpet_min_words, except_max_words = es_label2words_interval[strategy['Secondary_label']]
            merged_reply_words = len(merged_reply.split())
            if merged_reply_words <= excpet_min_words:
                counter[f'{strategy["Secondary_label"]} merged_reply_words < {excpet_min_words}'] += 1
                into_trash = True
            if merged_reply_words >= except_max_words:
                if merged_reply_words <= except_max_words*1.2 and random.random() < 0.5:
                    into_trash = True
                else:
                    into_trash = True

            if not into_trash:
                label2strategy_lens[strategy['Secondary_label']].append(len(strategy['Strategy'].split()))

            if not into_trash and (has_long_unbroken_text(merged_reply, max_words=20) is True):
                need_to_rewrite_texts.append(merged_reply)

            target_collections = unique_id2instruct_samples if not into_trash else unique_id2droped_samples
            target_collections[unique_id].append(dict(
                    msg_idx=true_idx,
                    origin_text=msc_dict[true_idx]['text'],
                    rw_text=merged_reply,
                    instruction=instruction.strip(),
                    sample_reason=f'{label2simple_zh[strategy["Secondary_label"]]} - {strategy["Secondary_label"]}',
                )
            )
            if not into_trash:
                label2counter[strategy['Secondary_label']] += 1
                label2lens[strategy['Secondary_label']].append(len(strategy['Merged_reply'].split()))

    handle_each_done_tag_data(done_tag_data[0])
    tools.execute_tasks_concurrently_for_item(
        done_tag_data[1:],
        func=handle_each_done_tag_data,
        max_workers=10,
    )

    cprint("filter counter")
    cprint(counter)
    print_label_count_and_label_lens_display(label2counter, label2lens, "原始分布")
    print_label_count_and_label_lens_display(label2counter, label2strategy_lens, "策略长度分布")

    # need_to_rewrite_texts.sort(key=lambda x: len(x), reverse=True)
    # need_to_rewrite_texts = need_to_rewrite_texts[:100000]
    # input("continue to write result?")
    # f = open("./tmp/AAA_need_to_rewrite_texts.txt", "w")
    # for i in need_to_rewrite_texts[:100]:
    #     f.write(i + "\n")
    # f.close()
    # tools.save2jsonl(need_to_rewrite_texts, "./tmp/need_to_rewrite_long_texts.jsonl")
    input("continue to write result?")

    import copy
    instruct_data = []
    for i in copy.deepcopy(sft_data):
        inst_samples = unique_id2instruct_samples[i['info']['unique_id']]
        if not inst_samples:
            continue
        del i['sft_samples']
        i['instruct_samples'] = inst_samples
        instruct_data.append(i)

    # v0.1 新增sample_reason
    # v1 过滤badcase，长度字数过滤
    tools.save2jsonl(instruct_data, "./release_data/strategy_sft.v1.jsonl")
    return

def print_label_count_and_label_lens_display(label_counter, label2lens, title="", target_p_vals=None):
    from rich.table import Table
    from rich.console import Console
    from template.ctx_label import label2simple_zh
    
    if target_p_vals is None:
        target_p_vals = [0, 10, 30, 50, 70, 85, 90, 99, 100]
    
    table = Table(title = title or "Label Statistics")
    table.add_column("Zh", justify="left")
    table.add_column("Label", justify="left")
    table.add_column("Count", justify="right")
    table.add_column("rate", justify="right")
    
    # 动态添加百分位数列
    for p in target_p_vals:
        table.add_column(f"p{p}", justify="right")
    
    all_labels = list(label2lens.keys())
    all_count = sum(label_counter.values())
    all_labels.sort()
    all_lens = []
    
    for label in all_labels:
        lens = label2lens[label]
        all_lens.extend(lens)
        
        # 动态计算百分位数
        percentiles = [f"{np.percentile(lens, p):.1f}" for p in target_p_vals]
        
        table.add_row(
            label2simple_zh[label],
            label,
            str(label_counter[label]),
            f"{label_counter[label]/all_count:.2%}",
            *percentiles
        )
    
    # 总计行的百分位数
    total_percentiles = [f"{np.percentile(all_lens, p):.1f}" for p in target_p_vals]
    
    table.add_row(
        "——",
        "total",
        str(all_count),
        "100%",
        *total_percentiles
    )
    
    console = Console()
    console.print(table)
                        
# 根据上文预测连续策略模型
@script.command("build_predict_sft_data")
@click.option("--debug", default=False)
@click.option("--dedup", default=False)
def build_predict_sft_data(debug: bool, dedup: bool):
    from pytools.corpus_star_cluster import Cluster
    paths = [
        # "./save/ctx_label_corpus_en.extract.jsonl.0524.done",
        # "./save/ctx_label_corpus_en.extract.jsonl.0526.done",
        "./save/es.extract.jsonl.0610.done"
    ]
    done_tag_data = []
    for path in paths:
        done_tag_data.extend(tools.load_jsonl(path, max_size=50000 if debug else None))

    test_ids_paths = "./data/es_predict_test_ids.json"
    if os.path.exists(test_ids_paths):
        test_ids = tools.load_json(test_ids_paths)
    else:
        all_ids = [i['info']['unique_id'] for i in done_tag_data]
        test_ids = random.sample(all_ids, 100)
        tools.save2json(test_ids, test_ids_paths)
        
    train_data = []
    test_data = []
    train_dedup_data = []
    es_lens = []
    all_strategy_texts = []
    label2counter = Counter()
    label2lens = collections.defaultdict(list)
    for i in done_tag_data:
        prompt_base = i['prompt'].split("<advisor_reply>")[0] + emotion_support_strategy_predict_prompt
        response = []
        saved_fields = ['Primary_label', 'Secondary_label', 'Strategy']
        remove = False
        for j in i['res']:
            if j['Secondary_label'] in forbid_tag:
                remove = True
                break
            if len(j['Strategy'].split()) <= 4 and random.random() < 0.5:
                remove = True
                break
            all_strategy_texts.append(j['Strategy'])
            response.append({k: j[k] for k in saved_fields})
        if len(response) <= 1 or len(response) >= 8 or remove:
            continue
        for j in response:
            label2counter[j['Secondary_label']] += 1
            label2lens[j['Secondary_label']].append(len(j['Strategy'].split()))
        es_lens.append(len(response))
        response_str = "```json\n" + json.dumps(response, ensure_ascii=False, indent=4) + "\n```"
        target_list = train_data if i['info']['unique_id'] not in test_ids else test_data
        target_list.append(dict(
            conversations=[
                {"from": "system", "value": advisor_label_system_prompt_en_for_train.strip()},
                {"from": "user", "value": prompt_base.strip()},
                {"from": "assistant", "value": response_str.strip()},
            ],
            strategy_line = response,
        ))

    print_label_count_and_label_lens_display(label2counter, label2lens, "策略预测模型的长度")

    if dedup:
        dedup_lens = []
        cluster = Cluster("/data2/public/models/all-MiniLM-L6-v2", device="cuda:1")
        cprint("len(all_strategy_texts)", len(all_strategy_texts))
        cluster_res = cluster.cluster(all_strategy_texts, min_community_size=1)
        cprint('len(cluster_res)', len(cluster_res))
        lens = [len(i) for i in cluster_res]
        tools.display_distribution(lens)
        text_group2max_count = Counter()
        text2group = {}
        for gid, i in enumerate(cluster_res):
            all_lens = len(i)
            for idx, text in zip(i, all_strategy_texts):
                text2group[text] = gid
            if all_lens < 100:
                text_group2max_count[gid] = all_lens*2
            else:
                text_group2max_count[gid] = min(all_lens//2, 10000)
        
        for k in train_data:
            is_ok = True
            for p in k['strategy_line']:
                try:
                    if text_group2max_count[text2group[p['Strategy']]] > 0:
                        is_ok = True
                        text_group2max_count[text2group[p['Strategy']]] -= 1
                    else:
                        is_ok = False
                        break
                except:
                    is_ok = True
            if is_ok:
                train_dedup_data.append(k)
                dedup_lens.append(len(k['strategy_line']))
            del k['strategy_line']
        tools.display_distribution(dedup_lens)

    tools.display_distribution(es_lens)
    input("check")

    # v1.1 用新跑的数据，带summary的，移除掉更多的标签
    save_path = "./release_data/es_predict.v1.1.jsonl"
    save_depup_path = "./release_data/es_predict.dedup.v1.1.jsonl"
    tools.save2jsonl(train_data, save_path)
    # tools.save2jsonl(train_dedup_data, save_depup_path)
    # tools.save2jsonl(test_data, "./release_data/es_predict.test.jsonl")



def gen_follow_strategy_reply_for_msc_dict(
        msc_dict, urls, strategy_definition, strategy_direction, star_name="Victory", style_code="000", temperature=0.9, summary=None
    ):

    desc = """
Personality Traits: Nurturing, empathetic, and consistently reassuring with a positive outlook.
Language Style: Informal, highly affectionate, and repetitive. Uses consistent comforting phrases and terms of endearment, mixed with procedural questions.
Response Content: Provides direct, often positive predictions and simplified advice focused on patience and mindset. Integrates mystical terms, but lacks deep
analytical reasoning.
Overall Atmosphere: Warm, highly supportive, and consistently hopeful, fostering comfort and reassurance.
"""
    msc_prompt = psychic_tool.build_msc_prompt_by_msc_dict(msc_dict)

    begin_system = "System: start, in paid live chating"
    prompt = es_gen_reply_user_prompt.format(
        msc_prompt=msc_prompt.strip(),
        style_desc=desc.strip(),
        strategy_definition=strategy_definition,
        strategy_direction=strategy_direction,
        star_name=star_name,
        style_code=style_code,
        begin_system=begin_system,
        memory="",
    )
    default_gpt_params = dict(
        max_tokens=300,
        min_tokens=5,
        top_p=0.95,
        top_k=50,
        temperature=temperature,
        repetition_penalty=1.1,
        length_penalty=1.2,
        n=5,
        chat_template=gen_utils.model_type2chat_template['llama3'],
        return_muitl_resp=True,
        # include_stop_str_in_output=True,
    ) 
    cprint(prompt)
    cprint("="*30)
    item = dict(prompt=prompt)
    item = gen_utils.req_vllm_api_pipeline(
        item, None, urls, system_prompt=es_gen_reply_system_prompt, stop_token_ids=[128009], stop=['<|eot_id|>', '``````json', "Advisor:"], skip_special_tokens=False,  **default_gpt_params,
    )
    cprint("raw_res", item)
    return item


# 第一版sft模型有问题的，看原始训练数据中是否有噪声
@script.command("cal_sft_data_noise")
def cal_sft_data_noise():
    path = "./release_data/strategy_sft.v0.1.jsonl"
    data = tools.load_jsonl(path)
    replys = []
    for i in data:
        for s in i['instruct_samples']:
            replys.append(s['rw_text'])
    
    filtered = [i for i in replys if psychic_tool.is_badcase_output(i)]
    cprint("sft data")
    cprint("len(filtered)", len(filtered))
    cprint("total replys: ", len(replys))
    cprint("noise rate: ", round(len(filtered)/len(replys)*100, 2), "%")
    tools.save2jsonl(filtered, "/tmp/es_sft_noise.jsonl")

    output_data = tools.load_jsonl("save/es_reply_tasks.jsonl.done.0530")
    all_outputs = []
    for i in output_data:
        all_outputs.extend(i['output'])
    filtered_outputs = [i for i in all_outputs if psychic_tool.is_badcase_output(i)]
    cprint("gen data")
    cprint("len(filtered_outputs)", len(filtered_outputs))
    cprint("total outputs: ", len(all_outputs))
    cprint("noise rate: ", round(len(filtered_outputs)/len(all_outputs)*100, 2), "%")
    tools.save2jsonl(filtered_outputs, "/tmp/es_reply_tasks_noise.jsonl")

def has_long_unbroken_text(text, max_words=20):
    """
    检查是否有超过max_words个连续单词没有标点分隔
    """
    punctuation_pattern = r'[.!?;:,，。！？；：、\n\r\t]'
    segments = re.split(punctuation_pattern, text)
    
    for segment in segments:
        segment = segment.strip()
        if not segment:
            continue
            
        words = segment.split()
        if len(words) > max_words:
            return True
        
    return False

def has_missing_punctuation_between_sentences(text, threshold=3):
    """
    简单检查是否有句子间缺少标点符号
    逻辑：找到大写字母开头的单词，检查前面是否有标点
    """
    words = text.split()
    words = [i for i in words]
    if len(words) < 10:
        return False
    
    count = 0
    for i in range(1, len(words)):  # 从第二个单词开始
        word = words[i]
        prev_word = words[i-1]
        
        # 如果当前单词以大写字母开头，且前一个单词不以标点结尾
        if (word[0].isupper() and 
            len(word) > 1 and 
            not prev_word.endswith(('.', '!', '?', ';', ':', ',', '，', '。', '！', '？', '；', '：'))):
            # cprint(f"word: {word}, prev_word: {prev_word}")
            count += 1
            if count >= threshold:
                return True
    
    return False

@script.command("rewrite_long_text")  
def rewrite_long_text():
    target_long_texts = tools.load_jsonl("./tmp/need_to_rewrite_long_texts.jsonl")
    
    need_rewrite_count = 0
    total_count = len(target_long_texts)
    
    for i in target_long_texts:
        # has_long_text = has_long_unbroken_text(i, max_words=20)
        has_long_text = False
        has_missing_punct = has_missing_punctuation_between_sentences(i)
        
        if has_long_text is True or has_missing_punct is True:
            need_rewrite_count += 1
            if need_rewrite_count < 10:
                cprint(f"文本: {i}")
                
                if has_long_text:
                    cprint("  -> 检测到超长段落 (>20个单词)")
                if has_missing_punct:
                    cprint("  -> 检测到句子间缺少标点符号")
                
                input("按Enter继续...")
    
    cprint(f"总文本数: {total_count}")
    cprint(f"需要重写的文本数: {need_rewrite_count}")
    cprint(f"需要重写的比例: {need_rewrite_count/total_count*100:.2f}%")


@script.command("check_instruct_data_format")
@click.option("--debug", is_flag=True)
def check_instruct_data_format(debug):
    import datasets
    from datasets import load_dataset
    data = tools.load_jsonl("/tmp/strategy_sft.v1.jsonl", max_size=10000 if debug else None)
    # for item in data:
    #     data_item = datasets.Dataset.from_dict(item)
    #     import pdb;pdb.set_trace()
    # dataset = load_dataset('json', data_files="/tmp/strategy_sft.v1.jsonl", split='train')
    # dataset = load_dataset('json', data_files="/tmp/strategy_sft.v1.jsonl", split='train')
    for i in tqdm(data):
        for j in i['conversation']:
            if str(j['is_easy']) not in ['True', 'False']:
                cprint(j)
                import pdb;pdb.set_trace()

@script.command("gen_predict_tasks")
@click.option("--debug", default=True)
def gen_predict_tasks(debug):
    from es_script import gen_predict_prompt
    from transformers import AutoTokenizer
    system_prompt = advisor_label_system_prompt_en_for_train
    sft_data_path = "/data2/public/data/sft_data.sum.v8.1.jsonl"
    sft_data = tools.load_jsonl(sft_data_path, max_size=10000 if debug else None)
    pair_id2standard_summary = gen_utils.load_pair_id2summary()
    for i in sft_data:
        pair_id = i['info']['pair_id']
        if pair_id in pair_id2standard_summary and not i['summaries']:
            i['summaries'] = pair_id2standard_summary[pair_id]

    tasks = []
    for item in sft_data:
        for s in item['sft_samples']:
            if s['msg_idx'] < 10:
                continue
            prompt = gen_predict_prompt(item['conversation'], s['msg_idx'], item['summaries'])
            tasks.append(
                dict(
                    prompt=prompt.strip(),
                    sample=s,
                    info=item['info'],
                )
            )

    for i in tqdm(tasks, desc='render prompt'):
        i['format_prompt'] = gen_utils.gen_formated_prompt(
            i['prompt'],
            advisor_label_system_prompt_en_for_train, 
            "/data2/public/shiluan_models/psy-l3.1-8b.full.es_predict.v1.1.e1/",
            "llama3"
        )
        del i['prompt']

    # oss://psychic-ai/llm/es/psy-l3.1-8b.full.es_predict.v1.1.e1
    gen_config = {
        "type": "completions", #"/chat/completions",
        "require_keys": ['Strategy', 'Primary_label', 'Secondary_label'],
        "key2vaild_values": {
            "Primary_label": ['A1', "A2", "A3", "A4", "A5", "A6"],
            "Secondary_label": ['A1.1', 'A1.2', 'A1.3', 'A1.4', 'A1.5', 'A2.1', 'A2.2', 'A2.3', 'A2.4', 'A2.5', 'A3.1', 'A3.2', 'A4.1', 'A4.2', 'A5.1', 'A5.2', 'A5.3', 'A6.1'],
        },
        "generate_config": {
            "temperature": 0.9,
            "n": 5,
            "stop": ['<|eot_id|>', '``````json'],
            "stop_token_ids": [128009],
        },
        "gen_type": "dict",
        # "system_prompt": advisor_label_system_prompt_en_for_train,
        "model_keywords": "psy-l3.1-8b.full.es_predict",
    }
    tools.save2json(gen_config, "/tmp/shiluan_gen_tasks/es_predict_tasks.json.config", time_str="%m%d")
    tools.save2jsonl(tasks, "/tmp/shiluan_gen_tasks/es_predict_tasks.jsonl", time_str="%m%d")
    
# 上面是生成的通用批量生产的格式数据
@script.command("do_predict_task")
def do_predict_task():
    from ctx_label_analysis import check_predict_gen_func
    tasks = tools.load_jsonl("/tmp/es_predict_tasks.jsonl.0529")
    system_prompt = advisor_label_system_prompt_en_for_train

    urls = tools.auto_find_depoly_urls("predict")
    def warp_func(item):
        all_res = []
        for _ in range(3):
            res = gen_utils.req_vllm_api_pipeline(
                item, check_predict_gen_func, urls, system_prompt=system_prompt, temperature=0.8, stop_token_ids=[128009], stop=['<|eot_id|>', '``````json'], max_tokens=500, skip_special_tokens=False,
            )
            all_res.append(res['res']['res'])
        del item['res']
        item['predicts'] = all_res
        return item
    
    save_path = "./save/es_predict_tasks.jsonl.done.0529"
    tools.execute_tasks_concurrently_for_item(
        tasks, warp_func, max_workers=len(urls)*50, append_path=save_path, append_time_str="",
    )

def build_style_desc(style_desc):
    require_keys = ['Personality Traits', 'Language Style', 'Response Content', 'Overall Atmosphere']
    desc = ""
    for i in require_keys:
        desc += f"{i}: {style_desc[i]}\n"
    return desc.strip()

def gen_reply_prompt(
        msc_dict, strategy_definition, strategy_direction, star_name, style_code, style_desc,
        memory_desc=""
    ):
    msc_dict_window = msc_dict[-23:]
    msc_prompt = psychic_tool.build_msc_with_time_pass(msc_dict_window)
    begin_system = "System: start, in paid live chating" if len(msc_dict_window) == len(msc_dict) else "System: continue, in paid live chating"
    prompt = es_gen_reply_user_prompt.format(
        memory=memory_desc,
        style_desc=build_style_desc(style_desc),
        begin_system=begin_system,
        msc_prompt=msc_prompt,
        strategy_definition=strategy_definition,
        strategy_direction=strategy_direction,
        star_name=star_name,
        style_code=style_code,
    )
    return prompt

# 策略 生成回复prompt
@script.command("build_reply_tasks")
@click.option("--debug", is_flag=True)
def build_reply_tasks(debug):
    with_strategy_path = "/tmp/shiluan_gen_tasks/es_predict_tasks.jsonl.0615.done"
    data = tools.load_jsonl(with_strategy_path, max_size=100 if debug else None)
    sft_data_path = "/data2/public/data/sft_data.sum.v8.1.jsonl"
    sft_data = tools.load_jsonl(sft_data_path, max_size=10000 if debug else None)
    pair_id2standard_summary = gen_utils.load_pair_id2summary()
    pair_id2conv = {}
    for i in sft_data:
        pair_id2conv[i['info']['pair_id']] = i['conversation']
        pair_id = i['info']['pair_id']
        if pair_id in pair_id2standard_summary and not i['summaries']:
            i['summaries'] = pair_id2standard_summary[pair_id]

    counter = Counter()
    tasks = []
    for i in data:
        i = deepcopy(i)
        # all_predicts = i['mulit_res']
        all_predicts = sorted(i['multi_res'], key=lambda x: len(str(x)), reverse=True)
        pair_id = i['info']['pair_id']
        msg_idx = i['sample']['msg_idx']
        summaries = pair_id2standard_summary[pair_id]
        summary = None
        for j in summaries:
            if msg_idx >= j['end_idx']:
                summary = j['summary']
                break

        if msg_idx > 23 and not summary:
            counter['not found summary'] += 1
            continue
        
        if summary:
            summary_desc = "\n" + psychic_tool.transfer_last_summary_dict2memory_v4(summary).strip()
        else:
            summary_desc = ""

        for predict in all_predicts:
            line = predict[0]
            next_strategy = predict[1:]
            strategy_definition = label2instruct_definition[line['Secondary_label']]
            strategy_direction = line['Strategy']
            conv = pair_id2conv[i['info']['pair_id']]

            prompt = gen_reply_prompt(
                conv[:i['sample']['msg_idx']], 
                strategy_definition,
                strategy_direction,
                i['info']['advisor_name'],
                i['info']['style_code'],
                i['info']['style_desc'],
                summary_desc,
            )
            tasks.append(dict(
                prompt=prompt,
                info=i['info'],
                sample=i['sample'],
                now_strategy=line,
                next_strategy=next_strategy,
                msc_dict=conv[:i['sample']['msg_idx']],
                contain_summary=bool(summary),
            ))
            counter[f"contain summary: {bool(summary)}"] += 1

    cprint(counter)
    cprint(f"total tasks: {len(tasks)}")
    data = tasks
    # tools.save2jsonl(data, "/tmp/es_reply_tasks.much_diff.jsonl", time_str="%m%d")

@script.command("adjust_reply_task_distribution")
@click.option("--debug", is_flag=True)
def adjust_reply_task_distribution(debug):
    import transformers
    path = tools.path_choose("/tmp", "es_reply_tasks")
    data = tools.load_jsonl(path, max_size=10000 if debug else None)
    random.shuffle(data)
    counter = Counter()
    label2lens = collections.defaultdict(list)
    filter_data = []
    min_words = 4
    max_count = 50000
    set_id2count = Counter()

    for i in data:
        set_id = f"{i['info']['pair_id']}_{i['sample']['msg_idx']}_{i['now_strategy']['Secondary_label']}"
        if set_id2count[set_id] > 10:
            continue
        if i['now_strategy']['Secondary_label'] in forbid_tag:
            continue
        if len(i['now_strategy']['Strategy'].split()) < min_words:
            continue
        slabel = i['now_strategy']['Secondary_label']
        if counter[slabel] > max_count:
            continue
        counter[slabel] += 1
        label2lens[slabel].append(len(i['now_strategy']['Strategy'].split()))
        set_id2count[set_id] += 1
        filter_data.append(i)

    print_label_count_and_label_lens_display(counter, label2lens)
    print("len(ctx_label_set):", len(set_id2count))
    input("continue?")

    for i in tqdm(filter_data, desc='render prompt'):
        i['format_prompt'] = gen_utils.gen_formated_prompt(
            i['prompt'],
            es_gen_reply_system_prompt, 
            "/data/shi/models/psy-l3.1-8b.full.es_predict.v1.1.e1/",
            "llama3"
        )
        del i['prompt']
    gen_config = dict(
        type="completions",
        gen_type="str",
        generate_config={
            "temperature": 0.9,
            "n": 20,
            "stop": ['<|eot_id|>', '``````json'],
            "stop_token_ids": [128009],
            "max_tokens": 512,
        },
        model_keywords="psy-l3.1-8b.full.es_strategy",
    )
    path = "/data/shi/gen/es_strategy_reply.jsonl"
    tools.save2jsonl(filter_data, path, time_str="%m%d")
    tools.save2json(gen_config, path.replace(".jsonl", ".json.config"), time_str="%m%d")

@script.command("build_seconde_reply_tasks")
def build_seconde_reply_tasks():
    path = "./save/es_pvp_qwq_tasks.jsonl.done"
    data = tools.load_jsonl(path)
    counter = Counter()
    save_msgs = []
    tasks = []
    for i in data:
        counter[i['res']['rank']] += 1
        chose_txt, reject_txt = "", ""
        if i['res']['rank'] == "A>B":
            chose_txt, reject_txt = i['text_group'][0], i['text_group'][1]
        elif i['res']['rank'] == "B>A":
            chose_txt, reject_txt = i['text_group'][1], i['text_group'][0]
        else:
            continue
        if len(chose_txt.split()) > len(reject_txt.split()):
            counter['chose_txt_longer'] += 1
        else:
            counter['reject_txt_longer'] += 1
        splited_chose_txt = psychic_tool.split_sentence(chose_txt)
        if len(save_msgs) < 1000:
            save_msgs.extend([chose_txt, "-"*20, "\n".join(splited_chose_txt), "="*100])
        
        if not i['next_strategy']:
            counter['not_found_next_strategy'] += 1
            continue
        line = i['next_strategy'][0]
        strategy_definition = label2instruct_definition[line['Secondary_label']]
        strategy_direction = line['Strategy']
        msc_dict = i['msc_dict']
        for reply_text in splited_chose_txt:
            msc_dict.append(dict(from_user=False, text=reply_text, ts_ms=msc_dict[-1]['ts_ms']+1000))
        prompt = gen_reply_prompt(
            msc_dict[-23:],
            strategy_definition,
            strategy_direction,
            i['info']['advisor_name'],
            i['info']['style_code'],
            i['info']['style_desc'],
        )
        tasks.append(dict(
            prompt=prompt,
            info=i['info'],
            sample=i['sample'],
            now_strategy=line,
            next_strategy=[],
            msc_dict=msc_dict,
        ))

    cprint(counter)
    tools.save2jsonl(tasks, "/tmp/es_reply_tasks.seconde.jsonl", time_str="%m%d")

# pvp_strategy, 数据生产用于蒸馏
@script.command("build_es_pvp_for_gen_data")
@click.option("--debug", default=False)
@click.option("--dedup_by_embedding", default=False)
@click.option("--repeat_count", default=2, type=int)
def build_es_pvp_for_gen_data(debug, dedup_by_embedding, repeat_count):
    import sentence_transformers
    path = "/data/shi/gen/es_strategy_reply.jsonl.0616.done"
    data = tools.load_jsonl(path, max_size=100 if debug else None)

    # TODO 性别错误过滤

    tasks = []
    save_path = "/data/shi/gen/es_reply_pvp_tasks.single.jsonl"

    part_idx = 0
    for idx, item in enumerate(tqdm(data)):
    # def warp_func(item):
        msc_dict = item['msc_dict'][-23:]
        last3advisor_texts = [i['text'] for i in msc_dict if not i['from_user']][-3:]
        msc_prompt = psychic_tool.build_msc_with_time_pass(msc_dict)
        strategy_label = item['now_strategy']['Secondary_label']
        strategy_definition = label2instruct_definition[strategy_label]
        strategy_direction = item['now_strategy']['Strategy']
        need_filter_ss = []
        # need_filter_ss = [i for i in item['multi_res'] if psychic_tool.is_badcase_output(i) or psychic_tool.sentence_contain_repeat_words(i)]
        for j in item['multi_res']:
            if j in need_filter_ss:
                continue
            if psychic_tool.is_badcase_output(j) or psychic_tool.sentence_contain_repeat_words(j, 5):
                need_filter_ss.append(j)
                continue
            for k in last3advisor_texts:
                if psychic_tool.sentence_contain_repeat_words(k+j, 5):
                    need_filter_ss.append(j)
                    tools.append2jsonl((k, j), "/tmp/filtered_reply.jsonl")
                    break
        ok_ss = [i for i in item['multi_res'] if i not in need_filter_ss]
        if dedup_by_embedding:
            ok_ss = tools.dedup_by_embedding(texts=ok_ss, threshold=0.8)
        text_groups = gen_utils.shuffle_text2group(ok_ss, repeat=repeat_count, max_batch_size=2, min_batch_size=2)
        for text_group in text_groups:
            if len(text_group) != 2:
                continue
            text_A = text_group[0]
            text_B = text_group[1]
            prompt = es_pvp_user_prompt.format(
                msc_prompt=msc_prompt,
                strategy_definition=strategy_definition,
                strategy_direction=strategy_direction,
                text_A=text_A,
                text_B=text_B
            )
            old_info = deepcopy(item)
            del_keys = ['prompt', 'output', 'multi_res', 'format_prompt', 'res', 'next_strategy', 'msc_dict']
            for k in del_keys:
                if k in old_info:
                    del old_info[k]
            tasks.append(
                dict(
                    prompt=prompt.strip(),
                    text_group=text_group,
                    filtered_reply=need_filter_ss,
                    **old_info
                )
            )

        if len(tasks) > 200000:
            tools.save2jsonl(tasks, save_path+f".part{part_idx}.jsonl", time_str="%m%d" if not debug else "")
            tasks = []
            part_idx += 1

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
    tools.save2json(gen_config, save_path.replace(".jsonl", ".json.config"), time_str="%m%d" if not debug else "")
    # if "second" in path:
    #     save_path = "./save/es_pvp_tasks.second.jsonl"
    # tools.save2jsonl(after_filter_tasks, save_path, time_str="%m%d")

# 上面使用pvp跑的数据，用叠加elo的方式组pair，尝试提高置信度
@script.command("make_es_dpo_pair_by_elo")
def make_es_dpo_pair():
    from elo_ranker import EloRanker
    data = tools.load_jsonl("/tmp/shiluan_gen_tasks/es_reply_pvp_tasks.much_vs.jsonl.done")
    unique_id2elo_ranker = collections.defaultdict(EloRanker)
    for i in data:
        unique_id = i['info']['pair_id'] + "_" + str(i['sample']['msg_idx']) + "_" + i['now_strategy']['Strategy']
        elo_ranker = unique_id2elo_ranker[unique_id]
        text_a, text_b = i['text_group']
        if i['res']['rank'] == "A>B":
            if i['res']['grade_A'] == "good" and i['res']['grade_B'] == "bad":
                elo_ranker.update_rating(text_a, text_b, 2)
            elif i['res']['grade_A'] == "good" and i['res']['grade_B'] == "good":
                elo_ranker.update_rating(text_a, text_b, 1)
            elif i['res']['grade_A'] == "bad" and i['res']['grade_B'] == "bad":
                elo_ranker.update_rating(text_a, text_b, 0.5)
            else:
                raise ValueError(f"grade_A: {i['res']['grade_A']}, grade_B: {i['res']['grade_B']}")
        elif i['res']['rank'] == "A=B":
            elo_ranker.update_rating(text_a, text_b, 0.5)
        elif i['res']['rank'] == "B>A":
            if i['res']['grade_B'] == "good" and i['res']['grade_A'] == "bad":
                elo_ranker.update_rating(text_b, text_a, 2)
            elif i['res']['grade_B'] == "good" and i['res']['grade_A'] == "good":
                elo_ranker.update_rating(text_b, text_a, 1)
            elif i['res']['grade_B'] == "bad" and i['res']['grade_A'] == "bad":
                elo_ranker.update_rating(text_b, text_a, 0.5)
            else:
                raise ValueError(f"grade_B: {i['res']['grade_B']}, grade_A: {i['res']['grade_A']}")

    save_pairs = []
    for unique_id, elo_ranker in unique_id2elo_ranker.items():
        res = elo_ranker.get_rankings()
        pair_id, msg_id, strategy = unique_id.split("_")
        save_pairs.append(dict(
            pair_id=pair_id,
            msg_id=int(msg_id),
            strategy=strategy,
            dpo_pairs=[
                [res[0][0], res[-1][0]],
                [res[1][0], res[-2][0]],
            ],
        ))
    tools.save2jsonl(save_pairs, "./tmp/es_dpo_pair_by_elo.jsonl")
    
def dict_to_frozenset(d):
    """将字典转换为frozenset，使其可哈希"""
    if isinstance(d, dict):
        # 将字典的每个键值对转换为元组，然后创建frozenset
        return frozenset((k, dict_to_frozenset(v)) for k, v in d.items())
    elif isinstance(d, list):
        # 将列表转换为元组
        return tuple(dict_to_frozenset(item) for item in d)
    else:
        # 基本类型直接返回
        return d
    
def frozenset_to_dict(fs):
    """将frozenset转换回字典"""
    if isinstance(fs, frozenset):
        result = {}
        for item in fs:
            if isinstance(item, tuple) and len(item) == 2:
                key, value = item
                result[key] = frozenset_to_dict(value)
        return result
    elif isinstance(fs, tuple):
        return [frozenset_to_dict(item) for item in fs]
    else:
        return fs

@script.command("make_dpo_chosen_and_reject_by_pvp")
@click.option("--bad_rate", default=0.5)
@click.option("--debug", default=False)
def make_dpo_chosen_and_reject_by_pvp(bad_rate, debug):
    path = tools.path_choose("/data/shi/gen/", "done")
    data = tools.load_jsonl(path, max_size=30000 if debug else None)
    unique_id2items = collections.defaultdict(list)
    for i in data:
        unique_id = (
            dict_to_frozenset(i['info']),
            dict_to_frozenset(i['sample']),
            dict_to_frozenset(i['now_strategy']),
        )
        unique_id2items[unique_id].append(i)

    final_res = []
    counter = Counter()
    def handle_unique_id_items(items, **kwargs):
        badcase_texts = set()
        text_appear_counter = Counter()
        text_win_counter = Counter()
        text_lose_counter = Counter()
        text_appear_bad_counater = Counter()
        for i in items:
            for j in i['filtered_reply']:
                badcase_texts.add(j)
            text_a, text_b = i['text_group']
            text_appear_counter[text_a] += 1
            text_appear_counter[text_b] += 1
            if i['res']['rank'] == "A>B":
                text_win_counter[text_a] += 1
                text_lose_counter[text_b] += 1
            elif i['res']['rank'] == "B>A":
                text_win_counter[text_b] += 1
                text_lose_counter[text_a] += 1
            else:
                pass
            if i['res']['grade_A'] == 'bad':
                text_appear_bad_counater[text_a] += 1
            if i['res']['grade_B'] == 'bad':
                text_appear_bad_counater[text_b] += 1
        good_texts = []
        bad_texts = []

        for text, cnt in text_appear_counter.items():
            if cnt <= 2:
                continue
            bad_cnt = text_appear_bad_counater[text]
            win_cnt = text_win_counter[text]
            lose_cnt = text_lose_counter[text]
            if bad_cnt /cnt >= bad_rate:
                bad_texts.append([text, bad_cnt/cnt])
            else:
                good_texts.append([text, win_cnt/cnt])

        final_res.append(dict(
            **kwargs,
            good_texts=good_texts,
            bad_texts=bad_texts,
            badcase_texts=badcase_texts,
        ))

    for unique_id, items in tqdm(unique_id2items.items(), desc='handle unique id items'):
        info, sample, strategy = frozenset_to_dict(unique_id)
        handle_unique_id_items(items, info=info, sample=sample, strategy=strategy)
            
    if debug:
        return
    cprint(counter)
    tools.save2jsonl(final_res, "./tmp/es_dpo_chosen_and_reject_by_pvp.f2.jsonl", time_str="%m%d")

def test_positive_negative(port):
    urls = [
        f"http://192.168.12.226:{port}/api/v0/psy_clf/repeat_require_info/clf/",
    ]

    msc = [
            [True, "Hello, how are you?"],
            [True, "i want to konw if my gf love me, my name is Jack"],
            [False, "Give me his name"],
            [True, "Tomas"],
            [False, "Give me his name"],
    ]
    history = [{"from_user": i[0], "text": i[1]} for i in msc]
    print(history)

    req_obj = {
        "history": history,
        "msg_idx": -1
    }
    for url in urls:
        resp = requests.post(url, json=req_obj)
        print(resp.json())

# 过滤上面那一步中出现的性别错误的output
@script.command("filter_dpo_data_gender_error")
@click.option("--debug", default=False)
def filter_dpo_data_gender(debug):
    path = "./tmp/es_dpo_chosen_and_reject_by_pvp.f2.jsonl.0618"
    data = tools.load_jsonl(path, max_size=1000 if debug else None)

    file_path = "/data2/public/data/sft_data.sum.v8.1.jsonl"
    sft_data = tools.load_jsonl(file_path)
    pair_id2conv = {i['info']['pair_id']: i['conversation'] for i in sft_data}

    def check_reply_is_gender_error(msc_dict, text):
        urls = [
            f"http://192.168.12.226:8199/api/v0/psy_clf/gender_error/clf/",
            f"http://192.168.12.226:8120/api/v0/psy_clf/gender_error/clf/",
            f"http://192.168.12.226:8202/api/v0/psy_clf/gender_error/clf/",
            f"http://192.168.12.226:8201/api/v0/psy_clf/gender_error/clf/",
        ]
        req_obj = {
            "history": msc_dict + [{"from_user": False, "text": text}],
            "msg_idx": -1
        }
        try:
            resp = requests.post(random.choice(urls), json=req_obj)
            return resp.json()['predict_1_confidence']
        except Exception as e:
            return -1

    # for i in tqdm(data):
    def warp_func(i):
        msc_dict = pair_id2conv[i['info']['pair_id']][:i['sample']['msg_idx']]
        texts = i['good_texts'] + i['bad_texts']
        texts = [i[0] for i in texts]
        gender_detect_res = []
        for text in texts:
            res = check_reply_is_gender_error(msc_dict, text)
            gender_detect_res.append([text, res])
        i['gender_detect_res'] = gender_detect_res
        return i

    save_path = "./tmp/es_dpo_chosen_and_reject_by_pvp.f2.jsonl.with_gender"
    tools.execute_tasks_concurrently_for_item(
        data,
        warp_func,
        timeout=60,
        max_workers=10,
        append_path=save_path,
        append_time_str="",
    )
    # tools.save2jsonl(data, "/tmp/es_dpo_chosen_and_reject_by_pvp.jsonl.with_gender")


@script.command("make_final_dpo_pairs")
@click.option("--debug", default=False)
def make_final_dpo_pairs(debug):

    from template.ctx_label import label2instruct_definition, strategy_instruct_format, label2simple_zh
    path = "./tmp/es_dpo_chosen_and_reject_by_pvp.f2.jsonl.with_gender"
    data = tools.load_jsonl(path, max_size=10000 if debug else None)
    
    kind2counte = collections.defaultdict(lambda : Counter())
    strategy2chosen_lens = collections.defaultdict(list)
    def warp_func(item):
        pairs = []
        gender_error_badcase = [i[0] for i in item['gender_detect_res'] if i[1] <= 0.3]
        item['good_texts'].sort(key=lambda x: x[1], reverse=True)
        good_texts = [i[0] for i in item['good_texts'] if i[1] >= 0.5]
        if not good_texts:
            kind2counte['skip']['not found good text'] += 1
            return 
        good_texts = [i for i in good_texts if i not in gender_error_badcase]
        if not good_texts:
            kind2counte['skip']['not found good text after filter gender error badcase'] += 1
            return 
        item['bad_texts'].sort(key=lambda x: x[1], reverse=True)
        bad_texts = [i[0] for i in item['bad_texts'] if i[1] >= 0.5]
        for good_text in good_texts[:5]:
            for bad_text in random.sample(bad_texts, min(len(bad_texts), 2)):
                pairs.append(dict(
                    chosen=good_text,
                    rejected=bad_text,
                    pair_type='pvp',
                ))
        for badcase in item['badcase_texts']:
            gt = random.choice(good_texts)
            pairs.append(dict(
                chosen=gt,
                rejected=badcase,
                pair_type='p v badcase',
            ))
        for gender_case  in gender_error_badcase:
            gt = random.choice(good_texts)
            pairs.append(dict(
                chosen=gt,
                rejected=gender_case,
                pair_type='p v gender error',
            ))
        for p in pairs:
            kind2counte['pair_type'][p['pair_type']] += 1
            kind2counte['dpo length diff']['chosen > rejected {}'.format(len(p["chosen"]) > len(p["rejected"]))] += 1
            kind2counte['strategy'][item['strategy']['Secondary_label']] += 1
            strategy2chosen_lens[item['strategy']['Secondary_label']].append(len(p["chosen"].split()))
        return pairs
        
    for i in data:
        instruction = strategy_instruct_format.format(
            strategy_definition=label2instruct_definition[i['strategy']['Secondary_label']],
            strategy_direction=i['strategy']['Strategy'],
        )
        dpo_pairs = warp_func(i)
        if not dpo_pairs:
            continue
        i['dpo_samples'] = [
            {
                "msg_idx": i['sample']['msg_idx'],
                "origin_text": i['sample']['origin_text'],
                "instruction": instruction.strip(),
                "dpo_pairs": dpo_pairs,
                "sample_reason": "es",
                "is_fold": False,
            }
        ]

    for k, counter in kind2counte.items():
        tools.rich_print_counter(counter, k)
        cprint("="*10)
    
    print_label_count_and_label_lens_display({k: len(v) for k, v in strategy2chosen_lens.items()}, strategy2chosen_lens, "不同策略对应的chosen长度")

    sft_data_path = "/data2/public/data/sft_data.sum.v8.1.jsonl"
    sft_data = tools.load_jsonl(sft_data_path)
    pair_id2standard_summary = gen_utils.load_pair_id2summary()
    for i in sft_data:
        pair_id = i['info']['pair_id']
        if pair_id in pair_id2standard_summary and not i['summaries']:
            i['summaries'] = pair_id2standard_summary[pair_id]
    pair_id2items = {i['info']['pair_id']: i for i in sft_data}

    final_data = []
    counter = Counter()
    for i in data:
        if i['info']['pair_id'] not in pair_id2items:
            counter['not found pair_id'] += 1
            continue
        if "dpo_samples" not in i:
            counter['not found dpo_samples'] += 1
            continue
        final_data.append(dict(
            conversation=pair_id2items[i['info']['pair_id']]['conversation'],
            info=i['info'],
            dpo_samples=i['dpo_samples'],
            summaries=pair_id2standard_summary[i['info']['pair_id']],
        ))
    cprint(counter)
    tools.save2jsonl(final_data, "./release_data/es_dpo_data.v0.jsonl")

@script.command("dpo_candidates_lens_stat")
def dpo_candidates_lens_stat():
    path = "/data/shi/gen/es_strategy_reply.fdpo.jsonl.0616.done"
    data = tools.load_jsonl(path)

    label2lens = collections.defaultdict(list)
    counter = Counter()
    for i in data:
        label = i['now_strategy']['Secondary_label']
        label2lens[label].append(len(i['sample']['origin_text'].split()))
        counter[label] += 1

    print_label_count_and_label_lens_display(counter, label2lens, "DPO 不同策略对应的chosen长度")

    path = "/data/shi/gen/es_strategy_reply.jsonl.0616.done"
    data = tools.load_jsonl(path)

    label2lens = collections.defaultdict(list)
    counter = Counter()
    for i in data:
        label = i['now_strategy']['Secondary_label']
        label2lens[label].append(len(i['sample']['origin_text'].split()))
        counter[label] += 1

    print_label_count_and_label_lens_display(counter, label2lens, "SFT 不同策略对应的chosen长度")




if __name__ == "__main__":
    script()
