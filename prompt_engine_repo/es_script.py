import os
import sys
import json
import time
import backoff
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

import emoji
import difflib
import requests
from tqdm import tqdm, trange
from sklearn.metrics.pairwise import cosine_similarity

from is_ai import all_fewshot
from llm_filter_func import filter_es_reply_badcase, extract_person_names
from pytools.tools import cprint, console, yield_jsonl
from pytools import tools, psychic_tool, gen_utils
from pytools.deduplicate_text import levenshtein_dist_rate
from pytools.gen_utils import format_ts_ms_for_train, get_summary_desc

from pytools.cli import script, make_sync

from template.ctx_label import advisor_label_system_prompt_en_for_train, user_prompt_template_en_for_extract_train, elo_system_prompt_0528
from template.ctx_label import emotion_support_strategy_predict_prompt, advisor_label_system_prompt_en_for_train, advisor_label_system_prompt_en_for_train_v2
from template.ctx_label import es_predict_line_user_prompt, es_gen_reply_system_prompt, es_gen_reply_user_prompt, label2instruct_definition, es_pvp_user_prompt, es_label2words_interval, start_with_template, es_list_pvp_user_prompt, pvp_rank_system_prompt_0718, es_gen_reply_system_prompt_v2, pvp_rank_system_prompt_0718_shortened
from template.ctx_label import es_list_pvp_user_prompt_v2
import template.ctx_label as prompt_template

random.seed(42)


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
    done_tag_data = tools.load_jsonl("./save/es.extract.jsonl.0610.done", max_size=3 if debug else None)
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
    print_label_count_and_label_lens_display(label2lens, "原始分布")
    print_label_count_and_label_lens_display(label2strategy_lens, "策略长度分布")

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
    # 过滤的case保存出来检查一下
    droped_instruct_data = []
    for i in copy.deepcopy(sft_data):
        inst_samples = unique_id2droped_samples[i['info']['unique_id']]
        if not inst_samples:
            continue
        del i['sft_samples']
        i['instruct_samples'] = inst_samples
        droped_instruct_data.append(i)

    # tools.save2jsonl(droped_instruct_data, "/tmp/strategy_sft.droped.jsonl", time_str="%m%d")

def print_label_count_and_label_lens_display(label2lens, title="", target_p_vals=None, output_format="rich"):
    import os
    import inspect
    from datetime import datetime
    from rich.table import Table
    from rich.console import Console
    from template.ctx_label import label2simple_zh
    
    if target_p_vals is None:
        target_p_vals = [0, 10, 30, 50, 70, 85, 90, 99, 100]
    
    # 构建表格数据（公共逻辑）
    all_labels = list(label2lens.keys())
    label_counter = Counter({k: len(v) for k, v in label2lens.items()})
    all_count = sum(label_counter.values())
    all_labels.sort()
    all_lens = []
    
    # 准备数据行
    data_rows = []
    for label in all_labels:
        lens = label2lens[label]
        all_lens.extend(lens)
        
        # 动态计算百分位数
        percentiles = [f"{np.percentile(lens, p):.1f}" for p in target_p_vals]
        
        row_data = [
            label2simple_zh[label],
            label,
            str(label_counter[label]),
            f"{label_counter[label]/all_count:.2%}",
            *percentiles
        ]
        data_rows.append(row_data)
    
    # 总计行
    total_percentiles = [f"{np.percentile(all_lens, p):.1f}" for p in target_p_vals]
    total_row_data = [
        "——",
        "total",
        str(all_count),
        "100%",
        *total_percentiles
    ]
    
    # 默认使用Rich格式显示在终端
    table = Table(title=title or "Label Statistics")
    table.add_column("Zh", justify="left")
    table.add_column("Label", justify="left")
    table.add_column("Count", justify="right")
    table.add_column("rate", justify="right")
    
    # 动态添加百分位数列
    for p in target_p_vals:
        table.add_column(f"p{p}", justify="right")
    
    # 添加数据行到Rich表格
    for row in data_rows:
        table.add_row(*row)
    
    # 添加总计行
    table.add_row(*total_row_data)
    
    console = Console()
    console.print(table)
    
    # 同时生成markdown格式并追加到文件
    def generate_markdown_content():
        # 获取调用此函数的文件路径
        frame = inspect.currentframe()
        try:
            caller_frame = frame.f_back
            caller_file = caller_frame.f_code.co_filename
            caller_file = os.path.basename(caller_file)  # 只保留文件名
        except:
            caller_file = "unknown_file"
        finally:
            del frame
        
        # 生成时间戳
        timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        
        # 构建markdown内容
        md_content = f"\n\n---\n\n"
        md_content += f"## {title or 'Label Statistics'}\n\n"
        md_content += f"**生成时间**: {timestamp}  \n"
        md_content += f"**来源文件**: {caller_file}  \n\n"
        
        # 构建表头
        headers = ["Zh", "Label", "Count", "Rate"] + [f"p{p}" for p in target_p_vals]
        md_content += "| " + " | ".join(headers) + " |\n"
        md_content += "|" + "|".join([" --- " for _ in headers]) + "|\n"
        
        # 添加数据行
        for row in data_rows:
            md_content += "| " + " | ".join(row) + " |\n"
        
        # 添加总计行
        md_content += "| " + " | ".join(total_row_data) + " |\n"
        
        md_content += f"\n\n"
        
        return md_content
    
    # 追加到markdown文件
    md_file_path = "/tmp/rich_md_table.md"
    try:
        with open(md_file_path, "a", encoding="utf-8") as f:
            f.write(generate_markdown_content())
    except Exception as e:
        print(f"Warning: Failed to write to {md_file_path}: {e}")

# 根据上文预测连续策略模型
@script.command("build_predict_sft_data")
@click.option("--debug", default=False)
@click.option("--dedup", default=False)
def build_predict_sft_data(debug: bool, dedup: bool):
    from pytools.corpus_star_cluster import Cluster
    paths = [
        "./save/ctx_label_corpus_en.extract.jsonl.0524.done",
        "./save/ctx_label_corpus_en.extract.jsonl.0526.done",
        # "./save/es.extract.jsonl.0610.done"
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
        for j in i['res']['res']:
            # import pdb;pdb.set_trace()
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
                {"from": "system", "value": advisor_label_system_prompt_en_for_train_v2.strip()},
                {"from": "user", "value": prompt_base.strip()},
                {"from": "assistant", "value": response_str.strip()},
            ],
            strategy_line = response,
        ))

    print_label_count_and_label_lens_display(label2lens, "策略预测模型的长度")

    if dedup:
        dedup_lens = []
        cluster = Cluster("/data3/public/models/all-MiniLM-L6-v2", device="cuda:0")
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
    # v1.2 ./release_data/es_predict.sft.v1.2.jsonl, 用久的数据搭配v2的system prompt, 验证loss的问题
    save_path = "./release_data/es_predict.sft.v1.2.jsonl"
    save_depup_path = "./release_data/es_predict.sft.v1.2.dedup.jsonl"
    tools.save2jsonl(train_data, save_path)
    tools.save2jsonl(train_dedup_data, save_depup_path)
    # tools.save2jsonl(test_data, "./release_data/es_predict.test.jsonl")


def gen_straget_line_for_msc_dict(msc_dict, urls, n=5, temperature=0.9, summary="", must_start_with=""):
    summary_desc = get_summary_desc(-1, None)
    datetime = format_ts_ms_for_train(msc_dict[-1]['ts_ms'])
    msc_xml = psychic_tool.build_msc_prompt_by_msc_dict(msc_dict)
    prompt = es_predict_line_user_prompt.format(
        summary=summary_desc,
        datetime=datetime,
        msc_xml=msc_xml,
    )
    system_prompt = advisor_label_system_prompt_en_for_train

    item = dict(prompt=prompt)

    default_gpt_params = dict(
        max_tokens=300,
        min_tokens=5,
        top_p=0.95,
        top_k=50,
        temperature=temperature,
        repetition_penalty=1.1,
        length_penalty=1.2,
        n=n,
        stop=['<|eot_id|>', '``````json'],
        stop_token_ids=[128009],
        chat_template=gen_utils.model_type2chat_template['llama3'],
    ) 

    raw = gen_utils.req_vllm_api_pipeline(
        item, check_predict_gen_func, urls, system_prompt=system_prompt, return_muitl_resp=True, **default_gpt_params,
    )
    strategy_groups = []
    for i in raw:
        try:
            val = check_predict_gen_func(None, i)
        except:
            continue
        if not val:
            continue
        strategy_groups.append(val['res'])

    return strategy_groups
    # return res['res']['res']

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
    True: 有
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


def gen_predict_prompt(conversations, msg_idx, summaries=[]):
    msc_dict = conversations[:msg_idx]
    msc_dict = msc_dict[-23:]
    summary_desc = get_summary_desc(msg_idx, summaries)
    datetime = format_ts_ms_for_train(msc_dict[-1]['ts_ms'])
    # 这里不要.strip() 过去的好几版本和线上都是用的最后带换行的
    msc_xml = psychic_tool.build_msc_prompt_by_msc_dict(msc_dict)
    prompt = es_predict_line_user_prompt.format(
        summary=summary_desc,
        datetime=datetime,
        msc_xml=msc_xml,
    )
    return prompt

@script.command("gen_predict_tasks")
@click.option("--debug", default=True)
def gen_predict_tasks(debug):
    """es predict 在语料上生成predict输出分布"""
    from transformers import AutoTokenizer # 后面拼prompt要用到
    system_prompt = advisor_label_system_prompt_en_for_train
    sft_data_path = "/data3/public/data/v6_v8_src/sft_data.sum.v8.1.jsonl"
    sft_data = tools.load_jsonl(sft_data_path, max_size=10000 if debug else None)
    pair_id2standard_summary = gen_utils.load_pair_id2summary()
    for i in sft_data:
        pair_id = i['info']['pair_id']
        if pair_id in pair_id2standard_summary and not i['summaries']:
            i['summaries'] = pair_id2standard_summary[pair_id]

    tasks = []
    for item in sft_data:
        for s in item['sft_samples']:
            if s['msg_idx'] < 7:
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
            "/data/shi/models/psy-l3.1-8b.full.es_predict.v1.1.e1/",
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
        "gen_type": "list_of_dict",
        "max_tokens": 120,
        # "system_prompt": advisor_label_system_prompt_en_for_train,
        "model_keywords": "psy-l3.1-8b.full.es_predict",
    }
    tools.save2json(gen_config, "/data/shi/gen/es_predict_tasks.json.config", time_str="%m%d")
    tools.save2jsonl(tasks, "/tmp/es_predict_tasks.orig_dist.jsonl", time_str="%m%d")

@script.command("dedup_es_predict_tasks")
def dedup_es_predict_tasks():
    path = "/tmp/es_predict_tasks.orig_dist.jsonl.0716"
    tasks = tools.load_jsonl(path)
    done_paths = [
        "/data/shi/gen/es_predict_tasks.jsonl.0615.done",
    ]
    done_tasks = []
    for p in done_paths:
        done_tasks.extend(tools.load_jsonl(p))

    done_tasks_prompts = set([i['format_prompt'] for i in done_tasks])
    todo_tasks = []
    for i in tasks:
        if i['format_prompt'] in done_tasks_prompts:
            continue
        todo_tasks.append(i)
    tools.save2jsonl(todo_tasks, f"/data/shi/gen/{os.path.basename(path)}")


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

    if msc_dict:
        time_desc = format_ts_ms_for_train(msc_dict[-1]['ts_ms'] or time.time()*1000)
    else:
        time_desc = format_ts_ms_for_train(time.time()*1000)

    if isinstance(style_desc, dict):
        style_desc_str = build_style_desc(style_desc)
    else:
        style_desc_str = style_desc

    prompt = es_gen_reply_user_prompt.format(
        memory=memory_desc,
        style_desc=style_desc_str,
        begin_system=begin_system,
        msc_prompt=msc_prompt,
        strategy_definition=strategy_definition,
        strategy_direction=strategy_direction,
        star_name=star_name,
        style_code=style_code,
        time_desc=time_desc,
    )
    return prompt

