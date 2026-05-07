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
import requests
from tqdm import tqdm, trange


import template.reply_user_question as prompt_template
from pytools.cli import script, make_sync
from pytools.tools import cprint, console
from pytools import gen_utils, tools, psychic_tool

from template.ctx_label import es_predict_line_template, es_predict_line_pvp_user_prompt, ctx_desc_prompt_for_self_model, advisor_label_system_prompt_en_for_train, es_predict_line_user_prompt, strategy_code2desc


def req_user_question_detect(msc_dict):
    url = 'http://192.168.12.226:8700/api/v0/psy_clf/user_question_detect/clf/'
    req = dict(
        history=msc_dict,
        msg_idx=-1
    )
    res = requests.post(url, json=req)
    if res.status_code != 200:
        raise ValueError(f"req_user_question_detect failed: {res.text}")
    return (res.json()['predict_label'], res.json()['predict_1_confidence'])

@script.command("")
def build_find_reply_user_question_ctx_from_robot_order():
    """从机器人订单中构建找到回复用户问题上下文的DPO数据"""
    path = "/data/shi/repos/light-data/tmp/robot_ctx_and_output.jsonl.into_reading"
    data = tools.load_jsonl(path)
    for item in tqdm(data):
        msc_dict = item['msc_dict']
        if not msc_dict:
            continue
        if not msc_dict[-1]['from_user']:
            continue
        label, _ = req_user_question_detect(msc_dict)
        if label != 1:
            continue
        conv_stage = req_energy_connect_tag(msc_dict)
        if not conv_stage:
            continue
        tools.append2jsonl(item, "./tmp/reply_user_question_robot_ctx.jsonl")

@script.command()
@click.option("--debug", default=False)
def build_predict_ruq_rank_tasks(debug):
    """
    A2.5 A3.1 A3.2 这几类回应用户标签的和非这三类标签的对比
    es predict 排序对比
    """
    path = "/data/shi/gen/es_reply_tasks.jsonl.1020.done.sft_v2.ruq_ctx"
    data = tools.load_jsonl(path, max_size=10000 if debug else None)
    ctx_id2items = collections.defaultdict(list)
    
    # for ruq
    skip_labels = ['A2.3', 'A1.4', 'A4.1', 'A4.2']
    ruq_labels = ['A2.5', 'A3.1', 'A3.2']
    for_task2 = False

    # # # for 贴合上下文
    # skip_labels = ['A2.5', 'A3.1', 'A3.2', 'A1.4', 'A4.1', 'A4.2']
    # ruq_labels = ['A2.1', 'A2.2', 'A2.3']
    # for_task2 = True

    skip_ctx_ids = set() # skip zendiac ctx
    for item in data:
        ctx_id = item['info']['pair_id'] + str(item['msc_dict'])
        if ctx_id in skip_ctx_ids:
            continue

        if item['msc_dict'][0]['text'].startswith("Name:") and random.random() < 0.7:
            skip_ctx_ids.add(ctx_id)
            continue

        ctx_id2items[ctx_id].append(item)
        if item['now_strategy']['Secondary_label'] in skip_labels:
            continue

    prompt_vs_data = []
    counter = Counter()
    not_found_ruq_ctx = [] # for check
    for ctx_id, items in ctx_id2items.items():

        if len(items) <= 0:
            continue
        is_ruq = []
        not_ruq = []
        exist_strategys = set()
        for item in items:
            strategy = item['now_strategy']
            if strategy['Strategy'] in exist_strategys:
                continue
            exist_strategys.add(strategy['Strategy'])
            output = item['multi_res']
            is_ruq_label = strategy['Secondary_label'] in ruq_labels
            ll = is_ruq if is_ruq_label else not_ruq
            if 'next_strategy' not in item:
                import pdb;pdb.set_trace()
                continue
            ll.append(dict(
                strategy=strategy,
                strategy_output=output,
                next_strategy=item['next_strategy'],
                desc=prompt_template.strategy_desc_template_depth1.format(
                    now_strategy=strategy['Strategy'],
                    strategy_output=json.dumps(output, indent=4),
                    # next_strategy=json.dumps([i['Strategy'] for i in item['next_strategy']], indent=4),
                )
            ))
        if not is_ruq:
            not_found_ruq_ctx.append(dict(
                strategys=is_ruq+not_ruq,
                msc_dict=items[0]['msc_dict'],
                info=items[0]['info'],
                ctx_id=ctx_id,
            ))
            counter['not contain is_ruq'] += 1
            # continue

        del_keys = ['now_strategy', 'next_strategy', 'multi_res', 'contain_summary', 'format_prompt', 'res', 'model_info']
        for k in del_keys:
            if k in item:
                del item[k]

        item['is_ruq'] = is_ruq
        item['not_ruq'] = not_ruq
        if not is_ruq:
            continue
        vs_groups_strs = gen_utils.shuffle_text2group([str(i) for i in is_ruq+not_ruq], repeat=1, min_batch_size=2, max_batch_size=5)
        vs_groups = []
        for i in vs_groups_strs:
            vs_groups.append([eval(j) for j in i])

        msc_prompt = psychic_tool.build_msc_prompt_by_msc_dict(item['msc_dict'])
        for need_to_vs in vs_groups[:1]:
            strategy_descs = ""
            for idx, j in enumerate(need_to_vs):
                strategy_descs += f"STRATEGY {idx+1}\n{j['desc'].strip()}\n\n"
            prompt = prompt_template.reply_user_user_prompt_v2.format(
                msc_prompt=msc_prompt,
                strategy_descs=strategy_descs,
            )
            prompt_vs_data.append(dict(
                prompt=prompt,
                strategys=need_to_vs,
                msc_dict=items[0]['msc_dict'],
                info=items[0]['info'],
                ctx_id=ctx_id,
                not_found_ruq_ss=len(is_ruq) == 0,
            ))

    tools.rich_print_counter(counter)

    save_path = tools.save2jsonl(prompt_vs_data, "/data/shi/gen/es_predict.ruq_rank_v2.jsonl")
    gen_config = {
        "system_prompt": prompt_template.reply_user_question_pvp_system_prompt_v2,
        "require_keys": ['strategy_idx', 'strategy_grade', 'response_type'],
        "key2vaild_values": {
            "strategy_grade": ['good', 'bad'],
            "response_type": ['direct', 'indirect', 'not_response'],
        },
        "gen_type": "list_of_dict",
        "generate_config": {
            'reasoning_effort': 'medium',
            "temperature": 0.9,
            "max_tokens": 4096,
        },
        "model_keywords": "doubao-seed-1-6-lite-251015"
    }
    tools.save2json(gen_config, save_path.replace(".jsonl", ".json.config"))