def get_online_default_info(order_id):
    """线上 victory 的默认的star_info 的配置"""
    desc = """
Personality Traits: Nurturing, empathetic, and consistently reassuring with a positive outlook.
Language Style: Informal, highly affectionate, and repetitive. Uses consistent comforting phrases and terms of endearment, mixed with procedural questions.
Response Content: Provides direct, often positive predictions and simplified advice focused on patience and mindset. Integrates mystical terms, but lacks deep analytical reasoning.
Overall Atmosphere: Warm, highly supportive, and consistently hopeful, fostering comfort and reassurance.
"""
    user_id, star_id, ts_ms = order_id.split('_')
    pair_id = f"{user_id}|{star_id}"
    return dict(
        pair_id=pair_id,
        advisor_name='victory',
        style_code='000',
        style_desc=desc,
        order_id=order_id,
    )


# reply 模型批量出回复
@script.command("gen_reply_tasks_by_rewrite_predict")
@click.option("--debug", is_flag=True, default=False)
def gen_reply_tasks(debug):
    """
    return: list of dict
        - info:
        - sample:
        - now_strategy
        - next_strategy
        - msc_dict
        - format_prompt
    """
    paths = [
        '/data/shi/gen/es_predict.rewrite_A3.1.jsonl.done',
        '/data/shi/gen/es_predict.rewrite_A2.2.jsonl.done',
        '/data/shi/gen/es_predict.rewrite_A2.3.jsonl.done',
    ]
    data = []
    for p in paths:
        data.extend(tools.load_jsonl(p))
    pair_id2standard_summary = gen_utils.load_pair_id2summary()


    tasks = []
    label2lens = collections.defaultdict(list)
    for item in data:
        if item['now_predict']['Secondary_label'] == "A3.1":
            rw_ss = item['res']['rewrite_strategy']
        else:
            rw_ss = item['res']['strategy']
        if len(rw_ss.split()) <= 5:
            continue
        label2lens[item['now_predict']['Secondary_label']].append(len(rw_ss.split()))
        item['now_predict']['Strategy'] = rw_ss
        line = item['now_predict']

        strategy_definition = label2instruct_definition[line['Secondary_label']]
        strategy_direction = line['Strategy']

        summaries = pair_id2standard_summary.get(item['info']['pair_id'], None)
        summary = None
        if not item['sample']:
            import pdb;pdb.set_trace()
        if summaries:
            for j in summaries:
                if item['sample']['msg_idx'] >= j['end_idx']:
                    summary = j['summary']
                    break
        if summary:
            summary_desc = "\n" + psychic_tool.transfer_last_summary_dict2memory_v4(summary).strip()
        else:
            summary_desc = ""

        prompt = gen_reply_prompt(
            item['msc_dict'], 
            strategy_definition,
            strategy_direction,
            item['info']['advisor_name'],
            item['info']['style_code'],
            item['info']['style_desc'],
            summary_desc,
        )
        tasks.append(dict(
            prompt=prompt,
            info=item['info'],
            sample=item.get('sample', {}),
            now_strategy=line,
            next_strategy=[],
            msc_dict=item['msc_dict'],
            contain_summary=bool(summary),
        ))

    tools.print_label_count_and_label_lens_display(label2lens, title='label2rw strategys')
    for i in tqdm(tasks, desc='render prompt'):
        i['format_prompt'] = gen_utils.gen_formated_prompt(
            i['prompt'],
            es_gen_reply_system_prompt_v2, 
            "/data3/public/es_models/psy-l3.1-8b.full.es_predict.v1.1.e1/",
            "llama3"
        )
        del i['prompt']
    
    path = tools.save2jsonl(tasks, "/data/shi/gen/es_reply_tasks_by_rw_predict.jsonl", time_str="%m%d")

    gen_config = dict(
        type="completions",
        gen_type="str",
        generate_config={
            "temperature": 0.9,
            "n": 10,
            "stop": ['<|eot_id|>', '``````json'],
            "stop_token_ids": [128009],
            "max_tokens": 512,
        },
        model_keywords='psy-l3.1-8b.es.reply.sft.fptv7.v3.2511.e1'
    )
    tools.save2json(gen_config, path.replace(".jsonl", ".json.config"))

# step1 策略 生成回复prompt, 这是原始分布，还要走下面的函数调整一下分布
@script.command("build_reply_tasks_from_predict_results")
@click.option("--debug", is_flag=True)
@click.option("--format", default='dpo') #input path format: dpo, diy1(msc_dict, order_id)
def build_reply_tasks_from_predict_results(debug, format):
    paths = [
        # "/data/shi/gen/es_predict_tasks.jsonl.0615.done",

        # predict dpov1.1 模型输出的predict 策略分布
        "/data/shi/gen/es_predict_tasks.jsonl.0716.done",

        # "/data/shi/gen/es_predict_tasks.jsonl.merged.done",

        # predict 回应用户问题专项
        # "/data/shi/gen/es_predict.ruq_ctx.sft_output.jsonl.done"
    ]
    data = []
    for p in paths:
        data.extend(tools.load_jsonl(p, max_size=100 if debug else None))
    sft_data_path = "/data3/public/data/sft_data.sum.v8.1.jsonl.with_sum"
    sft_data = tools.load_jsonl(sft_data_path, max_size=10000 if debug else None)
    pair_id2standard_summary = gen_utils.load_pair_id2summary()
    pair_id2conv = {}
    for i in sft_data:
        pair_id2conv[i['info']['pair_id']] = i['conversation']
        pair_id = i['info']['pair_id']
        if pair_id in pair_id2standard_summary and not i['summaries']:
            i['summaries'] = pair_id2standard_summary[pair_id]

    counter = Counter()
    stat_counter = Counter()
    tasks = []
    for i in data:
        i = deepcopy(i)
        if "multi_res" not in i:
            continue

        all_predicts = i['multi_res']
        if format == 'diy1':
            i['info'] = get_online_default_info(i['order_id'])
            msg_idx = len(i['msc_dict'])
            summary = None
            msc_dict = i['msc_dict']
        else:
            pair_id = i['info']['pair_id']
            msg_idx = i['sample']['msg_idx']
            if pair_id not in pair_id2standard_summary:
                summaries = []
            else:
                summaries = pair_id2standard_summary[pair_id]
            summary = None
            for j in summaries:
                if msg_idx >= j['end_idx']:
                    summary = j['summary']
                    break
            msc_dict = pair_id2conv[pair_id][:msg_idx]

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
            if line['Secondary_label'] in forbid_tag:
                continue

            strategy_direction = line['Strategy']
            # conv = pair_id2conv[i['info']['pair_id']]

            prompt = gen_reply_prompt(
                msc_dict, 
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
                sample=i.get('sample', {}),
                now_strategy=line,
                next_strategy=next_strategy,
                msc_dict=msc_dict,
                contain_summary=bool(summary),
            ))
            counter[f"contain summary: {bool(summary)}"] += 1
            stat_counter[line['Secondary_label']] += 1

    cprint(counter)
    cprint(f"total tasks: {len(tasks)}")
    tools.rich_print_counter(stat_counter)
    data = tasks
    input("continue to save data")
    tools.save2jsonl(data, "/tmp/es_reply_tasks.orig_dist.jsonl", time_str="%m%d")

@script.command("adjust_reply_task_distribution")
@click.option("--debug", is_flag=True)
@click.option("--special_instruct", default='') # '', 'length'长度控制
@click.option("--split_by_label", default=False) # 按照标签存放
def adjust_reply_task_distribution(debug, special_instruct, split_by_label):
    try:
        import transformers
    except:
        logging.error("后面要拼prompt, 需要用到transformers, 请先安装")
        return
    path = tools.path_choose("/tmp", "es_reply_tasks")
    data = tools.load_jsonl(path, max_size=10000 if debug else None)
    counter = Counter()
    label2lens = collections.defaultdict(list)
    filter_data = []
    min_words = 4

    for i in tqdm(data):
        if i['now_strategy']['Secondary_label'] in forbid_tag:
            continue
        if len(i['now_strategy']['Strategy'].split()) < min_words:
            continue
        slabel = i['now_strategy']['Secondary_label']
        if special_instruct == 'length':
            item = deepcopy(i)
            item['now_strategy']['Strategy'] = "Comprehensively " + item['now_strategy']['Strategy'].lower()
            filter_data.append(item)
            item = deepcopy(i)
            item['now_strategy']['Strategy'] = "Briefly " + item['now_strategy']['Strategy'].lower()
            filter_data.append(item)
        counter[slabel] += 1
        label2lens[slabel].append(len(i['now_strategy']['Strategy'].split()))
        if not special_instruct:
            filter_data.append(i)

    predict_label2data = collections.defaultdict(list)

    for i in tqdm(filter_data, desc='render prompt'):
        i['format_prompt'] = gen_utils.gen_formated_prompt(
            i['prompt'],
            es_gen_reply_system_prompt_v2, 
            "/data3/public/es_models/psy-l3.1-8b.full.es_predict.v1.1.e1/",
            "llama3"
        )
        del i['prompt']
        predict_label2data[i['now_strategy']['Secondary_label']].append(i)

    predict_label2data_shuffle = collections.defaultdict(list)
    for k, v_list in predict_label2data.items():
        random.shuffle(v_list)
        predict_label2data_shuffle[k] = v_list
    print_label_count_and_label_lens_display(label2lens)
    input("continue?")
    gen_config = dict(
        type="completions",
        gen_type="str",
        generate_config={
            "temperature": 0.9,
            "n": 10,
            "stop": ['<|eot_id|>', '``````json'],
            "stop_token_ids": [128009],
            "max_tokens": 512,
        },
        model_keywords='psy-l3.1-8b.es.reply.sft.fptv7.v3.2511.e1'
    )

    # splited_save = False # 按标签存放
    if not split_by_label:
        base_name = "es_reply_tasks.jsonl"
        if special_instruct:
            base_name = f"es_reply_tasks.inst-{special_instruct}.jsonl"
        path = os.path.join("/data/shi/gen/", base_name)
        path = tools.save2jsonl(filter_data, path, time_str="%m%d")
        json_path = path.replace(".jsonl", ".json.config")
        tools.save2json(gen_config, json_path)
        return

    save_dir = "/data/shi/gen/es_reply_ruq_dpo_reply/"
    input(f"check save_dir: {save_dir}")
    if not os.path.exists(save_dir):
        os.makedirs(save_dir)
    for k, v_list in predict_label2data_shuffle.items():
        path = os.path.join(save_dir, f"es_reply_f_predict_dpo_{k}.jsonl")
        tools.save2jsonl(v_list, path)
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

# step2
@script.command("dedup_reply_candidates")
@click.option("--debug", default=False)
def dedup_reply_candidates(debug):
    import sentence_transformers # need for dedup_by_embedding
    path = tools.path_choose("/data/shi/gen/", ['es_strategy_reply', 'done'])
    data = tools.load_jsonl(path, max_size=1000 if debug else None)
    save_path = os.path.join("/tmp", os.path.basename(path)+".dedup.jsonl")

    counter = Counter()
    for item in tqdm(data):
        need_filter_ss = []
        msc_dict = item['msc_dict'][-23:]
        last3advisor_texts = [i['text'] for i in msc_dict if not i['from_user']][-3:]
        for j in item['multi_res']:
            if j in need_filter_ss:
                continue
            is_badcase, case_type = psychic_tool.judge_text_badcase_type(j)
            if is_badcase:
                need_filter_ss.append(dict(text=j, case_type=case_type))
                continue
            if repeat_group:=psychic_tool.sentence_contain_repeat_words(j, 3):
                need_filter_ss.append(dict(text=j, case_type="repeat 3 words", repeat_group=repeat_group))
                continue
            for k in last3advisor_texts:
                if repeat_group:=psychic_tool.sentence_contain_repeat_words(k+j, 3):
                    need_filter_ss.append(dict(text=j, case_type='repeat with last 3 advisor', repeat_group=repeat_group))
                    break

        for j in need_filter_ss:
            counter[j['case_type']] += 1

        need_filter_ss_texts = [k['text'] for k in need_filter_ss]
        ok_ss = [i for i in item['multi_res'] if i not in need_filter_ss_texts]
        ok_ss = tools.dedup_by_embedding(texts=ok_ss, threshold=0.8)
        item['candidates'] = ok_ss
        item['badcase_candidates'] = need_filter_ss
        del item['multi_res']

    tools.rich_print_counter(counter)
    tools.save2jsonl(data, save_path)


def filter_yes_begin_sentence(msc_dict, strategy_tag, candidate) -> bool:
    """
    过滤 yes开头的句子, -> True 表示可以过滤 False 表示不能过滤
    """
    if not candidate.lower().strip().startswith('yes'):
        return False
    if strategy_tag in ['A1.4', 'A4.1', 'A4.2', 'A2.2']:
        return True
    if strategy_tag in ['A3.1']:
        return False
    # last sentence is question
    user_msc = [i['text'] for i in msc_dict if i['from_user'] and tools.sentence_is_question(i['text'])]

    # 这些提问之后的yes 可以直接毙掉
    forbid_words = ['when', 'why', 'how', 'what', 'who']
    only_contain_forbid_word = True
    for text in user_msc:
        if not any([i in text.lower() for i in forbid_words]):
            only_contain_forbid_word = False
            break
    if only_contain_forbid_word:
        return True
    return False

def filter_es_badcase_factory(text) -> tuple[bool, str]:
    is_bad, reason = filter_es_reply_badcase(text)
    if is_bad:
        return is_bad, reason

    emoji_count = emoji.emoji_count(text, unique=False)
    if emoji_count >= 2:
        return True, 'emoji_count > 2'

    pattern = r'(?<!\w)[a-zA-Z_][a-zA-Z0-9_]*(\.[a-zA-Z_][a-zA-Z0-9_]*)*(?!\w)'
    matches = re.findall(pattern, text)
    matches = [i for i in matches if i]
    if matches:
        return True, 'contain var type text'

    is_bad, case_type = psychic_tool.judge_text_badcase_type(text)
    if is_bad:
        return is_bad, case_type
    if repeat_wrods := psychic_tool.sentence_contain_repeat_words(text, 4, 3):
        return True, f"repeat 4 words > 3: {repeat_wrods}"
    elif repeat_wrods := psychic_tool.sentence_contain_repeat_words(text, 3, 3):
        return True, f"repeat 3 words > 3: {repeat_wrods}"
    return False, ""

# step3 -- 废弃
@script.command("filter_badcase")
@click.option("--debug", default=False)
def filter_badcase(debug):
    path = tools.path_choose("/tmp", ['es_strategy_reply', 'done', 'dedup'])
    data = tools.yield_jsonl(path, max_size=50000 if debug else None)
    counter = Counter()

    need_check = []
    final_data = []
    for item in tqdm(data):
        removed_texts = []
        all_texts = item['candidates'] + [i['text'] for i in item['badcase_candidates']]
        item['badcase_candidates'] = []
        for i in all_texts:
            is_bad, reason = filter_es_badcase_factory(i)
            if is_bad:
                item['badcase_candidates'].append(dict(text=i, case_type=reason))
                removed_texts.append(i)

        item['candidates'] = [i for i in item['candidates'] if i not in removed_texts]
        counter['ok_candidates'] += len(item['candidates'])

        for i in item['badcase_candidates']:
            need_check.append(i)
            counter[i['case_type'].split(":")[0]] += 1
        final_data.append(item)

    tools.rich_print_counter(counter)
    tools.save2jsonl(need_check, "./tmp/check_es_filter_badcase.jsonl")
    # tools.save2jsonl(all_other_texts, "./tmp/check_es_filter_badcase.all_other_texts.jsonl")
    # input("continue to save data")
    tools.save2jsonl(final_data, path+".filter_badcase.jsonl")


@script.command("output_es_reply_selfmodel_config")
@click.option("--debug", default=False)
def output_es_reply_selfmodel_config(debug):
    gen_config = dict(
        gen_type="list_of_dict",
        require_keys=['text', 'grade'],
        key2vaild_values={
            'grade': ['good', 'bad'],
        },
        model_keywords="psy-qw3-8b.es.pvp.ft.0718.short.e1",
        system_prompt=pvp_rank_system_prompt_0718_shortened,
    )
    base_path = "/data/shi/gen" if not debug else "/tmp/gen_tasks"
    tools.save2json(gen_config, os.path.join(base_path, "es_reply.pvp_list_tasks.0718.selfpvp.json.config"), time_str="%m%d")


def filter_ctx_which_last_is_user(msc_dict):
    if not msc_dict or msc_dict[-1]['from_user'] is False:
        return False
    return True

tag2filter_msc_dict_func = {
    "A4": filter_ctx_which_last_is_user,
    "A3": filter_ctx_which_last_is_user,
}

# step4
@script.command("build_es_reply_pvp_list_task")
@click.option("--repeat_count", default=4, type=int)
@click.option("--debug", default=False)
def build_es_reply_pvp_list_task(debug, repeat_count):
    """使用pvp_list模型组es_dpo数据"""
    # 分组数据 
    candidate_paths = [
        '/tmp/es_v2_1_candidates/es_strategy_reply.v2.full.jsonl.0822.A4.1.done',
        '/tmp/es_reply_v2_1_dpo_reply_done/es_reply_f_predict_dpo_A4.1.jsonl.done',
        '/tmp/es_reply_v2_1_dpo_reply_done/es_reply_f_predict_dpo_A4.2.jsonl.done',
    ]
    path_suffix = 'A4'

    candidate_paths = [
        '/tmp/es_v2_1_candidates/es_strategy_reply.v2.full.jsonl.0822.A3.1.done',
        '/tmp/es_v2_1_candidates/es_strategy_reply.v2.full.jsonl.0822.A3.2.done',
        '/tmp/es_reply_v2_1_dpo_reply_done/es_reply_f_predict_dpo_A3.1.jsonl.done',
        '/tmp/es_reply_v2_1_dpo_reply_done/es_reply_f_predict_dpo_A3.2.jsonl.done',
    ]
    path_suffix = 'A3'

    candidate_paths = [
        '/tmp/es_v2_1_candidates/es_strategy_reply.v2.full.jsonl.0822.A2.1.done',
        '/tmp/es_reply_v2_1_dpo_reply_done/es_reply_f_predict_dpo_A2.1.jsonl.done',
    ]
    path_suffix = 'A2.1'

    candidate_paths = [
        "/tmp/es_reply_v2_1_dpo_reply_done/es_reply_f_predict_dpo_A2.2.jsonl.done",
        "/tmp/es_reply_v2_1_dpo_reply_done/es_reply_f_predict_dpo_A2.3.jsonl.done",
        "/data/shi/gen/es_v2_1_candidates/es_strategy_reply.v2.full.jsonl.0822.A2.3.done",
        "/data/shi/gen/es_v2_1_candidates/es_strategy_reply.v2.full.jsonl.0822.A2.2.done"
    ]
    path_suffix = 'A2.23'

    candidate_paths = [
        '/data/shi/gen/es_reply_v2_1_dpo_reply_r111/es_reply_f_predict_dpo_A1.4.jsonl.done',
        '/data/shi/gen/es_reply_v2_1_dpo_reply_r111/es_reply_f_predict_dpo_A2.2.jsonl.done',
        '/data/shi/gen/es_reply_v2_1_dpo_reply_r111/es_reply_f_predict_dpo_A2.3.jsonl.done',
        '/data/shi/gen/es_reply_v2_1_dpo_reply_r111/es_reply_f_predict_dpo_A2.1.jsonl.done',
        '/data/shi/gen/es_reply_v2_1_dpo_reply_r111/es_reply_f_predict_dpo_A2.4.jsonl.done',
        '/data/shi/gen/es_reply_v2_1_dpo_reply_r111/es_reply_f_predict_dpo_A2.5.jsonl.done',
        '/data/shi/gen/es_reply_v2_1_dpo_reply_r111/es_reply_f_predict_dpo_A3.1.jsonl.done',
        '/data/shi/gen/es_reply_v2_1_dpo_reply_r111/es_reply_f_predict_dpo_A3.2.jsonl.done',
        '/data/shi/gen/es_reply_v2_1_dpo_reply_r111/es_reply_f_predict_dpo_A4.1.jsonl.done',
        '/data/shi/gen/es_reply_v2_1_dpo_reply_r111/es_reply_f_predict_dpo_A4.2.jsonl.done',
        '/data/shi/gen/es_reply_v2_1_dpo_reply_r111/es_reply_f_predict_dpo_A5.1.jsonl.done'
    ]
    path_suffix = 'all'

    candidate_paths = [
        '/data/shi/gen/es_reply_tasks_by_rw_predict.jsonl.1121.done'
    ]
    path_suffix = 'rw'

    data = []
    for path in candidate_paths:
        data.extend(tools.load_jsonl(path, max_size=5000 if debug else None))

    tasks = []
    max_counter = Counter()
    group_counter = Counter()
    ctx_count = set()

    counter = Counter()
    for item in tqdm(data, desc="Processing items"):
        candidates = item['multi_res'] 

        badcase_candidates = []
        ok_candidates = []
        for i in candidates:
            is_bad, reason = filter_es_badcase_factory(i)
            if is_bad:
                badcase_candidates.append(dict(text=i, case_type=reason))
            else:
                ok_candidates.append(i)

        # ok_candidates_dedup = tools.dedup_by_text_radious(ok_candidates, threshold=0.8)
        ok_candidates_dedup = list(set(ok_candidates))
        ok_candidates_dedup = [i for i in ok_candidates_dedup if len(i.split()) < 100]

        if len(ok_candidates_dedup) < 5:
            counter['candidates < 5'] += 1
            continue

        item['candidates'] = ok_candidates_dedup
        item['badcase_candidates'] = badcase_candidates

        msc_dict = item['msc_dict'][-23:]
        tag = path_suffix if path_suffix.startswith('A') else item['now_strategy']['Secondary_label']
        if tag in tag2filter_msc_dict_func and not tag2filter_msc_dict_func[tag](msc_dict):
            counter['ctx被过滤'] += 1
            continue
        time_desc = format_ts_ms_for_train(msc_dict[-1]['ts_ms'])
        msc_prompt = psychic_tool.build_msc_with_time_pass(msc_dict)
        strategy_label = item['now_strategy']['Secondary_label']
        strategy_definition = label2instruct_definition[strategy_label]
        strategy_direction = item['now_strategy']['Strategy']
        if max_counter[strategy_label] > 3 and debug:
            counter['单个ctx踩点不超过3个 | debug'] += 1
            continue

        if max_counter[strategy_label] > 50000:
            counter['单个 tag 踩点不超过5w'] += 1
            continue

        unique_id = (
            dict_to_frozenset(item['info']),
            dict_to_frozenset(item['sample']),
            dict_to_frozenset(item['now_strategy']),
        )
        if unique_id in ctx_count:
            counter['unique_id in ctx_count'] += 1
            continue
        ctx_count.add(unique_id)

        item['candidates'] = item['candidates'][:10]
        group_texts = gen_utils.shuffle_text2group(item['candidates'], repeat=repeat_count, max_batch_size=6, min_batch_size=3)
        group_counter[len(group_texts)] += 1
        for texts in group_texts:
            text_list = "\n".join([f"<text>{i}</text>" for i in texts])
            prompt = es_list_pvp_user_prompt_v2.format(
                time_desc=time_desc,
                msc_prompt=msc_prompt,
                strategy_definition=strategy_definition,
                strategy_direction=strategy_direction,
                text_list=text_list,
            )
            old_info = deepcopy(item)
            del_keys = ['prompt', 'output', 'multi_res', 'format_prompt', 'res', 'next_strategy', 'msc_dict', 'candidates', 'badcase_candidates', 'contain_summary', 'model_info']
            for k in del_keys:
                if k in old_info:
                    del old_info[k]
            tasks.append(
                dict(
                    prompt=prompt.strip(),
                    text_group=texts,
                    filtered_reply=item['badcase_candidates'],
                    **old_info
                )
            )

        max_counter[strategy_label] += 1 if len(group_texts) else 0

    # tools.execute_tasks_concurrently_for_item(data, warp_func, max_workers=50)
    cprint("Len(ctx_count):", len(ctx_count))
    tools.rich_print_counter(counter)

    gen_config = dict(
        gen_type="list_of_dict",
        require_keys=['text', 'grade'],
        key2vaild_values={
            'grade': ['good', 'bad'],
        },
        model_keywords="qw3.4b.es_pvp.0822.sft",
        system_prompt=pvp_rank_system_prompt_0718_shortened,
    )
    tools.rich_print_counter(group_counter, "每个ctx下的组数")
    tools.rich_print_counter(max_counter, "子任务占比")
    base_path = "/data/shi/gen" if not debug else "/tmp/gen_tasks"
    input("continue to save data")
    tools.save2jsonl(tasks, os.path.join(base_path, f"es_reply.pvp_list_tasks.{path_suffix}.repeat_{repeat_count}.jsonl"), time_str="%m%d")
    tools.save2json(gen_config, os.path.join(base_path, f"es_reply.pvp_list_tasks.{path_suffix}.repeat_{repeat_count}.json.config"), time_str="%m%d")