@script.command()
def export_good_case_order_content():
    path = "/data/shi/repos/light-data/tmp/healux_human_order_with_user_question.jsonl.1021"
    order_ids_txt = open("./data/good_reply_user_question_order_ids.txt").readlines()
    order_ids = [line.strip().split("order_id=", 1)[-1] for line in order_ids_txt]
    cprint("len(order_ids): ", len(order_ids))
    for i in order_ids:
        if order_ids.count(i) > 1:
            cprint(f"order_id: {i} 重复了 {order_ids.count(i)} 次")

    data = tools.load_jsonl(path)
    good_orders = []
    for item in tqdm(data):
        order_id = item['order_id']
        if order_id not in order_ids:
            continue
        good_orders.append(item)
    cprint('good_orders: ', len(good_orders))
    
    for_show_text = []
    for i in good_orders:
        msc_prompt = psychic_tool.build_msc_prompt_by_msc_dict(i['msc_dict'])
        for_show_text.append("-"*10 + "order_content_begin" + "-"*10)
        for_show_text.append(msc_prompt)
        for_show_text.append("-"*10 + "order_content_end" + "-"*10)

    found_order_ids = [i['order_id'] for i in good_orders]
    not_found_order_ids = [i for i in order_ids if i not in found_order_ids]
    cprint("not_found_order_ids: ", not_found_order_ids)

    with open("./tmp/good_reply_user_question_order_content.txt", "w") as f:
        f.write("\n".join(for_show_text))


def req_energy_connect_tag(msc_dict):
    url = 'http://192.168.12.226:8701/api/v0/psy_clf/conversation_stage/clf/'
    req = dict(
        history=msc_dict,
        msg_idx=-1
    )
    res = requests.post(url, json=req)
    if res.status_code != 200:
        raise ValueError(f"req_energy_connect_tag failed: {res.text}")
    return res.json()['predict_label']