# 根据es pvp 跑的多组排序的结果，把good/bad/badacse 计算出来 -> make_final_dpo_pairs
@script.command("cal_es_good_and_bad_for_pvp_list_by_elo_ranking")
@click.option("--debug", default=False)
@click.option("--good_bonus", default=100, type=int, help="判定为good时的加分")
@click.option("--bad_penalty", default=100, type=int, help="判定为bad时的减分")
@click.option("--initial_elo", default=1500, type=int, help="初始ELO分数")
@click.option("--k_factor", default=32, type=int, help="ELO评分变化系数")
def cal_es_good_and_bad_by_elo_ranking(debug, good_bonus, bad_penalty, initial_elo, k_factor):
    """
    使用ELO评分系统重新组织pair, 根据相对顺序排名计算ELO分数,
    然后根据good/bad判定进行加分/减分，最终输出排序+分数的列表
    """
    from elo_ranker import EloRanker
    
    base_dir = "/tmp/gen_tasks"
    base_dir = "/data/shi/gen/"
    done_file_path = tools.path_choose(base_dir, ['es_reply', 'pvp_list_tasks', 'done'])
    done_data = tools.load_jsonl(done_file_path, max_size=1000 if debug else None)
    
    for_final_data = []  # 最终输出的数据
    counter = Counter()
    unique_id2rank_items = collections.defaultdict(list)
    
    # 按unique_id分组数据
    for item in done_data:
        if not item:
            continue
        unique_id = (
            dict_to_frozenset(item['info']),
            dict_to_frozenset(item['sample']),
            dict_to_frozenset(item['now_strategy'])
        )
        unique_id2rank_items[unique_id].append(item)

    all_final_scores = []
    
    items_lens = []
    for unique_id, items in tqdm(unique_id2rank_items.items(), desc="Processing unique items"):
        items_lens.append(len(items))
        # 为每个unique_id创建一个ELO评分器
        elo_ranker = EloRanker(k_factor=k_factor)
        
        # 收集所有文本
        all_texts = set()
        for item in items:
            all_texts.update(item['text_group'])
            all_texts.update(i['text'] for i in item['filtered_reply'])
        
        # 初始化所有文本的ELO分数
        for text in all_texts:
            elo_ranker.add_text(text, initial_elo)
        
        # 根据排名结果更新ELO分数
        for item in items:
            ranked_res = item['res']
            k = len(ranked_res)
            if k <= 1:
                continue
            
            # 根据排名顺序进行两两比较，更新ELO分数
            for i in range(k):
                for j in range(i + 1, k):
                    text_a = ranked_res[i]['text']
                    text_b = ranked_res[j]['text']
                    
                    # 排名靠前的获胜
                    result = 1.0  # text_a 胜 text_b
                    elo_ranker.update_rating(text_a, text_b, result)
        
        # 过滤badcase文本
        badcase_texts = []
        for text in all_texts:
            is_bad, reason = filter_es_badcase_factory(text)
            if is_bad:
                reason = reason.split(":")[0]
                badcase_texts.append(dict(text=text, reason=reason))
        
        badcase_text_set = {i['text'] for i in badcase_texts}
        
        # 获取ELO排名和分数
        elo_rankings = elo_ranker.get_rankings()
        
        # 根据good/bad判定调整分数
        adjusted_rankings = []
        good_texts = []
        bad_texts = []
        
        for text, elo_score in elo_rankings:
            if text in badcase_text_set:
                continue
                
            # 根据ELO分数判断good/bad
            # 这里可以根据需要调整阈值
            if elo_score >= initial_elo + 50:  # 高于初始分数50分以上认为是good
                adjusted_score = elo_score + good_bonus
                good_texts.append(text)
                counter['good_text'] += 1
            elif elo_score <= initial_elo - 50:  # 低于初始分数50分以上认为是bad
                adjusted_score = elo_score - bad_penalty
                bad_texts.append(text)
                counter['bad_text'] += 1
            else:
                adjusted_score = elo_score
                counter['medium_text'] += 1
            
            adjusted_rankings.append({
                'text': text,
                'elo_score': elo_score,
                'adjusted_score': adjusted_score,
                'rank': len(adjusted_rankings) + 1
            })
            all_final_scores.append(adjusted_score)
        
        counter['badcase_text'] += len(badcase_texts)
        
        if not good_texts:
            counter['no_good_texts_found'] += 1
            continue
        
        # 保存结果
        first_item = items[0]
        for_final_data.append(dict(
            info=first_item['info'],
            sample=first_item['sample'],
            strategy=first_item['now_strategy'],
            good_texts=good_texts,
            bad_texts=bad_texts,
            badcase_texts=badcase_texts,
            elo_rankings=adjusted_rankings,  # 新增：包含排序和分数的列表
        ))

    tools.rich_print_counter(counter)
    
    counter = [i['strategy']['Secondary_label'] for i in for_final_data]
    tools.rich_print_counter(Counter(counter), 'reply 二级标签分布')
    # 保存结果
    base_path = os.path.basename(done_file_path)
    output_path = f"./tmp/{base_path}" + ".cal_elo"
    tools.save2jsonl(for_final_data, output_path)
    
    cprint(f"ELO评分参数: 初始分数={initial_elo}, K因子={k_factor}, Good加分={good_bonus}, Bad减分={bad_penalty}")

# pvp_strategy, 数据生产用于蒸馏
@script.command("build_es_pvp_for_gen_data")
@click.option("--debug", default=False)
@click.option("--dedup_by_embedding", default=False)
@click.option("--repeat_count", default=2, type=int)
def build_es_pvp_for_gen_data(debug, dedup_by_embedding, repeat_count):
    import sentence_transformers
    path = "/data/shi/gen/es_strategy_reply.jsonl.0616.done"
    data = tools.load_jsonl(path, max_size=100 if debug else None)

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
            if psychic_tool.is_badcase_output(j) or psychic_tool.sentence_contain_repeat_words(j, 3):
                need_filter_ss.append(j)
                continue
            for k in last3advisor_texts:
                if psychic_tool.sentence_contain_repeat_words(k+j, 3):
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
@click.option("--path_suffix", default="", required=True) # 可能不同的子项分不同的文件处理的
def make_final_dpo_pairs(debug, path_suffix):

    from template.ctx_label import label2instruct_definition, strategy_instruct_format, label2simple_zh
    path = tools.path_choose("./tmp/", ".cal_elo")
    data = tools.load_jsonl(path, max_size=30000 if debug else None)
    if path_suffix and path_suffix not in path:
        cprint("path_suffix: {} not in path: {}".format(path_suffix, path), style='red')
        input("check")
    
    kind2counte = collections.defaultdict(lambda : Counter())
    strategy2chosen_lens = collections.defaultdict(list)
    strategy2chosen_diff_reject_lens = collections.defaultdict(list)

    exist_ctx_ids = set()

    def warp_func_by_pvp_list(item):
        pairs = []
        good_texts = item['good_texts']
        bad_texts = item['bad_texts']
        idx = 0
        badcase_texts = item['badcase_texts']
        ctx_id = item['info']['pair_id'] + "_" + str(item['sample']['msg_idx'])
        if ctx_id in exist_ctx_ids:
            return []
        exist_ctx_ids.add(ctx_id)

        while len(pairs) < 8:
            idx += 1
            if not good_texts or not bad_texts or idx > len(good_texts) or idx > len(bad_texts):
                break

            good_text, bad_text = good_texts[idx % len(good_texts)], bad_texts[-idx % len(bad_texts)]
            if abs(len(good_text.split()) - len(bad_text.split())) > 15:
                continue

            pairs.append(dict(
                chosen=good_text,
                rejected=bad_text,
                pair_type='p v n',
            ))
        # if not bad_texts:
        #     pairs.extend(make_pvp_by_lens(good_texts))

        if badcase_texts:
            gt = random.choices(good_texts, k=min(len(good_texts), len(badcase_texts)*3))
            # 一个badcase踩3次
            for g, b in zip(gt, badcase_texts*2):
                if abs(len(g.split()) - len(b['text'].split())) > 15:
                    continue
                pairs.append(dict(
                    chosen=g,
                    rejected=b['text'],
                    pair_type='p v badcase: {}'.format(b['reason'].split(":")[0]),
                ))

        for p in pairs:
            kind2counte['pair_type'][p['pair_type']] += 1
            kind2counte['dpo length diff']['chosen > rejected {}'.format(len(p["chosen"]) > len(p["rejected"]))] += 1
            kind2counte['strategy'][item['strategy']['Secondary_label']] += 1
            strategy2chosen_lens[item['strategy']['Secondary_label']].append(len(p["chosen"].split()))
            strategy2chosen_diff_reject_lens[item['strategy']['Secondary_label']].append(len(p["chosen"].split()) - len(p["rejected"].split()))
            chosen_unbroken = has_long_unbroken_text(p['chosen'])
            rejected_unbroken = has_long_unbroken_text(p['rejected'])
            kind2counte['unbroken text']['chosen {}, rejected {}'.format(chosen_unbroken, rejected_unbroken)] += 1
            chosen_contain_time = bool(contain_time_words(p['chosen']))
            rejected_contain_time = bool(contain_time_words(p['rejected']))
            if item['strategy']['Secondary_label'] == "A2.5":
                kind2counte['contain time']['chosen {}, rejected {}'.format(chosen_contain_time, rejected_contain_time)] += 1
            
        return pairs

    pair_id2dpo_samples = collections.defaultdict(list)
    for i in data:
        instruction = strategy_instruct_format.format(
            strategy_definition=label2instruct_definition[i['strategy']['Secondary_label']],
            strategy_direction=i['strategy']['Strategy'],
        )
        dpo_pairs = warp_func_by_pvp_list(i)
        if not dpo_pairs:
            continue

        pair_type2pairs = collections.defaultdict(list)
        for p in dpo_pairs:
            pair_type2pairs[p['pair_type']].append(p)

        i['dpo_samples'] = []
        for p, pairs in pair_type2pairs.items():
            kind2counte['pair_num_counter'][len(pairs)] += 1
            i['dpo_samples'].append(
                {
                    "msg_idx": i['sample']['msg_idx'],
                    "origin_text": i['sample']['origin_text'],
                    "instruction": instruction.strip(),
                    "dpo_pairs": pairs,
                    "sample_reason": "es | " + p + " | " + i['strategy']['Secondary_label'],
                    "is_fold": False,
                }
            )

        pair_id2dpo_samples[i['info']['pair_id']].extend(i['dpo_samples'])

    for k, counter in kind2counte.items():
        tools.rich_print_counter(counter, k)
        cprint("="*10)
    
    print_label_count_and_label_lens_display(strategy2chosen_lens, "不同策略对应的chosen长度")
    print_label_count_and_label_lens_display(strategy2chosen_diff_reject_lens, "不同策略对应的chosen长度与rejected长度的差值")
    input("check")

    sft_data_path = "/data3/public/data/sft_data.sum.v8.1.jsonl.with_sum"
    sft_data = tools.load_jsonl(sft_data_path)
    pair_id2sft_item = {i['info']['pair_id']: i for i in sft_data}

    final_data = []
    counter = Counter()

    for pair_id, dpo_samples in pair_id2dpo_samples.items():
        if pair_id not in pair_id2sft_item:
            counter['not found pair_id'] += 1
            continue
        final_data.append(dict(
            conversation=pair_id2sft_item[pair_id]['conversation'],
            info=pair_id2sft_item[pair_id]['info'],
            dpo_samples=dpo_samples,
            summaries=pair_id2sft_item[pair_id]['summaries'],
            # summaries=pair_id2standard_summary.get(pair_id, []),
        ))
        counter['ctxs'] += len(dpo_samples)
    cprint(counter)
    # v1 用了新版的pvp prompt
    # v1.1 加上了权重排序
    # v1.2 加上消极话术在pvp prompt中
    if path_suffix:
        path_suffix = "." + path_suffix
    tools.save2jsonl(final_data, f"./es_subitem_dpo_v2.1/es_dpo_data.{path_suffix}.jsonl", time_str="%m%d")