def req_es_enter_stage(msc_dict):
    url = 'http://192.168.12.226:8701/api/v0/psy_clf/enter_es_stage/clf/'
    req = dict(
        history=msc_dict,
        msg_idx=-1
    )
    res = requests.post(url, json=req)
    if res.status_code != 200:
        raise ValueError(f"req_energy_connect_tag failed: {res.text}")
    # predict_label = 2，有问题有信息
    return res.json()['predict_label']

@script.command()
@click.option("--debug", default=False)
def format_to_predict_samples(debug):
    path = "/data/shi/gen/reply_user_question_predict_vs.jsonl.done"
    data = tools.load_jsonl(path, max_size=1000 if debug else None)
    sft_data = []
    counter = Counter()
    for item in tqdm(data):
        conversation = item['msc_dict']
        if req_energy_connect_tag(conversation) == 0:
            continue
        ss = item['strategys'][item['res'][0]['strategy_idx']-1]
        predicts = [ss['strategy']] + ss['next_strategy']
        if predicts[0]['Secondary_label'] in ['A2.3', 'A1.4', 'A4.1', 'A4.2']:
            continue
        predict_samples = [
            dict(
            msg_idx=len(conversation),
            origin_text="",
            predicts=predicts,
            )
        ]
        sft_data.append(dict(
            info=item['info'],
            conversation=conversation,
            predict_samples=predict_samples,
        ))
    tools.rich_print_counter(counter)
    tools.save2jsonl(sft_data, "./predict_data/reply_user_question_predict.sft.jsonl")


@script.command()
@click.option("--debug", default=False)
def check_not_user_q_ctx_but_ruq_strategy(debug):
    """
    检查不是回应用户问题的上下文，但是策略中包含回应用户问题的情况
    """
    path = '/data/shi/gen/es_predict_tasks.jsonl.0716.done.sft_v2'
    data = tools.load_jsonl(path, max_size=50000 if debug else None)
    counter = Counter()

    final_res = []
    sft_data = tools.load_pkl("/data3/public/data/sft_data.sum.v8.1.with_sum.pkl")
    # base_data = tools.load_jsonl("/data3/public/data/v6_v8_src/base_train.sum.v8.jsonl")
    pair_id2sft_data = {i['info']['pair_id']: i for i in sft_data}

    for item in tqdm(data):
        if not any([i[0]['Secondary_label'] in ['A3.1', 'A3.2'] for i in item['multi_res']]):
            continue
        ctx = item['format_prompt'].split("<latest_conversation>", 1)[1].split("</latest_conversation>")[0].strip().split("\n")
        if len(ctx) < 12:
            continue
        if not ctx[-1].startswith("User: "):
            continue
        msc_dict = pair_id2sft_data[item['info']['pair_id']]['conversation'][:item['sample']['msg_idx']]
        msc_dict_build = [{'from_user': True, 'text': ctx[-1].split("User: ", 1)[-1]}]
        if msc_dict[-1]['text'].strip().replace("\n", " ") != ctx[-1].split("User: ", 1)[-1].strip().replace("\n", " "):
            counter['text not match'] += 1
        is_user_q_ctx, _ = req_user_question_detect(msc_dict_build)
        item['is_user_q_ctx'] = is_user_q_ctx
        item['msc_dict'] = msc_dict[-23:]
        final_res.append(item)
        counter[is_user_q_ctx] += 1

    tools.rich_print_counter(counter)
    tools.save2jsonl(final_res, "./tmp/check_not_user_q_ctx_but_ruq_strategy.jsonl")


def calculate_elo_rating(rating_a, rating_b, result, k=32):
    """
    计算Elo评分更新
    rating_a, rating_b: 当前评分
    result: 对于A的结果 (1=胜利, 0=失败, 0.5=平局)
    k: K因子，控制评分变化幅度
    """
    expected_a = 1 / (1 + 10**((rating_b - rating_a) / 400))
    new_rating_a = rating_a + k * (result - expected_a)
    new_rating_b = rating_b + k * ((1-result) - (1-expected_a))
    return new_rating_a, new_rating_b