def load_rewrited_data():
    data = tools.load_jsonl("/data/shi/gen/es_rewrite.split.jsonl.done")
    todo_texts = tools.load_jsonl("./save/todo_rewrite_texts.jsonl")
    origin_text2splited = collections.defaultdict(list)
    for i in data:
        rw_text = i['res'].split("</think>", 1)[-1].strip()
        if i['text'].strip()[-1] in ["?", ".", ","]:
            if rw_text.strip()[-1] != i['text'].strip()[-1]:
                rw_text = rw_text.strip() + i['text'].strip()[-1]
        rw_text = rw_text.capitalize()
        i['rw_text'] = rw_text.replace("\n", " ").replace("—", " ")
        origin_text2splited[i['origin_text']].append(i)

    text2rw_text = {}
    for origin_text, splited in origin_text2splited.items():
        splited.sort(key=lambda x: x['origin_idx'])
        if len(splited) != splited[-1]['origin_idx'] + 1:
            continue
        merged_texts = " ".join([i['rw_text'].strip() for i in splited])
        if abs(len(merged_texts.split()) - len(origin_text.split())) > 10:
            continue
        if origin_text not in todo_texts:
            continue
        text2rw_text[origin_text] = merged_texts
    return text2rw_text

# 在v1的基础上, 做逻辑过滤和改写
@script.command("fix_sft_v1_data")
@click.option("--debug", default=True)
def fix_sft_v1_data(debug):
    path = "./release_data/strategy_sft.v1.jsonl"
    data = tools.load_jsonl(path, max_size=1000 if debug else None)
    counter = Counter()
    text2rw_text = load_rewrited_data()
    # text2rw_text = {}
    label2counter = Counter()
    label2strategy_lens = collections.defaultdict(list)
    for i in tqdm(data):
        filted_samples = []
        for s in i['instruct_samples']:
            is_bad, reason = filter_es_badcase_factory(s['rw_text'])
            if is_bad:
                reason_short = reason.split(":")[0].strip()
                counter[reason_short] += 1
            else:
                counter['ok'] += 1
                filted_samples.append(s)
            if s['rw_text'] in text2rw_text:
                s['rw_text'] = text2rw_text[s['rw_text']]
                counter['rewrited'] += 1
        i['instruct_samples'] = filted_samples
        for j in i['instruct_samples']:
            tag = j['sample_reason'].split(" - ")[-1]
            label2strategy_lens[tag].append(len(j['rw_text'].split()))
            label2counter[tag] += 1
    tools.save2jsonl(data, "./release_data/strategy_sft.v1.1.jsonl")
    tools.rich_print_counter(counter)

    print_label_count_and_label_lens_display(label2strategy_lens, "策略长度分布")

@script.command("update_benchmark_data")
def update_benchmark_data():
    path = "/data/shi/gen/es_strategy_reply.benchmark.jsonl"
    output_path = "/data/shi/gen/es/es_strategy_reply.benchmark.jsonl.v2"

    path = "/data/shi/gen/es_strategy_reply.jsonl.0716"
    output_path = "/data/shi/gen/es_strategy_reply.jsonl.sftv1.1.0728"

    old_system_prompt = es_gen_reply_system_prompt.strip()
    new_system_prompt = es_gen_reply_system_prompt_v2.strip()
    data = tools.load_jsonl(path)
    for i in data:
        i['format_prompt'] = i['format_prompt'].replace(old_system_prompt, new_system_prompt)
        assert new_system_prompt in i['format_prompt']
    tools.save2jsonl(data, output_path)

@script.command('format_es_pvp_finetune_data')
def format_es_pvp_finetune_data_sharegpt():
    """es 做数据的pvp think 模型, 从qwq32b 蒸馏到8b左右的量级上"""
    # path = "/data/shi/gen/es_reply.pvp_list_tasks.0718.repeat_1.jsonl.0721.done"
    # path = "/data/shi/gen/es_reply.pvp_list_tasks.0718.repeat_1.jsonl.0812.done"
    # config_path = "/data/shi/gen/es_reply.pvp_list_tasks.0718.repeat_1.json.config.0721"
    path = "/data/shi/gen/normal_pvp_0718.dpo_tasks.jsonl.0910.done"
    config_path = "/data/shi/gen/normal_pvp_0718.by_qwq.json.config.0910"
    config = tools.load_json(config_path)
    data = tools.load_jsonl(path)

    counter = Counter()
    lens = []
    openai_dataset_shortened = []
    for i in tqdm(data):
        if len(i['think'].split()) < 20 and len(i['think']) < 20:
            cprint(i['think'])
            import pdb;pdb.set_trace()
            counter['think len < 20'] += 1
            continue
        if "排序" not in i['think']:
            counter['排序 not in think'] += 1
            continue
        if len(i['think']) > 3000:
            counter['think len > 3000'] += 1
            continue
        lens.append(len(i['think']))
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


target2path = {
    "sftv1": "./release_data/strategy_sft.v1.jsonl",
    "sftv1.1": "./release_data/strategy_sft.v1.1.jsonl",
}

@script.command("search_corpus")
@click.option("--target", type=click.Choice(target2path.keys()), required=True)
def search_corpus(target):
    path = target2path[target]
    sft_data = tools.yield_jsonl(path)
    keywords = ['rejoin me', 'join me', 'service', 'add time', 'add credit']
    title2counter = collections.defaultdict(Counter)
    for i in sft_data:
        for sample in i['instruct_samples']:
            if any(k in sample['rw_text'] for k in keywords):
                # cprint(sample['rw_text'])
                title2counter['add time'][sample['sample_reason']] += 1
            else:
                title2counter['add time']['ok'] += 1
            
            pattern = r'(?<!\w)[a-zA-Z_][a-zA-Z0-9_]*(\.[a-zA-Z_][a-zA-Z0-9_]*)*(?!\w)'
            matches = re.findall(pattern, sample['rw_text'])
            matches = [i for i in matches if i]
            if matches:
                title2counter['code type text']['contain'] += 1
            else:
                title2counter['code type text']['ok'] += 1

        for sample in i['instruct_samples']:
            msg_idx = sample['msg_idx']
            for j in i['conversation'][:msg_idx][:-3:-1]:
                similarity = difflib.SequenceMatcher(None, sample['rw_text'], j['text']).ratio()
                if similarity > 0.8:
                    # cprint("rw_text: ", sample['rw_text'])
                    # cprint("j['text']: ", j['text'])
                    # cprint("-"*30)
                    title2counter['repeat msg'][sample['sample_reason']] += 1
                else:
                    title2counter['repeat msg']['ok'] += 1


    for title, counter in title2counter.items():
        tools.rich_print_counter(counter, title)


def contain_time_words(text):
    words = [
        'January', 'February', 'March', 'April', 'June', 'July', 'August', 'September', 'October', 'November', 'December',
        'week', 'month', 'year',
    ]
    for i in words:
        if i.lower() in text.lower().split():
            return i
    return False

@script.command("merge_dpo_data")
def merge_dpo_data():
    paths = [
        "/tmp/es_dpo_data.A1.4.jsonl.v1.fix",
        "./release_data/es_rdpo_data.jsonl.0813"
    ]
    final_data = []
    for path in paths:
        final_data.extend(tools.load_jsonl(path))

    strategy2chosen_lens = collections.defaultdict(list)
    counter = Counter()

    for item in final_data:
        for dpo_sample in item['dpo_samples']:
            ss_name = dpo_sample['sample_reason'].split("|")[-1].strip()
            for pair in dpo_sample['dpo_pairs']:
                strategy2chosen_lens[ss_name].append(len(pair['chosen'].split()))
                if len(pair['chosen'].split()) > len(pair['rejected'].split()):
                    counter['chosen > rejected'] += 1
                else:
                    counter['chosen <= rejected'] += 1

    tools.rich_print_counter(counter)
    print_label_count_and_label_lens_display(strategy2chosen_lens, "不同策略对应的chosen长度")

    tools.save2jsonl(final_data, "./release_data/es_dpo_data.finetune.jsonl.0813")


@script.command()
def filter_empathy_ctx():
    ctx_judge_path = "/data/shi/gen/empathy_ctx_judge.jsonl.0924.done"
    ok_ctx_ids = set()
    for item in tools.load_jsonl(ctx_judge_path):
        if item['res'].strip().lower() != 'true':
            continue
        ok_ctx_ids.add(item['info']['pair_id'] + "_" + str(item['sample']['msg_idx']))
    cprint("ok_ctx_ids: ", len(ok_ctx_ids))

    path = "./es_subitem_dpo_v2.1/es_dpo_data.A4.jsonl.0925"
    data = tools.load_jsonl(path)
    final_data = []
    for item in data:
        ok_samples = []
        for sample in item['dpo_samples']:
            if item['info']['pair_id'] + "_" + str(sample['msg_idx']) in ok_ctx_ids:
                ok_samples.append(sample)
        item['dpo_samples'] = ok_samples
        if item['dpo_samples']:
            final_data.append(item)
    tools.save2jsonl(final_data, "./es_subitem_dpo_v2.1/es_dpo_data.A4.jsonl.0925.fix_ctx.jsonl")


@script.command("stat_es_dpo_data")
@click.option("--path", type=click.Path(exists=True))
@click.option("--check_dpo_pair", default="")
def stat_es_dpo_data(path, check_dpo_pair):
    data = tools.load_jsonl(path)
    type2counter = collections.defaultdict(lambda : Counter())
    user_star_pairs = set()
    type2zh = {
        "each pair dpo_samples lens": "每个user-star pair的dpo_samples数量",
        "pair_type": "dpo_pair的类型",
    }

    for item in data:
        # type2counter['each pair dpo_samples lens'][len(item['dpo_samples'])] += 1
        user_star_pairs.add(item['info']['pair_id'])
        for sample in item['dpo_samples']:
            for pair in sample['dpo_pairs']:
                type2counter['pair_type'][pair['pair_type']] += 1
                if check_dpo_pair and check_dpo_pair in pair['pair_type'] and random.random() < 0.05:
                    ctx = item['conversation'][:sample['msg_idx']]
                    cprint(ctx[-5:])
                    cprint(sample['instruction'])
                    cprint("-"*30)
                    tools.zhprint(pair['chosen'])
                    cprint(pair['chosen'])
                    cprint("-"*30)
                    tools.zhprint(pair['rejected'])
                    cprint(pair['rejected'])
                    cprint("-"*30)
                    cprint(sample['sample_reason'])
                    input("check")
    
    for name, counter in type2counter.items():
        tools.rich_print_counter(counter, type2zh.get(name, name))

    cprint("user-star_pairs set lens:", len(user_star_pairs))