def calculate_strategies_elo_ranking(
    group_items,
    strategy_extractor_func, 
    vote_extractor_func, 
    strategy_id_func,
    initial_elo=1500.0,
    good_vs_bad_k=32,
    tie_k=16
):
    """
    计算单个组内策略的Elo排名
    
    参数:
    - group_items: 单个组内的items列表
    - strategy_extractor_func: 函数，接受item返回策略列表 lambda item: item['strategys']
    - vote_extractor_func: 函数，接受item返回投票结果 lambda item: item['res']
    - strategy_id_func: 函数，接受策略信息返回唯一ID
    - initial_elo: 初始Elo分数
    - good_vs_bad_k: good vs bad对比的K值
    - tie_k: 平局对比的K值
    
    返回: 排序后的策略items列表，每个item附加了elo_score和is_good_strategy
    """
    
    # 初始化
    strategy_elo_scores = {}  
    strategy_comparison_count = {}  
    strategy_votes = {}  
    strategy_item_mapping = {}  # strategy_key -> strategy_item
    
    # 第一遍：收集当前组的所有策略并初始化
    for item in group_items:
        votes = vote_extractor_func(item)
        if not votes:
            continue
            
        strategies = strategy_extractor_func(item)
        
        for vote in votes:
            strategy_idx = vote['strategy_idx']
            if strategy_idx > len(strategies):
                continue
                
            strategy_item = strategies[strategy_idx - 1]
            strategy_info = strategy_item['strategy']
            strategy_key = strategy_id_func(strategy_info)
            
            # 初始化Elo分数和统计
            if strategy_key not in strategy_elo_scores:
                strategy_elo_scores[strategy_key] = initial_elo
                strategy_comparison_count[strategy_key] = 0
                strategy_votes[strategy_key] = {'good': 0, 'bad': 0}
                strategy_item_mapping[strategy_key] = strategy_item
    
    # 第二遍：收集投票并进行Elo计算
    group_good_strategies = set()
    group_bad_strategies = set()
    
    # 先统计当前组的所有策略投票
    for item in group_items:
        votes = vote_extractor_func(item)
        if not votes:
            continue
            
        strategies = strategy_extractor_func(item)
        
        for vote in votes:
            strategy_idx = vote['strategy_idx']
            strategy_grade = vote['strategy_grade']
            
            if strategy_idx > len(strategies):
                continue
                
            strategy_info = strategies[strategy_idx - 1]['strategy']
            strategy_key = strategy_id_func(strategy_info)
            
            # 更新投票统计
            if strategy_key in strategy_votes:
                strategy_votes[strategy_key][strategy_grade] += 1
            
            if strategy_grade == 'good':
                group_good_strategies.add(strategy_key)
            elif strategy_grade == 'bad':
                group_bad_strategies.add(strategy_key)
    
    # 进行策略对比计算
    processed_comparisons = 0
    
    # Good策略 vs Bad策略的对比
    for good_strategy in group_good_strategies:
        for bad_strategy in group_bad_strategies:
            if good_strategy in strategy_elo_scores and bad_strategy in strategy_elo_scores:
                # Good策略"战胜"Bad策略
                old_good_elo = strategy_elo_scores[good_strategy]
                old_bad_elo = strategy_elo_scores[bad_strategy]
                
                new_good_elo, new_bad_elo = calculate_elo_rating(
                    old_good_elo, old_bad_elo, 1.0, k=good_vs_bad_k
                )
                
                strategy_elo_scores[good_strategy] = new_good_elo
                strategy_elo_scores[bad_strategy] = new_bad_elo
                
                strategy_comparison_count[good_strategy] += 1
                strategy_comparison_count[bad_strategy] += 1
                processed_comparisons += 1
    
    # Good策略之间的平局对比
    good_list = list(group_good_strategies)
    for i, strategy1 in enumerate(good_list):
        for strategy2 in good_list[i+1:]:
            if strategy1 in strategy_elo_scores and strategy2 in strategy_elo_scores:
                old_elo1 = strategy_elo_scores[strategy1]
                old_elo2 = strategy_elo_scores[strategy2]
                
                new_elo1, new_elo2 = calculate_elo_rating(
                    old_elo1, old_elo2, 0.5, k=tie_k
                )
                
                strategy_elo_scores[strategy1] = new_elo1
                strategy_elo_scores[strategy2] = new_elo2
                
                strategy_comparison_count[strategy1] += 1
                strategy_comparison_count[strategy2] += 1
    
    # Bad策略之间的平局对比
    bad_list = list(group_bad_strategies)
    for i, strategy1 in enumerate(bad_list):
        for strategy2 in bad_list[i+1:]:
            if strategy1 in strategy_elo_scores and strategy2 in strategy_elo_scores:
                old_elo1 = strategy_elo_scores[strategy1]
                old_elo2 = strategy_elo_scores[strategy2]
                
                new_elo1, new_elo2 = calculate_elo_rating(
                    old_elo1, old_elo2, 0.5, k=tie_k
                )
                
                strategy_elo_scores[strategy1] = new_elo1
                strategy_elo_scores[strategy2] = new_elo2
                
                strategy_comparison_count[strategy1] += 1
                strategy_comparison_count[strategy2] += 1
    
    # 生成结果：原始策略items + elo_score + is_good_strategy
    strategy_items_with_elo = []
    for strategy_key, elo_score in strategy_elo_scores.items():
        good_votes = strategy_votes[strategy_key]['good']
        bad_votes = strategy_votes[strategy_key]['bad']
        total_votes = good_votes + bad_votes
        
        if total_votes > 0:
            good_rate = good_votes / total_votes
            is_good_strategy = good_rate > 0.5
        else:
            good_rate = 0.0
            is_good_strategy = False
        
        # 获取原始策略item并添加新字段
        strategy_item = strategy_item_mapping[strategy_key].copy()
        strategy_item['elo_score'] = round(elo_score, 2)
        strategy_item['is_good_strategy'] = is_good_strategy
        strategy_item['comparison_count'] = strategy_comparison_count[strategy_key]
        strategy_item['good_votes'] = good_votes
        strategy_item['bad_votes'] = bad_votes
        strategy_item['total_votes'] = total_votes
        strategy_item['good_rate'] = round(good_rate, 3)
        
        strategy_items_with_elo.append(strategy_item)
    
    # 按Elo分数排序
    strategy_items_with_elo.sort(key=lambda x: x['elo_score'], reverse=True)
    
    return strategy_items_with_elo