@script.command("split_rw_data_from_A2.3")
def split_rw_data():
    """把mwz之前给的数据中的改写数据单独挑出来"""
    path = "./es_subitem_dpo_v2.1/es_A2.3_rewrite_dpo_0926.jsonl.TRASH"
    data = tools.load_jsonl(path)
    ok_data = []
    for item in data:
        for sample in item['dpo_samples']:
            pairs = sample['dpo_pairs']
            # for i in pairs:
            #     if len(i['chosen']) == 0:
            #         import pdb; pdb.set_trace()
            pairs = [i for i in pairs if 'rw' in i['pair_type'] and len(i['chosen']) > 0]
            sample['dpo_pairs'] = pairs
        item['dpo_samples'] = [i for i in item['dpo_samples'] if i['dpo_pairs']]
        if item['dpo_samples']:
            ok_data.append(item)
    tools.save2jsonl(ok_data, "./es_subitem_dpo_v2.1/es_A2.3.only_rw.0926.jsonl")

@script.command("merge_es_dpo_data")
@click.option("--debug", default=True)
def merge_es_dpo_data(debug):
    paths = os.listdir("./es_subitem_dpo_v2.1")
    paths = [i for i in paths if ".TRASH" not in i]
    cprint("paths:", paths)
    paths = [os.path.join("./es_subitem_dpo_v2.1", i) for i in paths]
    # sft_data = tools.load_jsonl("/data2/public/data/sft_data.sum.v8.1.jsonl")

    valid_tag = ['A1.4', 'A2.1', 'A2.2', 'A2.3', 'A2.4', 'A2.5', 'A3.1', 'A3.2', 'A3.3', 'A3.4', 'A4.1', 'A4.2', 'A5.1', 'A5.2', 'A5.3', 'A5.4']

    pair_id2dpo_samples = collections.defaultdict(list)
    for path in paths:
        data = tools.load_jsonl(path, max_size=1000 if debug else None)
        for item in data:
            pair_id = item['info']['pair_id']

            dpo_samples = []
            for sample in item['dpo_samples']:
                origin_sample_reason = sample['sample_reason']
                sample['sample_reason'] = sample['sample_reason'].split("es |", 1)[-1].strip()
                es_tag = sample['sample_reason'].split("|", 1)[-1].strip()
                if es_tag not in valid_tag:
                    cprint('sample reason may error: ', origin_sample_reason, style='red')
                    import pdb; pdb.set_trace()

                instruct_desc = label2instruct_definition[es_tag]
                if instruct_desc not in sample['instruction']:
                    cprint('sample instruction may error: ', sample['instruction'], style='red')
                    import pdb; pdb.set_trace()
                if es_tag == "A2.5" and random.random() < 0.3:
                    continue
                dpo_samples.append(sample)

            pair_id2dpo_samples[pair_id].extend(dpo_samples)

    final_data = []
    for pair_id, dpo_samples in pair_id2dpo_samples.items():
        final_data.append(dict(
            info=dict(pair_id=pair_id),
            dpo_samples=dpo_samples,
        ))

    stat_type2counter = collections.defaultdict(Counter)
    es_label2chosen_lens = collections.defaultdict(list)
    es_label2reject_lens = collections.defaultdict(list)
    for item in final_data:
        for sample in item['dpo_samples']:
            es_tag = sample['sample_reason'].split("|", 1)[-1].strip()
            for dpo_pair in sample['dpo_pairs']:
                es_label2chosen_lens[es_tag].append(len(dpo_pair['chosen'].split()))
                es_label2reject_lens[es_tag].append(len(dpo_pair['rejected'].split()))
    
    print_label_count_and_label_lens_display(es_label2chosen_lens, "不同策略对应的chosen长度")
    print_label_count_and_label_lens_display(es_label2reject_lens, "不同策略对应的reject长度")

    input("check, next step is merge to sft item")
    sft_data = tools.load_pkl("/data3/public/data/sft_data.sum.v8.1.with_sum.pkl")
    pair_id2sft_item = {i['info']['pair_id']: i for i in sft_data}
    ctx_ids = set()
    for item in final_data:
        pair_id = item['info']['pair_id']
        if pair_id not in pair_id2sft_item:
            stat_type2counter['error']['not found pair_id'] += 1
            continue
        item['conversation'] = pair_id2sft_item[pair_id]['conversation']
        item['info'] = pair_id2sft_item[pair_id]['info']
        item['dpo_samples'] = item['dpo_samples']
        item['summaries'] = pair_id2sft_item[pair_id]['summaries']

        # for stat
        stat_type2counter['stat']['total_user_star_pair'] += 1
        for sample in item['dpo_samples']:
            ctx_id = pair_id + "_" + str(sample['msg_idx'])
            ctx_ids.add(ctx_id)
            stat_type2counter['stat']['ctx_sample_nums (pair_id+msg_idx+instruct)'] += 1
            stat_type2counter['stat']['dpo_pairs_count'] += len(sample['dpo_pairs'])

    stat_type2counter['stat']['ctx_ids (pair_id + msg_idx)'] = len(ctx_ids)
    for name, counter in stat_type2counter.items():
        tools.rich_print_counter(counter, name)

    tools.save2jsonl(final_data, "./release_data/es_dpo_data.v2.1.1.jsonl")


# 验证一下用embedding 筛选es 重复回应用户问题的标签
@script.command()
@click.option("--debug", is_flag=True)
def validate_es_repeat_reply_filter(debug):
    from llm_filter_func import compute_text_similarity_multi_tasks, get_qwen_embedding_model

    cprint("正在加载 Qwen3 Embedding 模型...")
    get_qwen_embedding_model()
    cprint("模型加载完成！")

    path = './tmp/es_reply_robot_add_time_ctx.jsonl'
    save_path = "./tmp/es_reply_robot_add_time_ctx.multi_task_sim.jsonl"

    # 检查已完成的任务
    done_ids = set()
    if os.path.exists(save_path):
        for item in tools.load_jsonl(save_path):
            # 使用 msc_dict 的最后一条消息作为唯一标识
            ctx_id = str(item.get('msc_dict', [{}])[-1].get('ts_ms', ''))
            if ctx_id:
                done_ids.add(ctx_id)

    data = tools.load_jsonl(path, max_size=100 if debug else None)

    # 过滤已完成的任务
    todo_data = []
    for item in data:
        if any(i['is_easy'] for i in item['msc_dict']):
            continue
        ctx_id = str(item['msc_dict'][-1].get('ts_ms', ''))
        if ctx_id and ctx_id not in done_ids:
            todo_data.append(item)

    cprint(f"总任务数: {len(data)}, 待处理: {len(todo_data)}, 已完成: {len(done_ids)}")
    input("按Enter继续...")

    # 三种 task 的阈值
    thresholds = {
        'semantic_similarity': 0.7,
        'lexical_overlap': 0.7,
        'entity_behavior_consistency': 0.7,
    }

    def task_wrapper(item):
        advisor_texts = [i['text'] for i in item['msc_dict'] if not i['from_user']][::-1]
        results = []

        for group in item['api_responses']['groups']:
            for reply in group['replys']:
                reply_text = reply['texts'][0]

                # 与最近的4条顾问回复比较
                all_similarity_scores = []
                for advisor_text in advisor_texts[:4]:
                    scores = compute_text_similarity_multi_tasks(reply_text, advisor_text)
                    all_similarity_scores.append(scores)

                max_scores = {
                    'semantic_similarity': max([s['semantic_similarity'] for s in all_similarity_scores]) if all_similarity_scores else 0,
                    'lexical_overlap': max([s['lexical_overlap'] for s in all_similarity_scores]) if all_similarity_scores else 0,
                    'entity_behavior_consistency': max([s['entity_behavior_consistency'] for s in all_similarity_scores]) if all_similarity_scores else 0,
                }

                is_repeat_detected = False
                triggered_tasks = []
                for task_name, threshold in thresholds.items():
                    if max_scores[task_name] > threshold:
                        is_repeat_detected = True
                        triggered_tasks.append(task_name)

                if is_repeat_detected:
                    results.append(dict(
                        reply_text=reply_text,
                        similarity_scores=max_scores,
                        triggered_tasks=triggered_tasks,
                        max_semantic_sim=float(max_scores['semantic_similarity']),
                        max_lexical_sim=float(max_scores['lexical_overlap']),
                        max_entity_behavior_sim=float(max_scores['entity_behavior_consistency']),
                    ))

        # 返回结果
        return dict(
            msc_dict=item['msc_dict'],
            group=item['api_responses']['groups'][0] if item['api_responses']['groups'] else {},
            repeat_results=results,
        )

    tools.execute_tasks_concurrently_for_item(
        todo_data,
        func=task_wrapper,
        timeout=60,
        max_workers=1,  # 单线程避免GPU冲突
        append_path=save_path,
        append_time_str="",
    )

# 统计 es 重复回复过滤结果
@script.command()
def stat_es_repeat_reply_filter():
    path = tools.path_choose("./tmp", 'multi_task_sim')
    data = tools.load_jsonl(path)

    counter = Counter()
    all_results = []

    for item in data:
        for result in item.get('repeat_results', []):
            all_results.append(result)

            # 统计触发的任务
            for task in result['triggered_tasks']:
                counter[f'{task}_triggered'] += 1

            if result['triggered_tasks']:
                counter['total_repeat_detected'] += 1
            else:
                counter['no_repeat_detected'] += 1

    # 打印统计信息
    tools.rich_print_counter(counter, "重复检测统计")

    if all_results:
        cprint("\n各Task检测到的重复数量:")
        cprint(f"  语义相似 (semantic_similarity): {counter.get('semantic_similarity_triggered', 0)}")
        cprint(f"  词汇重叠 (lexical_overlap): {counter.get('lexical_overlap_triggered', 0)}")
        cprint(f"  实体行为一致性 (entity_behavior_consistency): {counter.get('entity_behavior_consistency_triggered', 0)}")
        cprint(f"\n总计检测到重复: {counter['total_repeat_detected']}")

        # 分数分布统计
        semantic_scores = [r['max_semantic_sim'] for r in all_results]
        lexical_scores = [r['max_lexical_sim'] for r in all_results]
        entity_scores = [r['max_entity_behavior_sim'] for r in all_results]

        cprint("\n分数分布:")
        cprint(f"语义相似度: min={min(semantic_scores):.3f}, max={max(semantic_scores):.3f}, avg={sum(semantic_scores)/len(semantic_scores):.3f}")
        cprint(f"词汇重叠度: min={min(lexical_scores):.3f}, max={max(lexical_scores):.3f}, avg={sum(lexical_scores)/len(lexical_scores):.3f}")
        cprint(f"实体行为度: min={min(entity_scores):.3f}, max={max(entity_scores):.3f}, avg={sum(entity_scores)/len(entity_scores):.3f}")

def text_with_other_similar(base_text, texts):
    encode_model = tools.load_or_get_encode_model()
    text_embed = encode_model.encode([base_text] + texts, show_progress_bar=False)
    similarity = cosine_similarity(text_embed)
    return similarity[0, 1:]

def get_predict_full_name_subitem_config():
    gen_config = {
        "system_prompt": "",
        "require_keys": ['contain_name', 'names'],
        "key2vaild_values": {
            "contain_name": [True, False],
        },
        "generate_config": {
            "temperature": 0.7,
            "max_tokens": 4096,
        },
        "gen_type": "dict",
        "model_keywords": "deepseek-chat"
    }
    return gen_config

@script.command()
@click.option("--debug", default=False)
def es_dpo_predict_full_name_subitem_step1(debug):
    # es reply dpo 子项中，直接预测出人名的case
    path = tools.path_choose("./tmp/", ".cal_elo")
    tasks = []
    for i in tools.yield_jsonl(path):
        if 'name' not in i['strategy']['Strategy'].lower():
            continue
        all_texts = i['good_texts'] + i['bad_texts']
        for text in all_texts:
            tasks.append(dict(
                text=text,
                prompt=prompt_template.detect_full_name.format(text=text)
            ))
    path = tools.save2jsonl(tasks, "/data/shi/gen/extract_full_name.jsonl", time_str="%m%d")
    config_path = path.replace("jsonl", 'json.config')
    tools.save2json(get_predict_full_name_subitem_config(), config_path)

@script.command()
@click.option("--path", default='./es_data/es_reply_sft_v3_1') # path or dir
def es_sft_predict_full_name_subitem_step1(path):
    tasks = []
    if os.path.isdir(path):
        paths = os.listdir(path)
        paths = [os.path.join(path, i) for i in paths]
    else:
        paths = [path]
    counter = Counter()
    for path in paths:
        data = tools.yield_jsonl(path)
        for item in data:
            for instruct_sample in item['instruct_samples']:
                if 'name' not in instruct_sample['instruction']:
                    continue
                counter[instruct_sample['sample_reason']] += 1
                tasks.append(dict(
                    text=instruct_sample['rw_text'],
                    pair_id=item['info']['pair_id'],
                    prompt=prompt_template.detect_full_name.format(text=instruct_sample['rw_text'])
                ))
    tools.rich_print_counter(counter)
    path = tools.save2jsonl(tasks, "/data/shi/gen/extract_full_name.jsonl", time_str="%m%d")
    config_path = path.replace(".jsonl", 'json.config')
    tools.save2json(get_predict_full_name_subitem_config(), config_path)


@script.command()
@click.option("--path", default='./es_data/es_reply_sft_v3_1') # path or dir
@click.option("--format", default='batch') #algforge, batch
def es_sft_yes_begin_sentence_step1(path, format):
    """从SFT数据中提取以yes开头的句子，生成判断任务"""
    tasks = []
    if os.path.isdir(path):
        paths = os.listdir(path)
        paths = [os.path.join(path, i) for i in paths]
    else:
        paths = [path]

    algtasks = []
    counter = Counter()

    for path in paths:
        data = tools.yield_jsonl(path)
        for item in data:
            conversation = item['conversation']
            for instruct_sample in item['instruct_samples']:
                rw_text = instruct_sample['rw_text']

                # 检查是否以yes开头
                if not rw_text.lower().strip().startswith('yes'):
                    continue

                msg_idx = instruct_sample['msg_idx']
                msc_dict = conversation[:msg_idx]
                msc_dict = msc_dict[-23:]
                msc_prompt = psychic_tool.build_msc_prompt_by_msc_dict(msc_dict)

                # 判断任务格式
                prompt = prompt_template.filter_yes_begine_sentence.format(msc_prompt=msc_prompt, text=rw_text)
                tasks.append(dict(
                    prompt=prompt,
                    text=rw_text,
                    msc_dict=msc_dict,
                    pair_id=item['info']['pair_id'],
                    msg_idx=msg_idx,
                    instruction=instruct_sample['instruction'],
                    sample_reason=instruct_sample['sample_reason'],
                ))
                counter[instruct_sample['sample_reason']] += 1

    tools.rich_print_counter(counter)

    path = tools.save2jsonl(tasks, "/data/shi/gen/judge_filter_yes_begin_sentence_sft.jsonl", time_str="%m%d")
    gen_config = {
        "system_prompt": "",
        "require_keys": ['label', 'reason', 'thought_process'],
        "key2vaild_values": {
            "label": ["FILTER", "KEEP"],
        },
        "generate_config": {
            "temperature": 0.7,
            "max_tokens": 4096,
        },
        "gen_type": "dict",
        "model_keywords": "deepseek-chat"
    }
    config_path = path.replace(".jsonl", '.json.config')
    tools.save2json(gen_config, config_path)


@script.command()
@click.option("--path", default='./es_data/es_reply_sft_v3_1') # path or dir
@click.option("--format", type=click.Choice(['fewshot', 'task']), default='task')
def es_sft_repeat_text_detect_step1(path, format):
    """从SFT数据中检测可能存在重复回复的场景"""
    tasks = []
    if os.path.isdir(path):
        paths = os.listdir(path)
        paths = [os.path.join(path, i) for i in paths]
    else:
        paths = [path]

    all_fewshots = []
    counter = Counter()

    for path in paths:
        data = tools.yield_jsonl(path)
        for item in data:
            conversation = item['conversation']

            for instruct_sample in item['instruct_samples']:
                msg_idx = instruct_sample['msg_idx']
                msc_dict = conversation[:msg_idx]
                msc_dict = msc_dict[-23:]

                # 计算顾问连续说话次数
                advisor_continue_cnt = 0
                for j in msc_dict[::-1]:
                    if j['from_user']:
                        break
                    advisor_continue_cnt += 1

                # 可能出现重复回复的场景：对话长度>15 且 顾问连续说话>=3句 且 标签是A3.1或A2.5
                sample_reason = instruct_sample.get('sample_reason', '')
                if not (len(msc_dict) > 15 and advisor_continue_cnt >= 3 and
                        ('A3.1' in sample_reason or 'A2.5' in sample_reason)):
                    continue

                counter[sample_reason] += 1
                msc_dict = msc_dict[-10:]
                rw_text = instruct_sample['rw_text']

                msc_prompt = psychic_tool.build_msc_prompt_by_msc_dict(msc_dict)
                user_prompt = f"#conversation\n{msc_prompt}\n#text\n{rw_text}"
                all_fewshots.append(user_prompt)

                prompt = prompt_template.detect_text_repeat_user_prompt.format(
                    msc_prompt=msc_prompt,
                    texts=rw_text
                )
                tasks.append(dict(
                    prompt=prompt,
                    text=rw_text,
                    msc_dict=msc_dict,
                    info=item['info'],
                    msg_idx=msg_idx,
                    instruction=instruct_sample['instruction'],
                    sample_reason=sample_reason,
                ))

    tools.rich_print_counter(counter)

    if format == 'fewshot':
        with open("/tmp/sft_repeat_content.txt", 'w') as f:
            print(f"Total fewshots: {len(all_fewshots)}")
            f.write("\n==========================\n".join(all_fewshots[:200]))
        return

    path = tools.save2jsonl(tasks, "/data/shi/gen/es_sft_repeat_text_detect.jsonl", time_str="%m%d")
    gen_config = {
        "system_prompt": "",
        "require_keys": ['text', 'is_repeat', 'repeat_type', 'reason'],
        "key2vaild_values": {
            "is_repeat": [True, False],
        },
        "generate_config": {
            "temperature": 0.7,
            "max_tokens": 5555,
        },
        "gen_type": "list_of_dict",
        "model_keywords": "deepseek-chat"
    }
    config_path = path.replace(".jsonl", '.json.config')
    tools.save2json(gen_config, config_path)


@script.command()
@click.option("--debug", default=False)
def es_dpo_predict_full_name_subitem_step2(debug):

    path = tools.path_choose("./tmp/", ".cal_elo")
    detect_path = tools.path_choose("/data/shi/gen/", ["extract_full_name", "done"])
    detect_res = tools.load_jsonl(detect_path)
    text2contain_full_name = {}
    for i in detect_res:
        text2contain_full_name[i['text']] = i['res']['contain_name']

    res = []
    counter = Counter()
    for item in tools.yield_jsonl(path):
        if 'name' not in item['strategy']['Strategy'].lower():
            continue
        all_texts = item['good_texts'] + item['bad_texts']
        badcase_texts = [i for i in all_texts if text2contain_full_name[i]]
        if not badcase_texts:
            continue
        new_badcases = [{'text': i, 'reason': 'predict_full_name'} for i in badcase_texts]
        item['badcase_texts'] = item['badcase_texts'] + new_badcases

        item['good_texts'] = [i for i in item['good_texts'] if i not in badcase_texts]
        item['bad_texts'] = [i for i in item['bad_texts'] if i not in badcase_texts]
        res.append(item)
        counter['badcase detect'] += len(badcase_texts)
        counter['not badcase'] += len(all_texts) - len(badcase_texts)
    tools.rich_print_counter(counter)
    tools.save2jsonl(res, "./es_subitem_dpo_v3/predict_full_name.jsonl")


@script.command()
@click.option("--format", default='algforge') #algforge, batch
def es_dpo_yes_begin_sentence_step1(format):
    # es reply dpo 子项中，直接预测出人名的case
    path = tools.path_choose("./tmp/", ".cal_elo")
    tasks = []
    base_data = tools.load_pkl('/data3/public/data/sft_data.sum.v8.1.with_sum.pkl')
    pair_id2conv = {}
    for i in base_data:
        pair_id2conv[i['info']['pair_id']] = i['conversation']

    algtasks = []
    tasks = []
    counter = Counter()
    for i in tools.yield_jsonl(path):
        all_texts = i['good_texts'] + i['bad_texts']
        yes_begin_texts = [i for i in all_texts if i.lower().strip().startswith('yes')]
        other_texts = [i for i in i['good_texts'] if i not in yes_begin_texts]

        if i['info']['pair_id'] not in pair_id2conv:
            counter['not found pair conv'] += 1
            continue
        msc_dict = pair_id2conv[i['info']['pair_id']][:i['sample']['msg_idx']]
        msc_dict = msc_dict[-23:]
        msc_prompt = psychic_tool.build_msc_prompt_by_msc_dict(msc_dict)

        for text in yes_begin_texts:
            user_prompt = f"#conversation\n{msc_prompt}\n#text\n{text}"
            algtasks.append(dict(
                msc_prompt=user_prompt,
                msc_dict=msc_dict,
                stand_msc=[[i['from_user'], i['text'], i['ts_ms']] for i in msc_dict],
                order_id=i['info']['pair_id'] + "_" + str(i['sample']['msg_idx']),
            ))
            prompt = prompt_template.filter_yes_begine_sentence.format(msc_prompt=msc_prompt, text=text)
            tasks.append(dict(
                prompt=prompt,
                text=text,
                msc_dict=msc_dict,
                info=i['info'],
                sample=i['sample'],
                other_texts=other_texts,
                strategy=i['strategy'],
            ))

    tools.rich_print_counter(counter)

    if format == 'algforge':
        tools.save2jsonl("../algforge/data_source/es_yes_begin_sentence.jsonl", algtasks)
        return

    path = tools.save2jsonl(tasks, "/data/shi/gen/judge_filter_yes_begin_sentence.jsonl", time_str="%m%d")
    gen_config = {
        "system_prompt": "",
        "require_keys": ['label', 'reason', 'thought_process'],
        "key2vaild_values": {
            "label": ["FILTER", "KEEP"],
        },
        "generate_config": {
            "temperature": 0.7,
            "max_tokens": 4096,
        },
        "gen_type": "dict",
        "model_keywords": "deepseek-chat"
    }
    config_path = path.replace(".jsonl", '.json.config')
    tools.save2json(gen_config, config_path)