@script.command()
@click.option("--debug", default=False)
def make_ruq_predict_dpo_by_rank(debug):
    """
    build_predict_ruq_rank_tasks, -> 组 predict dpo数据
    基于Elo算法计算策略排名和分数分布, 以ctx_id为组进行计算
    """
    path = "/data/shi/gen/reply_user_question_predict_vs.all.jsonl.done"
    data = tools.load_jsonl(path, max_size=50000 if debug else None)
    
    cprint("开始处理RUQ策略Elo排名...")
    
    # 按ctx_id分组
    ctx_id2items = collections.defaultdict(list)
    for item in data:
        ctx_id2items[item['ctx_id']].append(item)
    
    cprint(f"数据分为 {len(ctx_id2items)} 个组")
    
    save_keys = ['info', 'msc_dict', 'ctx_id', 'not_found_ruq_ss', 'model_info']
    
    final_res = []
    for ctx_id, items in tqdm(ctx_id2items.items(), desc="计算每组内的Elo分数"):
        if not items:
            continue
            
        strategy_items_with_elo = calculate_strategies_elo_ranking(
            group_items=items,
            strategy_extractor_func=lambda item: item['strategys'],
            vote_extractor_func=lambda item: item.get('res', []),
            strategy_id_func=lambda strategy: f"{strategy['Primary_label']}.{strategy['Secondary_label']}:{strategy['Strategy']}"
        )
        save_item = {k: items[0][k] for k in save_keys}
        save_item['strategys'] = strategy_items_with_elo
        final_res.append(save_item)
    tools.save2jsonl(final_res, os.path.join("./tmp/", os.path.basename(path.replace(".done", ".rank.jsonl"))))

def make_response(v):
    """将策略列表格式化为JSON代码块字符串"""
    if not isinstance(v, list):
        raise ValueError(f"v is not a list: {v}")
    response_str = "```json\n" + json.dumps(v, ensure_ascii=False, indent=4) + "\n```"
    return response_str


@script.command()
@click.option("--debug", default=False)
def adjust_ruq_predict_dpo(debug):
    from es_script import gen_predict_prompt
    """
    调整上一步排序组出来的数据, 减少标注阅读压力
    """

    path = "./tmp/reply_user_question_predict_vs.all.jsonl.rank.jsonl"
    good_scores = []
    bad_scores = []
    good_rates = []
    final_res = tools.load_jsonl(path, max_size=1000 if debug else None)
    for item in final_res:
        good_ss = []
        bad_ss = []
        for ss in item['strategys']:
            if ss['is_good_strategy']:
                good_ss.append(ss)
                good_scores.append(ss['elo_score'])
                good_rates.append(ss['good_rate'])
            else:
                bad_ss.append(ss)
                bad_scores.append(ss['elo_score'])
    elo_gap_threshold = np.mean(good_scores) - np.mean(bad_scores)
    counter  = Counter()
    cprint(f"ELO -gap 阈值: {elo_gap_threshold:.2f}")
    res = []
    label2lens = collections.defaultdict(list)
    dpo_items = []
    for item in final_res:
        dpo_pairs = []
        for idx, ss in enumerate(item['strategys'], 1):
            bad_item = item['strategys'][-idx]
            if bad_item['is_good_strategy'] :
                counter['bad 策略 不足'] += 1
                break
            if ss['elo_score'] - bad_item['elo_score'] <= elo_gap_threshold:
                counter['ELO -gap 不足'] += 1
                break
            if ss['good_rate'] != 1:
                counter['good 策略 置信度不高'] += 1
                break
            counter['success'] += 1
            label2lens[ss['strategy']['Secondary_label']].append(len(ss['strategy']['Strategy'].split()))
            dpo_pairs.append(dict(chosen_ss = ss, reject_ss=bad_item))

        if dpo_pairs:
            item['pairs'] = dpo_pairs
            res.append(item)

        for pair in dpo_pairs:
            dpo_item = {}

            system_prompt = advisor_label_system_prompt_en_for_train
            user_prompt = gen_predict_prompt(
                item['msc_dict'],
                len(item['msc_dict']),
                [],
            )
            dpo_item['conversations'] = [
                dict(
                    content=system_prompt.strip(),
                    role='system',
                ),
                dict(
                    content=user_prompt.strip(),
                    role='user',
                )
            ]
            chosen_lines = [pair['chosen_ss']['strategy']] + pair['chosen_ss']['next_strategy']
            reject_lines = [pair['reject_ss']['strategy']] + pair['reject_ss']['next_strategy']
            dpo_item['chosen'] = dict(content=make_response(chosen_lines), role='assistant')
            dpo_item['rejected'] = dict(content=make_response(reject_lines), role='assistant')
            dpo_item['source'] = 'es_prdict_ruq_ctx'
            dpo_item['id'] = tools.compute_md5_hash(str(dpo_item['conversations']) + str(dpo_item['chosen']) + str(dpo_item['rejected']))
            dpo_items.append(dpo_item)

    tools.rich_print_counter(counter)
    tools.print_label_count_and_label_lens_display(label2lens)
    tools.save2jsonl(res, "./tmp/es_predict_v2.ruq.ranked_pairs.jsonl")
    tools.save2jsonl(dpo_items, "./release_data/es_predict.dpo.v1.1.ruq_part.sharegpt.jsonl")


def _make_direct_good_vs_bad(item):
    res = []
    good_directs = [i for i in item['res'] if i['response_type'] == 'direct' and i['strategy_grade'] == 'good']
    bad_directs = [i for i in item['res'] if i['response_type'] == 'direct' and i['strategy_grade'] == 'bad']
    if good_directs and bad_directs:
        for good in good_directs:
            good_ss_item = item['strategys'][good['strategy_idx']-1]
            good_ss = [good_ss_item['strategy']] + good_ss_item['next_strategy']
            for bad in bad_directs:
                bad_ss_item = item['strategys'][bad['strategy_idx']-1]
                bad_ss = [bad_ss_item['strategy']] + bad_ss_item['next_strategy']
                res.append(dict(chosen_ss = good_ss, reject_ss=bad_ss, type='direct_response_good_vs_bad'))
    return res

def _make_direct_good_vs_not_reponse(item):
    res = []
    good_case = [i for i in item['res'] if i['response_type'] == 'direct' and i['strategy_grade'] == 'good']
    bad_case = [i for i in item['res'] if i['response_type'] == 'not_response' and i['strategy_grade'] == 'bad']
    if not good_case or not bad_case:
        return []
    for good in good_case:
        good_ss_item = item['strategys'][good['strategy_idx']-1]
        good_ss = [good_ss_item['strategy']] + good_ss_item['next_strategy']
        for bad in bad_case:
            bad_ss_item = item['strategys'][bad['strategy_idx']-1]
            bad_ss = [bad_ss_item['strategy']] + bad_ss_item['next_strategy']
            res.append(dict(chosen_ss = good_ss, reject_ss=bad_ss, type='direct_response_good_vs_not_response'))
    return res