@script.command()
def es_dpo_yes_begin_sentence_step2():
    # es reply dpo 子项中，直接预测出人名的case
    done_path = tools.path_choose("/data/shi/gen/", ["judge_filter_yes_begin_sentence.jsonl", "done"])
    counter = Counter()
    ctx_id_ss2badcase_texts = collections.defaultdict(list)
    for item in tools.load_jsonl(done_path):
        if item['res']['label'] != 'FILTER':
            continue
        counter[item['res']['label']] += 1
        ctx_id_ss = item['info']['pair_id'] + "_" + str(item['sample']['msg_idx']) + str(item['strategy'])
        ctx_id_ss2badcase_texts[ctx_id_ss].append(item['text'])

    tools.rich_print_counter(counter)
    path = tools.path_choose("./tmp/", ".cal_elo")

    res = []
    counter = Counter()
    for item in tools.yield_jsonl(path):
        try:
            ctx_id_ss = item['info']['pair_id'] + "_" + str(item['sample']['msg_idx']) + str(item['strategy'])
        except:
            continue
        if ctx_id_ss not in ctx_id_ss2badcase_texts:
            continue

        all_texts = item['good_texts'] + item['bad_texts']
        badcase_texts = ctx_id_ss2badcase_texts[ctx_id_ss]
        if not badcase_texts:
            continue
        new_badcases = [{'text': i, 'reason': 'yes_begin_badcase'} for i in badcase_texts]
        item['badcase_texts'] = item['badcase_texts'] + new_badcases
        item['good_texts'] = [i for i in item['good_texts'] if i not in badcase_texts]
        item['bad_texts'] = [i for i in item['bad_texts'] if i not in badcase_texts]
        res.append(item)
        counter['badcase detect'] += len(badcase_texts)
        counter['not badcase'] += len(all_texts) - len(badcase_texts)
    tools.rich_print_counter(counter)
    tools.save2jsonl(res, "./es_subitem_dpo_v3/yes_begin_badcase.jsonl")


@script.command()
@click.option("--format", type=click.Choice(['algforge', 'fewshot', 'task']), default='algforge')
def es_dpo_repeat_text_detect_step1(format):
    # es reply dpo 子项中，直接预测出人名的case
    path = tools.path_choose("./tmp/", ".cal_elo")
    tasks = []
    # base_data = tools.load_pkl('/data3/public/data/sft_data.sum.v8.1.with_sum.pkl')
    base_data = tools.load_jsonl("/data3/public/data/v6_v8/base_train.sum.v8.jsonl")
    pair_id2conv = {}
    for i in base_data:
        pair_id2conv[i['info']['pair_id']] = i['conversation']

    algtasks = []
    tasks = []
    counter = Counter()
    all_fewshots = []
    for i in tools.yield_jsonl(path):
        if i['info']['pair_id'] not in pair_id2conv:
            counter['not found pair conv'] += 1
            continue

        msc_dict = pair_id2conv[i['info']['pair_id']][:i['sample']['msg_idx']]
        msc_dict = msc_dict[-23:]

        advisor_continue_cnt = 0
        for j in msc_dict[::-1]:
            if j['from_user']:
                break
            advisor_continue_cnt += 1

        # 可能出现重复回复的场景
        if not (len(msc_dict) > 15 and advisor_continue_cnt >= 3 and i['strategy']['Secondary_label'] in ['A3.1', 'A2.5']):
            continue

        msc_dict = msc_dict[-10:]
        all_texts = i['good_texts'] + i['bad_texts']

        msc_prompt = psychic_tool.build_msc_prompt_by_msc_dict(msc_dict)
        user_prompt = f"#conversation\n{msc_prompt}\n#texts\n{"\n---\n".join(all_texts)}"
        all_fewshots.append(user_prompt)
        prompt = prompt_template.detect_text_repeat_user_prompt.format(msc_prompt=msc_prompt, texts="\n---\n".join(all_texts))
        tasks.append(dict(
            prompt=prompt,
            all_texts=all_texts,
            msc_dict=msc_dict,
            info=i['info'],
            sample=i['sample'],
            strategy=i['strategy'],
        ))

    tools.rich_print_counter(counter)
    if format == 'fewshot':
        with open("/tmp/repeat_content.txt", 'w') as f:
            print(len(all_fewshots))
            f.write("\n==========================\n".join(all_fewshots[:200]))
        return

    path = tools.save2jsonl(tasks, "/data/shi/gen/es_dpo_repeat_text_detect.jsonl", time_str="%m%d")
    gen_config = {
        "system_prompt": "",
        "require_keys": ['text', 'is_repeat', 'repeat_type', 'reason'],
        "key2vaild_values": {
            "is_repeat": [True, False],
        },
        "generate_config": {
            "temperature": 0.7,
            "max_tokens": 5555,
        },
        "gen_type": "list_of_dict",
        "model_keywords": "deepseek-chat"
    }
    config_path = path.replace(".jsonl", '.json.config')
    tools.save2json(gen_config, config_path)

@script.command()
def es_dpo_repeat_text_detect_step2():
    done_path = tools.path_choose("/data/shi/gen/", ["es_dpo_repeat_text_detect.jsonl", "done"])
    path = tools.path_choose("./tmp/", ".cal_elo")

    ctx_id2badcase_texts = collections.defaultdict(list)
    detect_counter = Counter()

    for item in tools.load_jsonl(done_path):
        try:
            ctx_id = item['info']['pair_id'] + "_" + str(item['sample']['msg_idx']) + str(item['strategy'])
        except Exception:
            detect_counter['invalid ctx'] += 1
            continue
        repeat_badcases = []
        seen_texts = set()
        for res_item in item.get('res', []):
            if not res_item.get('is_repeat'):
                detect_counter['non_repeat'] += 1
                continue
            detect_counter['repeat_detect'] += 1
            text = res_item['text']
            if text in seen_texts:
                continue
            seen_texts.add(text)
            reason_parts = [res_item.get('repeat_type'), res_item.get('reason')]
            reason_parts = [p for p in reason_parts if p]
            reason = "repeat_text_detect"
            # if reason_parts:
            #     reason += ": " + " | ".join(reason_parts)
            repeat_badcases.append(dict(text=text, reason=reason))
        if repeat_badcases:
            ctx_id2badcase_texts[ctx_id].extend(repeat_badcases)
            detect_counter['ctx_with_repeat'] += 1
        else:
            detect_counter['ctx_without_repeat'] += 1

    tools.rich_print_counter(detect_counter, "repeat detect results")

    res = []
    apply_counter = Counter()
    for item in tools.yield_jsonl(path):
        try:
            ctx_id = item['info']['pair_id'] + "_" + str(item['sample']['msg_idx']) + str(item['strategy'])
        except Exception:
            apply_counter['skip_invalid_ctx'] += 1
            continue
        if ctx_id not in ctx_id2badcase_texts:
            continue
        repeat_badcases = ctx_id2badcase_texts[ctx_id]
        if not repeat_badcases:
            continue

        bad_texts = {i['text'] for i in repeat_badcases}
        total_texts = len(item.get('good_texts', [])) + len(item.get('bad_texts', []))

        item.setdefault('badcase_texts', [])
        item['badcase_texts'] = item['badcase_texts'] + repeat_badcases
        item['good_texts'] = [i for i in item.get('good_texts', []) if i not in bad_texts]
        item['bad_texts'] = [i for i in item.get('bad_texts', []) if i not in bad_texts]
        res.append(item)

        apply_counter['ctx_updated'] += 1
        apply_counter['badcase_detect'] += len(bad_texts)
        apply_counter['not_badcase'] += max(total_texts - len(bad_texts), 0)

    tools.rich_print_counter(apply_counter, "apply repeat badcases")
    tools.save2jsonl(res, "./es_subitem_dpo_v3/repeat_text_badcase.jsonl")

@script.command()
def export_yes_begin_sentence_annotation_results():
    paths = [
        "label_tmp/export_project_572_20251120_112104.jsonl",
        "label_tmp/export_project_571_20251120_112107.jsonl",
        "label_tmp/export_project_570_20251120_112110.jsonl",
        "label_tmp/export_project_569_20251120_112115.jsonl",
        "label_tmp/export_project_568_20251120_112117.jsonl",
        "label_tmp/export_project_567_20251120_112121.jsonl",
        "label_tmp/export_project_566_20251120_112127.jsonl",
        "label_tmp/export_project_565_20251120_112130.jsonl",
        "label_tmp/export_project_564_20251120_112133.jsonl",
        "label_tmp/export_project_563_20251120_112136.jsonl",
        "label_tmp/export_project_562_20251120_112140.jsonl",
    ]
    fewshots = []
    def build_fewshot(msc_dict, ss, ss_type):
        msc_prompt = psychic_tool.build_msc_prompt_by_msc_dict(msc_dict)
        return "\n".join(['#conversation', msc_prompt, "#text", ss, '#text type', ss_type])
    for p in paths:
        data = tools.load_jsonl(p)
        for item in data:
            if 'annotation_result' not in item:
                continue
            if '句子一需要过滤' in item['annotation_result']:
                fewshots.append(build_fewshot(item['msc_dict'], item['ss1'], '句子需要过滤'))
            elif item['ss1'].lower().startswith("yes"):
                fewshots.append(build_fewshot(item['msc_dict'], item['ss1'], '句子不需要过滤'))

            if '句子二需要过滤' in item['annotation_result']:
                fewshots.append(build_fewshot(item['msc_dict'], item['ss2'], '句子需要过滤'))
            elif item['ss2'].lower().startswith("yes"):
                fewshots.append(build_fewshot(item['msc_dict'], item['ss2'], '句子不需要过滤'))

    with open("./tmp/yes_begin_annotation_results.txt", "w") as f:
        print("write fewshot: ", len(fewshots))
        print("save_file: ", "./tmp/yes_begin_annotation_results.txt")
        f.write("\n-------\n".join(fewshots))

@script.command('export_algforge_merge_advisor_continue_reply')
@click.option('--debug', is_flag=True, default=False)
def export_algforge_merge_advisor_continue_reply(debug):
    """
    导出 algforge 合并顾问连续回复的样本
    """
    path = './tmp/parse_predict_v2_4_sft.jsonl'
    data = tools.yield_jsonl(path, max_size=100000 if debug else None)
    need_to_check_samples = []
    type2counter = collections.defaultdict(Counter)
    label2lens = collections.defaultdict(list)
    for item in data:
        for sample in item['predict_samples']:
            for predict in sample['predicts']:
                label = predict['strategy_label']
                msgs = predict['sft_msgs']
                type2counter['msgs lens'][len(msgs)] += 1
                lens = len(" ".join(msgs).split())
                label2lens[label].append(lens)
                if len(msgs) == 1:
                    type2counter['skip']['len(msgs) == 1'] += 1
                    continue
                all_msg_end_with_char = True
                for k in msgs:
                    if not k.strip():
                        type2counter['char end with']['empty msg'] += 1
                        continue
                    if (k.strip()[-1]).isalpha():
                        all_msg_end_with_char = False
                    else:
                        type2counter['char end with'][k.strip()[-1]] += 1
                if all_msg_end_with_char:
                    type2counter['skip']['all msg end with char'] += 1
                    continue
                type2counter['skip']['not_skip'] += 1
                need_to_check_samples.append(dict(
                    info=item['info'],
                    sft_msgs=msgs,
                ))

    tasks = []
    random.shuffle(need_to_check_samples)
    for idx, item in enumerate(need_to_check_samples[:1000]):
        stand_msc = [[False, i, 0] for i in item['sft_msgs']]
        msc_dict = [{"from_user": False, 'text': i, 'ts_ms': 0} for i in item['sft_msgs']]
        prompt = psychic_tool.build_msc_prompt(stand_msc)
        tasks.append(dict(order_id=idx, msc_prompt=prompt, msc_dict=msc_dict, msc=stand_msc))
    
    for type, counter in type2counter.items():
        tools.rich_print_counter(counter, show_top_k=10, title=type)
    # tools.save2jsonl(tasks, "../algforge/data_source/merge_advisor_reply.jsonl")
    tools.print_label_count_and_label_lens_display(label2lens)

        
@script.command("build_es_detail_rewrite_chainforge_tasks")
def build_es_detail_rewrite_chainforge_tasks():
    """
    构建 es reply A2.3 重写的 chainforge 任务, 对比 deepseek chat 和 gpt-4o
    """
    pass



if __name__ == "__main__":
    script()