def _make_direct_good_vs_indirect(item):
    res = []
    # 这个太多了，要采样一下
    used_bad_idxs = set()
    for idx, good in enumerate(item['res']):
        if not (good['response_type'] == 'direct' and good['strategy_grade'] == 'good'):
            continue
        good_ss_item = item['strategys'][good['strategy_idx']-1]
        good_ss = [good_ss_item['strategy']] + good_ss_item['next_strategy']

        all_indirect_case = [i for i in item['res'][idx+1:] if i['response_type'] == 'indirect' and i['strategy_idx'] not in used_bad_idxs]
        if not all_indirect_case:
            continue
        bad_cases = random.choices(all_indirect_case, k=1)
        for bad in bad_cases:
            used_bad_idxs.add(bad['strategy_idx'])
            bad_ss_item = item['strategys'][bad['strategy_idx']-1]
            bad_ss = [bad_ss_item['strategy']] + bad_ss_item['next_strategy']
            res.append(dict(chosen_ss = good_ss, reject_ss=bad_ss, type='direct_response_vs_indirect'))
    return res

@script.command()
@click.option('--debug', is_flag=True, default=False)
def make_ruq_predict_dpo_v2(debug):
    from es_script import gen_predict_prompt

    path = "/data/shi/gen/es_predict.ruq_rank_v2.jsonl.done"
    data = tools.load_jsonl(path, max_size=1000 if debug else None)
    type2counter = collections.defaultdict(Counter)
    dpo_items = []
    for_check_data = []
    sft_items = []

    for item in data:
        if len(item['res']) != len(item['strategys']):
            # type2counter['error_type']['skip result'] += 1
            continue
        dpo_pairs = []
        # 1. direct good vs bad
        dpo_pairs.extend(_make_direct_good_vs_bad(item))
        # 2. direct vs not_response
        dpo_pairs.extend(_make_direct_good_vs_not_reponse(item))
        # 3. direct good vs indirect good/bad
        dpo_pairs.extend(_make_direct_good_vs_indirect(item))
        for i in dpo_pairs:
            type2counter['pair_type'][i['type']] += 1
        
        if not dpo_pairs:
            continue
        dpo_item = {}
        system_prompt = advisor_label_system_prompt_en_for_train
        user_prompt = gen_predict_prompt(
            item['msc_dict'],
            len(item['msc_dict']),
            [],
        )
        dpo_item['conversations'] = [
            dict(
                content=system_prompt.strip(),
                role='system',
            ),
            dict(
                content=user_prompt.strip(),
                role='user',
            )
        ]
        for dpo_pair in dpo_pairs:
            dpo_item_copy = deepcopy(dpo_item)
            dpo_item_copy['chosen'] = dict(content=make_response(dpo_pair['chosen_ss']), role='assistant')
            dpo_item_copy['rejected'] = dict(content=make_response(dpo_pair['reject_ss']), role='assistant')
            dpo_item_copy['source'] = 'es_prdict_ruq_ctx'
            dpo_item_copy['id'] = tools.compute_md5_hash(str(dpo_item_copy['conversations']) + str(dpo_item_copy['chosen']) + str(dpo_item_copy['rejected']))
            dpo_items.append(dpo_item_copy)
            type2counter['chosen_ss'][dpo_pair['chosen_ss'][0]['Secondary_label']] += 1
            type2counter['reject_ss'][dpo_pair['reject_ss'][0]['Secondary_label']] += 1
        
        for_check_data.append(dict(msc_dict=item['msc_dict'], dpo_pairs=dpo_pairs))
        
        predict_samples = []
        for i in item['res']:
            if i['strategy_grade'] == 'good' and i['response_type'] == 'direct':
                predict_item = item['strategys'][i['strategy_idx']-1]
                predicts = [predict_item['strategy']] + predict_item['next_strategy']
                predict_samples.append(dict(
                    msg_idx=len(item['msc_dict']),
                    origin_text="",
                    predicts=predicts,
                ))


        sft_items.append(dict(
            info=item['info'],
            conversation=item['msc_dict'],
            predict_samples=predict_samples
        ))

    for k, v in type2counter.items():
        tools.rich_print_counter(v, title=k)
    tools.save2jsonl(dpo_items, './release_data/es_predict.dpo.ruq_rank_v2.dpo.jsonl')
    tools.save2jsonl(for_check_data, './tmp/es_predict.ruq_rank_v2.dpo.check.jsonl')
    tools.save2jsonl(sft_items, './predict_data/es_predict.ruq_rank_v2.dpo2sft.jsonl')

if __name__ == "__main__":
    script()