from copy import deepcopy
import os
import pdb
import sys
import json
import time
import click
import shutil
import datetime
from collections import Counter, defaultdict
import random
import asyncio
import logging
import collections
import functools
import itertools
from functools import partial
import traceback

from numpy import isin
import requests
from streamlit.runtime.caching.cached_message_replay import MsgData
from tqdm import tqdm, trange
from pydantic import BaseModel, model_validator

import backoff
from pytools import batch_official_script
from pytools.cli import script, make_sync
from pytools.tools import cprint, console
from pytools import tools, psychic_tool, gen_utils
from pytools.gen_utils import format_ts_ms_for_train, get_summary_desc
from pytools.batch_official_script import extract_json_from_response
from pytools import deduplicate_text

from template.ctx_label import es_predict_line_template, es_predict_line_pvp_user_prompt, ctx_desc_prompt_for_self_model, advisor_label_system_prompt_en_for_train, es_predict_line_user_prompt, strategy_code2desc, advisor_label_system_prompt_en_for_train_v2, advisor_label_system_prompt_en_for_train_v2_1
from template import predict as prompt_template
from es_script import gen_predict_prompt, print_label_count_and_label_lens_display

def req_ctx_desc_prompt(msc_dict, port=8280):
    """请求生成上下文描述的prompt"""
    api_url = f"http://localhost:{port}/api/v0/psychic_agent/build_extract_ctx_description_prompt"
    payload = {
        "history": msc_dict,
        "speed": "fast",
    }
    response = requests.post(api_url, json=payload)
    return response.json()

def req_related_strategys(msc_dict, ctx_desc, port=8280, speed='fast', top_k=5):
    """调用检索策略接口，获取相关策略并格式化输出"""
    api_url = f"http://localhost:{port}/api/v0/psychic_agent/retrieve_strategy"
    payload = {
        "history": msc_dict,
        "speed": speed,
        "top_k": top_k,
        "ctx_description": ctx_desc,
    }
    descs = []
    try:
        response = requests.post(api_url, json=payload)
        if response.status_code == 200:
            result = response.json()
            descs.append(f"\n=== 上下文描述 ===")
            descs.append(result.get("ctx_description", "无描述"))
            
            descs.append(f"\n=== 检索到的策略 (top_k={top_k}) ===")
            strategies = result.get("strategies", [])
            for i, strategy in enumerate(strategies, 1):
                descs.append(f"\n策略 {i}:")
                descs.append(f"  策略名称: {strategy.get('strategy', 'N/A')}")
                descs.append(f"  具体场景: {strategy.get('specific_ctx', 'N/A')}")
                advantages = strategy.get('strategy_advantage', [])
                if advantages:
                    descs.append(f"  策略优势:")
                    for advantage in advantages:
                        descs.append(f"    - {advantage}")
            descs.append(f"\n=== 检索到的策略结束 ===")
    except Exception as e:
        logging.error(f"调用检索策略接口失败: {e}")
        return []
    return "\n".join(descs)

@script.command("build_ctx_desc_tasks")
@click.option("--debug", default=True)
def build_ctx_desc_tasks(debug):
    """生成ctx 描述任务 做RAG检索真人策略"""
    path  ="/data/shi/gen/es_strategy_reply.v2.full.jsonl.0822.dpo_v2.done.for_predict"
    data = tools.load_jsonl(path, max_size=1000 if debug else None)
    # ctx_id = pair_id + msg_idx
    ctx_id2predict_lines = collections.defaultdict(list)
    ctx_id2msc_dict = {}

    for i in data:
        ctx_id = i['info']['pair_id'] + str(i['sample']['msg_idx'])
        line = i['now_strategy']
        if "multi_res" not in i:
            continue
        line['replys'] = i['multi_res']
        line['next_strategy'] = i['next_strategy']
        ctx_id2predict_lines[ctx_id].append(line)
        msc_dict = i['msc_dict'][:i['sample']['msg_idx']]
        ctx_id2msc_dict[ctx_id] = msc_dict

    tasks = []
    for ctx_id, msc_dict in ctx_id2msc_dict.items():
        msc_prompt = psychic_tool.build_xml_prompt_by_msc_dict(msc_dict[-23:], only_msg=True)
        prompt = ctx_desc_prompt_for_self_model.format(msc_prompt=msc_prompt)
        tasks.append(dict(
            prompt=prompt,
            ctx_id=ctx_id,
        ))
    gen_config = dict(
        gen_type="str",
        model_keywords="qw1.7b.es_predict.rank.desc.0912.sft",
        system_prompt="",
        generate_config={}
    )
    tools.save2jsonl(tasks, "/data/shi/gen/predict/ctx_desc.jsonl")
    tools.save2json(gen_config, "/data/shi/gen/predict/ctx_desc.json.config")


@script.command("build_es_predict_dpo_tasks")
@click.option("--debug", default=True)
@click.option("--task_num", default=30000, type=int)
def build_es_predict_dpo_tasks(debug, task_num):
    """
    一个ctx下跑了多个策略对应的结果
    """
    path  ="/data/shi/gen/es_strategy_reply.v2.full.jsonl.0822.dpo_v2.done.for_predict"
    data = tools.load_jsonl(path, max_size=100000 if debug else None)
    # ctx_id = pair_id + msg_idx
    ctx_id2predict_lines = collections.defaultdict(list)
    ctx_id2msc_dict = {}
    ctx_id2related_strategys = {}

    exist_data = tools.load_jsonl("/data/shi/gen/predict/predict_dpo.v0.jsonl.done")
    exist_ctx_ids = set([i['ctx_id'] for i in exist_data])

    counter = Counter()

    for i in data:
        ctx_id = i['info']['pair_id'] + str(i['sample']['msg_idx'])
        line = i['now_strategy']
        if "multi_res" not in i:
            continue
        line['replys'] = i['multi_res']
        line['next_strategy'] = i['next_strategy']
        ctx_id2predict_lines[ctx_id].append(line)
        msc_dict = i['msc_dict'][:i['sample']['msg_idx']]
        ctx_id2msc_dict[ctx_id] = msc_dict


    output_dir = "/tmp/es_predict_pvp_user_prompts"
    if not os.path.exists(output_dir):
        os.makedirs(output_dir)
    
    ctx_id_descs = tools.load_jsonl("/data/shi/gen/predict/ctx_desc.jsonl.done")
    ctx_id2desc = {i['ctx_id']: i['res'] for i in ctx_id_descs}

    saved_count = 0
    # tasks = []
    tasks = exist_data
    for ctx_id, lines in tqdm(ctx_id2predict_lines.items(), total=task_num):
        if ctx_id in exist_ctx_ids:
            continue

        msc_dict = ctx_id2msc_dict[ctx_id]

        lines_tag_set = set()
        lines_dedup = []
        for line in lines:
            if line['Secondary_label'] in lines_tag_set:
                continue
            lines_tag_set.add(line['Secondary_label'])
            lines_dedup.append(line)

        if len(lines_dedup) == 1:
            continue

        lines = lines_dedup
        if ctx_id not in ctx_id2desc:
            continue

        ctx_desc = ctx_id2desc[ctx_id]
        if "</think>" not in ctx_desc:
            counter['ctx_desc not contain think'] += 1
            continue
        ctx_desc = ctx_desc.split("</think>", 1)[-1].strip()
        if not ctx_desc:
            continue
        if ctx_id not in ctx_id2related_strategys:
            ctx_id2related_strategys[ctx_id] = req_related_strategys(msc_dict, ctx_desc)

        datetime = tools.format_ts_ms_for_train(msc_dict[-1]['ts_ms'])
        msc_prompt = psychic_tool.build_msc_prompt_by_msc_dict(ctx_id2msc_dict[ctx_id][-20:])
        line_prompts = []

        random.shuffle(lines)
        for idx, line in enumerate(lines[:4]):
            line_prompt = es_predict_line_template.format(idx=idx, strategy_desc=line['Strategy'], replys=line['replys'])
            line_prompts.append(line_prompt)

        prompt = es_predict_line_pvp_user_prompt.format(
            datetime=datetime,
            msc_prompt=msc_prompt, predict_lines="\n".join(line_prompts),
            related_strategys=ctx_id2related_strategys[ctx_id]
        )
        
        save_path = "/data/shi/gen/predict/predict_dpo.v0.jsonl.full"
        item = dict(prompt=prompt, ctx_id=ctx_id, lines=lines[:4], msc_dict=msc_dict, strategy_lines=lines_dedup)
        tools.append2jsonl(item, save_path)
        # tasks.append(item)
        saved_count += 1
        if saved_count > task_num:
            break

    tools.rich_print_counter(counter)
    gen_config = dict(
        gen_type="list_of_dict",
        require_keys=['strategy_idx', 'grade', 'sample_reason'],
        model_keywords="bytedance/seed-oss-36b-instruct",
        generate_config=dict(
            temperature=1.1,
            top_p=0.95,
            max_tokens=3500,
        ),
        system_prompt="",
    )
    # tools.save2jsonl(tasks, "/data/shi/gen/predict/predict_dpo.v0.jsonl.full")
    tools.save2json(gen_config, "/data/shi/gen/predict/predict_dpo.v0.json.config")


@script.command('format_finetune_data')
@click.option("--no_think_mode", is_flag=True)
def format_finetune_data(no_think_mode):
    """seed 36B 做数据的 pvp think 模型, 从qwq32b 蒸馏到8b左右的量级上"""
    from transformers import AutoTokenizer
    tokenizer = AutoTokenizer.from_pretrained("/data3/public/models/Qwen3-1.7B")

    path = "/data/shi/gen/predict/predict_dpo.v0.jsonl.full.done"
    save_path = "./release_data/es_predict_rank.finetune.32b.jsonl"

    # path = "/data/shi/gen/predict/ctx_desc.v0.jsonl.done"
    # save_path = "./release_data/es_predict_ctx_desc.finetune.jsonl"
    data = tools.load_jsonl(path)

    counter = Counter()
    input_lens = []
    output_lens = []
    total_lens = []
    openai_dataset_shortened = []
    for i in tqdm(data):
        input = i['prompt']
        output = "<think>\n" + i['think'] + "</think>\n\n" + json.dumps(i['res'], indent=4, ensure_ascii=False)
            
        input_token_len = len(tokenizer.encode(input))
        output_token_len = len(tokenizer.encode(output))
        # if output_token_len > 100:
        #     continue
        input_lens.append(input_token_len)
        output_lens.append(output_token_len)
        total_lens.append(input_token_len + output_token_len)

        openai_dataset_shortened.append(dict(
            conversations=[
                {"role": "user", "content": input},
                {"role": "assistant", "content": output},
            ],
        ))
    tools.rich_print_counter(counter)
    tools.display_distribution(input_lens, "input token lens")
    tools.display_distribution(output_lens, "output token lens")
    tools.display_distribution(total_lens, "total token lens")
    tools.save2jsonl(openai_dataset_shortened, save_path)

@script.command("convert_ctx_desc_done_for_check")
@click.option("--debug", default=True)
def convert_ctx_desc_done_for_check(debug):
    path  ="/data/shi/gen/es_strategy_reply.v2.full.jsonl.0822.dpo_v2.done.for_predict"
    data = tools.load_jsonl(path, max_size=100000 if debug else None)
    ctx_id2msc_dict = {}
    for i in data:
        ctx_id = i['info']['pair_id'] + str(i['sample']['msg_idx'])
        msc_dict = i['msc_dict'][:i['sample']['msg_idx']]
        ctx_id2msc_dict[ctx_id] = msc_dict

    path = "/data/shi/gen/predict/ctx_desc.jsonl.done"
    ctx_desc_data = tools.load_jsonl(path, max_size=10000 if debug else None)
    final_res = []
    for i in ctx_desc_data:
        ctx_id = i['ctx_id']
        if ctx_id not in ctx_id2msc_dict:
            continue
        i['msc_dict'] = ctx_id2msc_dict[ctx_id]
        if "</think>" not in i['res']:
            continue
        if len(i['think']) < 100:
            continue
        i['ctx_desc'] = i['res'].split("</think>", 1)[-1].strip()
        # if len(i['ctx_desc']) > 100:
        #     continue
        del i['prompt']
        i['len_ctx_desc'] = len(i['ctx_desc'])
        final_res.append(i)

    tools.save2jsonl(final_res, "/data/shi/gen/predict/ctx_desc.jsonl.done.for_check")
    

def make_response(v):
    """将策略列表格式化为JSON代码块字符串"""
    if not isinstance(v, list):
        raise ValueError(f"v is not a list: {v}")
    response_str = "```json\n" + json.dumps(v, ensure_ascii=False, indent=4) + "\n```"
    return response_str

# es predict v1 dpo 数据
@script.command("build_es_predict_dpo")
@click.option("--debug", default=True)
@click.option("--skip_ruq_ctx", default=True)
def build_es_predict_dpo(debug, skip_ruq_ctx):
    """es predict v1 dpo数据"""
    from es_script import gen_predict_prompt
    from reply_user_question import req_user_question_detect


    path = "/data/shi/gen/predict/predict_dpo.v0.jsonl.full.done"
    data = tools.load_jsonl(path, max_size=1000 if debug else None)
    train_data = []

    need_to_check_data = []
    need_to_check_tag = ["A2.4", "A4.2", "A5.1", "A1.4"]


    def make_predict_line(k):
        """构建预测行数据，合并当前策略和下一策略"""
        base = k
        next_line = deepcopy(k['next_strategy'])
        del base['replys']
        del base['next_strategy']
        return [base] + next_line


    counter = Counter()
    dpo_items = []
    chosen_counter = Counter()
    reject_counter = Counter()

    remove_tag_and_rate = {
        # "A2.3": 0.4,
        # "A2.2": 0.2
    }
    chosen_and_reject_lens = []
    for item in data:
        need_to_check_flag = False
        try:
            all_grades = [i['grade'] for i in item['res']]
            if len(set(all_grades)) == 1 or "bad" not in all_grades:
                counter['not found bad'] += 1
                continue
            good_idxs = [i['strategy_idx'] for i in item['res'] if i['grade'] =='good']
            bad_idxs = [i['strategy_idx'] for i in item['res'] if i['grade'] =='bad']
            dpo_item = {"id": "id_gen"}

            while len(good_idxs) and len(bad_idxs):
                good_idx = good_idxs.pop(0)
                bad_idx = bad_idxs.pop(0)
                chosen_lines = make_predict_line(item['lines'][good_idx])[:3]
                reject_lines = make_predict_line(item['lines'][bad_idx])[:3]
                if chosen_lines[0]['Secondary_label'] in remove_tag_and_rate:
                    if random.random() < remove_tag_and_rate[chosen_lines[0]['Secondary_label']]:
                        continue

                if chosen_lines[0]['Secondary_label'] in need_to_check_tag and not need_to_check_flag:
                    need_to_check_data.append(item)
                    need_to_check_flag = True

                chosen_and_reject_lens.append(len(chosen_lines))
                chosen_and_reject_lens.append(len(reject_lines))
                dpo_item['chosen'] = dict(content=make_response(chosen_lines), role='assistant')
                dpo_item['rejected'] = dict(content=make_response(reject_lines), role='assistant')
                dpo_item['chosen_item'] = chosen_lines
                dpo_item['rejected_item'] = reject_lines
                dpo_item['pair_id'] = item['ctx_id'][:73]
                dpo_item['msg_idx'] = int(item['ctx_id'][73:])
                dpo_item['source'] = 'es_predict_dpo_common_pvn'
                dpo_items.append(dpo_item)
                chosen_counter[f'{chosen_lines[0]['Secondary_label']}'] += 1
                reject_counter[f'{reject_lines[0]['Secondary_label']}'] += 1
                counter[f'chosen>reject : {len(chosen_lines) >= len(reject_lines)}'] += 1
        except Exception as e:
            counter[f'error: {e}'] += 1
            continue

    tools.rich_print_counter(counter)
    tools.rich_print_counter(chosen_counter, 'chosen')
    tools.rich_print_counter(reject_counter, 'rejected')
    # tools.display_distribution(chosen_and_reject_lens, 'chosen and reject lens')
    # tools.save2jsonl(need_to_check_data, "./tmp/es_predict_need_to_check_data.jsonl")
    input("check")

    base_data = tools.load_pkl('/data3/public/data/sft_data.sum.v8.1.with_sum.pkl')
    pair_id2conv = {i['info']['pair_id']: i['conversation'] for i in base_data}
    pair_id2summarise = {i['info']['pair_id']: i['summaries'] for i in base_data}

    log_id_set = set()
    counter = Counter()
    es_sft_data = []
    for item in tqdm(dpo_items):
        if "pair_id" not in item:
            counter['pair_id not in item'] += 1
            continue
        system_prompt = advisor_label_system_prompt_en_for_train
        msc_dict = pair_id2conv[item['pair_id']][:item['msg_idx']]
        if skip_ruq_ctx and msc_dict and msc_dict[-1]['from_user']:
            label, _ = req_user_question_detect(msc_dict)
            if label:
                continue

        es_sft_data.append(dict(
            conversation=pair_id2conv[item['pair_id']],
            info={
                "pair_id": item['pair_id'],
            },
            predict_samples=[
                {
                    'msg_idx': item['msg_idx'],
                    'origin_text': pair_id2conv[item['pair_id']][item['msg_idx']]['text'],
                    'predicts': item['chosen_item'],
                }
            ],
            summaries=pair_id2summarise[item['pair_id']],
        ))

        user_prompt = gen_predict_prompt(
            pair_id2conv[item['pair_id']],
            item['msg_idx'],
            pair_id2summarise[item['pair_id']]
        )
        item['conversations'] = [
            dict(
                content=system_prompt.strip(),
                role='system',
            ),
            dict(
                content=user_prompt.strip(),
                role='user',
            )
        ]
        item['id'] = tools.compute_md5_hash(str(item['conversations']) + str(item['chosen']) + str(item['rejected']))
        if item['id'] in log_id_set:
            counter['id already exists'] += 1
            continue
        log_id_set.add(item['id'])
        del_keys = ['chosen_item', 'rejected_item', 'pair_id', 'msg_idx']
        for k in del_keys:
            if k in item:
                del item[k]
        train_data.append(item)

    tools.rich_print_counter(counter)

    # # dpo v1 使用了remove_tag_and_rate 做了一些样本平衡的
    # save_path = "./release_data/es_predict.dpo.v1.sharegpt.jsonl"
    if debug:
        return

    # dpo v1.1 
    save_path = "./release_data/es_predict.dpo.v1.1_rag_part.sharegpt.jsonl"
    # dpo v1.2 
    if skip_ruq_ctx:
        save_path = "./release_data/es_predict.dpo.v1.2_rag_part.not_ruq.sharegpt.jsonl"
    # tools.save2jsonl(train_data, save_path)

    sft_save_path = "./predict_data/es_predict.dpov12sft.not_ruq.jsonl"
    tools.save2jsonl(es_sft_data, sft_save_path)
    return 


@script.command('diff_llm_predict_rank_results')
def diff_llm_predict_rank_results():
    """
    对比不同llm 在predict dpo rank的 结果
    """
    paths = [
        "/data/shi/gen/predict/predict_dpo.v0.jsonl.done.deepseek-reasoner",
        "/data/shi/gen/predict/predict_dpo.v0.jsonl.done", # oss-36b
    ]
    prompt2diff_results = collections.defaultdict(list)
    for path in paths:
        data = tools.load_jsonl(path, max_size=1000)
        prompt_sets = set()
        for item in data:
            if item['prompt'] in prompt_sets:
                continue
            prompt_sets.add(item['prompt'])
            prompt2diff_results[item['prompt']].append(item)

    need_check_items = []
    counter = Counter()

    for prompt, results in prompt2diff_results.items():
        if len(results) == 1:
            continue

        deepseek_result = results[0]
        oss_result = results[1]
        infos = []

        try:
            if deepseek_result['res'][0]['strategy_idx'] != oss_result['res'][0]['strategy_idx']:
                counter['diff strategy_idx'] += 1
                infos.append("# TOP1 差异: \n模型A TOP1 策略idx= {}, \n模型B TOP1 策略idx = {}".format(deepseek_result['res'][0]['strategy_idx'], oss_result['res'][0]['strategy_idx']))

            idx2grade = {i['strategy_idx']: i['grade'] for i in deepseek_result['res']}
            for i in oss_result['res']:
                if idx2grade[i['strategy_idx']] != i['grade']:
                    counter['diff grade'] += 1
                    infos.append("# 评级差异: \n模型A 策略idx= {}, 等级= {}, \n模型B 策略idx = {}, 等级= {}".format(i['strategy_idx'], idx2grade[i['strategy_idx']], i['strategy_idx'], i['grade']))
        except:
            pass
        
        if infos:
            deepseek_result['infos'] = infos
            deepseek_result['oss_res'] = oss_result['res']
            need_check_items.append(deepseek_result)


    tools.rich_print_counter(counter)
    # tools.save2jsonl(need_check_items, "./tmp/es_predict_diff_llm_rank.jsonl")
    tools.save2jsonl(need_check_items, "./tmp/es_predict_diff_llm_rank.infos.jsonl")

@script.command('build_empathy_ctx_predict_sft_output')
def build_empathy_ctx_predict_sft_output():
    """构建需要共情上下文的predict sft模型输出任务"""

    from transformers import AutoTokenizer # 后面拼prompt要用到
    from es_script import gen_predict_prompt
    path = "/data/shi/gen/empathy_ctx_recall_from_robot_ctx.jsonl.done"
    counter = Counter()
    tasks = []
    order_ids = set()
    
    cprint("开始处理共情上下文数据...")
    for item in tools.yield_jsonl(path):
        try:
            if 'res' not in item:
                counter['没有res字段'] += 1
                continue
                
            empathy_result = item['res'].split("</think>")[-1].strip()
            if empathy_result not in ['True', 'False']:
                counter['共情判断结果格式错误'] += 1
                continue
        except Exception as e:
            counter['数据解析异常'] += 1
            continue
            
        if empathy_result != 'True':
            counter['不需要共情的上下文'] += 1
            continue

        order_id = item['order_id']
        order_ids.add(order_id)
        user_prompt = gen_predict_prompt(item['msc_dict'], len(item['msc_dict']), [])
        item['prompt'] = user_prompt
        tasks.append(item)

    for i in tqdm(tasks, desc='render prompt'):
        i['format_prompt'] = gen_utils.gen_formated_prompt(
            i['prompt'],
            advisor_label_system_prompt_en_for_train, 
            "/data3/public/es_models/psy-l3.1-8b.full.es_predict.v1.1.e1/",
            "llama3"
        )
        del i['prompt']
        del i['think']
        del i['res']

    save_path = "/data/shi/gen/es_predict.empathy_ctx.sft_output.jsonl"
    tools.save2jsonl(tasks, save_path)
    
    gen_config = {
        "type": "completions",
        "require_keys": ['Strategy', 'Primary_label', 'Secondary_label'],
        "key2vaild_values": {
            "Primary_label": ['A1', "A2", "A3", "A4", "A5", "A6"],
            "Secondary_label": ['A1.1', 'A1.2', 'A1.3', 'A1.4', 'A1.5', 'A2.1', 'A2.2', 'A2.3', 'A2.4', 'A2.5', 'A3.1', 'A3.2', 'A4.1', 'A4.2', 'A5.1', 'A5.2', 'A5.3', 'A6.1'],
        },
        "generate_config": {
            "temperature": 0.9,
            "n": 3,
            "max_tokens": 120,
        },
        "gen_type": "list_of_dict",
        "model_keywords": "es_predict"
    }
    
    config_path = "/data/shi/gen/es_predict.empathy_ctx.sft_output.json.config"
    tools.save2json(gen_config, config_path)
    counter['order_ids'] = len(order_ids)
    tools.rich_print_counter(counter)

@script.command("build_robot_ctx_predict_sft_output")
def build_robot_ctx_predict_sft_output():
    """机器人走流程ctx的predict sft模型输出任务, 做predict dpo数据优化"""

    from transformers import AutoTokenizer # 后面拼prompt要用到
    from es_script import gen_predict_prompt
    path = '../light-data/tmp/robot_ctx_and_output.jsonl.0911'
    counter = Counter()
    tasks = []
    order_ids = set()
    
    for item in tools.yield_jsonl(path):
        if not item['msc_dict']:
            continue
        order_id = item['order_id']
        order_ids.add(order_id)
        user_prompt = gen_predict_prompt(item['msc_dict'], len(item['msc_dict']), [])
        item['prompt'] = user_prompt
        tasks.append(item)

    for i in tqdm(tasks, desc='render prompt'):
        i['format_prompt'] = gen_utils.gen_formated_prompt(
            i['prompt'],
            advisor_label_system_prompt_en_for_train, 
            "/data3/public/es_models/psy-l3.1-8b.full.es_predict.v1.1.e1/",
            "llama3"
        )
        del i['prompt']

    save_path = "/data/shi/gen/es_predict.robot_ctx.sft_output.jsonl"
    tools.save2jsonl(tasks, save_path)
    
    gen_config = {
        "type": "completions",
        "require_keys": ['Strategy', 'Primary_label', 'Secondary_label'],
        "key2vaild_values": {
            "Primary_label": ['A1', "A2", "A3", "A4", "A5", "A6"],
            "Secondary_label": ['A1.1', 'A1.2', 'A1.3', 'A1.4', 'A1.5', 'A2.1', 'A2.2', 'A2.3', 'A2.4', 'A2.5', 'A3.1', 'A3.2', 'A4.1', 'A4.2', 'A5.1', 'A5.2', 'A5.3', 'A6.1'],
        },
        "generate_config": {
            "temperature": 0.9,
            "n": 3,
            "max_tokens": 120,
        },
        "gen_type": "list_of_dict",
        "model_keywords": "es_predict"
    }
    
    config_path = "/data/shi/gen/es_predict.robot_ctx.sft_output.json.config"
    tools.save2json(gen_config, config_path)
    counter['order_ids'] = len(order_ids)
    tools.rich_print_counter(counter)

@script.command("build_empathy_dpo_data")
@click.option("--debug", default=False)
@click.option("--max_size", default=100000, type=int)
def build_empathy_dpo_data(debug, max_size):
    """
    基于共情上下文的predict sft输出，生成共情(A4.x) vs 非共情策略的DPO训练数据
    同时输出predict_samples格式的数据，与reply_user_question.py中format_to_predict_samples函数输出结构一致
    """
    # 输入文件路径
    input_path = "/data/shi/gen/es_predict.empathy_ctx.sft_output.jsonl.done"
    save_path = "./release_data/es_predict.empathy.dpo.v1.sharegpt.jsonl"
    predict_samples_save_path = "./predict_data/es_predict.empathy.predict_samples.jsonl"
    
    data = tools.load_jsonl(input_path, max_size=max_size if debug else None)
    
    counter = Counter()
    dpo_items = []
    predict_samples_data = []
    
    def has_empathy_strategy(strategy_group):
        """判断策略组合中是否包含共情策略(A4.x)"""
        if not isinstance(strategy_group, list):
            strategy_group = [strategy_group]
        return any(s.get('Secondary_label', '').startswith('A4.') for s in strategy_group)
    
    def has_only_non_empathy_strategies(strategy_group):
        """判断策略组合中是否只包含非共情策略"""
        if not isinstance(strategy_group, list):
            strategy_group = [strategy_group]
        return all(not s.get('Secondary_label', '').startswith('A4.') and s.get('Secondary_label', '') != '' for s in strategy_group)
    
    def make_strategy_response(strategy_list):
        """构建策略响应格式"""
        response_str = "```json\n" + json.dumps(strategy_list, ensure_ascii=False, indent=4) + "\n```"
        return response_str
    
    # 遍历数据，找到共情vs非共情的对比
    for item in tqdm(data, desc="处理共情DPO数据"):
        try:
            if 'multi_res' not in item:
                counter['缺少multi_res字段'] += 1
                continue
                
            # 获取所有策略组合
            empathy_groups = []
            non_empathy_groups = []
            
            for strategy_group in item['multi_res']:
                if has_empathy_strategy(strategy_group):
                    empathy_groups.append(strategy_group)
                elif has_only_non_empathy_strategies(strategy_group):
                    non_empathy_groups.append(strategy_group)
            
            if not empathy_groups or not non_empathy_groups:
                counter['策略类型不足，无法构成对比'] += 1
                continue
                
            chosen_empathy_group = empathy_groups[0]
            rejected_non_empathy_group = non_empathy_groups[0]
            
            # 构建DPO数据项
            dpo_item = {
                "id": tools.compute_md5_hash(item['order_id'] + str(chosen_empathy_group) + str(rejected_non_empathy_group)),
                "chosen": {
                    "content": make_strategy_response(chosen_empathy_group),
                    "role": "assistant"
                },
                "rejected": {
                    "content": make_strategy_response(rejected_non_empathy_group), 
                    "role": "assistant"
                },
                "source": "es_empathy_dpo_v1",
                "conversations": [
                    {
                        "content": item.get('format_prompt', '').split('<|start_header_id|>user<|end_header_id|>\n\n')[-1].split('<|eot_id|>')[0],
                        "role": "user"
                    }
                ]
            }
            
            # 添加元数据
            dpo_item['empathy_strategy_group'] = chosen_empathy_group
            dpo_item['non_empathy_strategy_group'] = rejected_non_empathy_group
            dpo_item['order_id'] = item['order_id']
            
            dpo_items.append(dpo_item)
            
            # 构建predict_samples格式数据项
            conversation = item['msc_dict']
            
            predict_samples_item = {
                "info": {"order_id": item['order_id']},
                "conversation": conversation,
                "predict_samples": [
                    {
                    "msg_idx": len(conversation),
                    "origin_text": "",
                    "predicts": chosen_empathy_group,
                    }
                ]
            }
            
            predict_samples_data.append(predict_samples_item)
            
            counter['成功生成DPO对'] += 1
            counter[f'共情策略组合长度_{len(chosen_empathy_group)}'] += 1
            counter[f'非共情策略组合长度_{len(rejected_non_empathy_group)}'] += 1
            
            # 统计策略类型
            for strategy in chosen_empathy_group:
                if strategy.get('Secondary_label', '').startswith('A4.'):
                    counter[f'共情策略类型_{strategy["Secondary_label"]}'] += 1
            for strategy in rejected_non_empathy_group:
                if strategy.get('Secondary_label', ''):
                    counter[f'非共情策略类型_{strategy["Secondary_label"]}'] += 1
            
        except Exception as e:
            counter[f'处理异常_{str(e)[:50]}'] += 1
            continue
    
    # 保存结果
    tools.save2jsonl(dpo_items, save_path)
    tools.save2jsonl(predict_samples_data, predict_samples_save_path)
    tools.rich_print_counter(counter)
    
    cprint(f"✅ DPO数据生成完成！", "green")
    cprint(f"📁 DPO输出文件: {save_path}", "blue")
    cprint(f"📁 predict_samples输出文件: {predict_samples_save_path}", "blue")
    cprint(f"📊 总共生成 {len(dpo_items)} 条DPO训练数据", "yellow")
    cprint(f"📊 总共生成 {len(predict_samples_data)} 条predict_samples数据", "yellow")

@script.command("")
def build_ctx_output_predict():
    """回应用户问题的专项数据，看这些ctx下predict的输出"""
    import transformers

    path = "./tmp/reply_user_question_robot_ctx.jsonl"
    data = tools.load_jsonl(path)
    prompt_sets = set()

    tasks = []
    for item in data:
        msc_dict = item['msc_dict']
        prompt = gen_predict_prompt(msc_dict, msg_idx=len(msc_dict))
        item['prompt'] = prompt
        if prompt in prompt_sets:
            continue
        prompt_sets.add(prompt)
        tasks.append(item)
    
    for i in tqdm(tasks, desc='render prompt'):
        i['format_prompt'] = gen_utils.gen_formated_prompt(
            i['prompt'],
            advisor_label_system_prompt_en_for_train, 
            "/data3/public/es_models/psy-l3.1-8b.full.es_predict.v1.1.e1/",
            "llama3"
        )
        del i['prompt']

    gen_config = {
        "type": "completions",
        "require_keys": ['Strategy', 'Primary_label', 'Secondary_label'],
        "key2vaild_values": {
            "Primary_label": ['A1', "A2", "A3", "A4", "A5", "A6"],
            "Secondary_label": ['A1.1', 'A1.2', 'A1.3', 'A1.4', 'A1.5', 'A2.1', 'A2.2', 'A2.3', 'A2.4', 'A2.5', 'A3.1', 'A3.2', 'A4.1', 'A4.2', 'A5.1', 'A5.2', 'A5.3', 'A6.1'],
        },
        "generate_config": {
            "temperature": 0.9,
            "n": 10,
            "max_tokens": 120,
        },
        "gen_type": "list_of_dict",
        "model_keywords": "es_predict"
    }
    path = "/data/shi/gen/es_predict.ruq_ctx.sft_output.jsonl"
    config_path = path.replace(".jsonl", ".json.config")
    tools.save2json(gen_config, config_path)
    tools.save2jsonl(tasks, path)

class strategy_item(BaseModel):
    """策略项数据模型，用于验证策略标签和内容"""
    Primary_label: str
    Secondary_label: str
    Strategy: str

    @model_validator(mode='before')
    def check_label(cls, values):
        Primary_label_vals = ['A1', "A2", "A3", "A4", "A5", "A6"]
        Secondary_label_vals = ['A1.1', 'A1.2', 'A1.3', 'A1.4', 'A1.5', 'A2.1', 'A2.2', 'A2.3', 'A2.4', 'A2.5', 'A3.1', 'A3.2', 'A4.1', 'A4.2', 'A5.1', 'A5.2', 'A5.3', 'A6.1']
        assert values['Primary_label'] in Primary_label_vals, f"Primary_label 不正确: {values['Primary_label']}"
        assert values['Secondary_label'] in Secondary_label_vals, f"Secondary_label 不正确: {values['Secondary_label']}"
        return values
    
    @model_validator(mode='before')
    def check_strategy(cls, values):
        assert len(values['Strategy']) > 0, f"Strategy 不能为空: {values}"
        return values
    

def test_energy_connect_tag():
    from reply_user_question import req_energy_connect_tag, req_es_enter_stage
    msc_dict = [{'from_user': True, 'text': 'Hello!!!'}]
    req_energy_connect_tag(msc_dict)
    req_es_enter_stage(msc_dict)

@script.command()
@click.option("--dir", default="./es_data/predict_data_v2_4")
def preprocess_es_sft_subitem(dir):
    test_energy_connect_tag()
    """预处理 es sft 子项, 打上各类分类器标签"""
    base_dir = dir
    paths = [os.path.join(base_dir, f) for f in os.listdir(base_dir) if 'jsonl' in f]
    if os.path.exists("./data/msc_dict2conv.json"):
        msc_dict2conv = tools.load_json("./data/msc_dict2conv.json")
    else:
        msc_dict2conv = {}
    if os.path.exists("./data/msc_dict2enter_stage.json"):
        msc_dict2enter_stage = tools.load_json("./data/msc_dict2enter_stage.json")
    else:
        msc_dict2enter_stage = {}

    def get_msc_dict_ss(msc_dict):
        return psychic_tool.build_msc_prompt_by_msc_dict(msc_dict)

    from reply_user_question import req_energy_connect_tag, req_es_enter_stage
    for p in tqdm(paths, position=0):
        data = tools.load_jsonl(p)

        for item in tqdm(data, position=1):
            for sample in item['predict_samples']:
                try:
                    msg_idx = sample['msg_idx']
                except Exception as e:
                    cprint(f"process error in path: {p}, sample: {sample}, error: {e}")

                msc_dict = item['conversation'][:msg_idx]
                msc_dict = msc_dict[-23:]

                enter_es_stage = 2
                if len(msc_dict) > 23:
                    conv_stage = 1
                    enter_es_stage = 1
                if 'conversation_stage' in sample:
                    sample['conv_stage'] = sample['conversation_stage']
                if 'conv_stage' in sample and 'enter_es_stage' in sample:
                    continue
                
                conv_stage = msc_dict2conv.get(get_msc_dict_ss(msc_dict), None) or req_energy_connect_tag(msc_dict)
                enter_es_stage = msc_dict2enter_stage.get(get_msc_dict_ss(msc_dict), None) or req_es_enter_stage(msc_dict)
                msc_dict2conv[get_msc_dict_ss(msc_dict)] = conv_stage
                msc_dict2enter_stage[get_msc_dict_ss(msc_dict)] = enter_es_stage
                sample['conv_stage'] = conv_stage
                sample['enter_es_stage'] = enter_es_stage
        tools.save2jsonl(data, p)
    tools.save2json(msc_dict2conv, "./data/msc_dict2conv.json")
    tools.save2json(msc_dict2enter_stage, "./data/msc_dict2enter_stage.json")

def load_es_predict_sft_sub_data(debug):
    base_dir = "./es_data/predict_data_v2_4_2"
    paths = [os.path.join(base_dir, f) for f in os.listdir(base_dir) if 'jsonl' in f]
    filtered_paths = [i for i in paths if '.TRASH' not in i]
    if filtered_paths != paths:
        cprint(f"过滤掉 {len(paths) - len(filtered_paths)} 个文件")
        cprint("过滤列表: ", [i for i in paths if '.TRASH' in i])
    paths = filtered_paths
    cprint("数据列表: ", paths)
    data = []
    for p in paths:
        s_data = tools.load_jsonl(p, max_size=1000 if debug else None)
        for i in s_data:
            i['source'] = p
        data.extend(s_data)
    return data

@script.command('merge_es_predict_sft_data')
@click.option("--debug", default=False)
@click.option("--system_template_version", default='v2_1')
@click.option("--filter_conv_stage", default=True) # 解读策略和走流程策略隔离开
@click.option("--skip_process_strategy", default=False) # 不要走流程的标签
def merge_es_predict_sft_data(debug, system_template_version, filter_conv_stage, skip_process_strategy):
    data = load_es_predict_sft_sub_data(debug)
    pair_id2summaries = gen_utils.load_pair_id2summary()
    merge_es_predict_sft_data_func(data, pair_id2summaries, system_template_version, filter_conv_stage, skip_process_strategy)

def merge_es_predict_sft_data_func(data, pair_id2summaries, system_template_version='v2_1', filter_conv_stage=True, skip_process_strategy=False):
    """合并 predict sft_v2 数据"""
    
    process_stage_tags = ['A1.1','A1.2', 'A1.3', 'A6.1', 'A1.5'] # A1.5 能量链接可以忽略，避免一股脑非要能量链接
    system_prompt_dict = {
        'v2': advisor_label_system_prompt_en_for_train_v2,
        'v2_1': advisor_label_system_prompt_en_for_train_v2_1,
        'v1': advisor_label_system_prompt_en_for_train
    }
    system_prompt = system_prompt_dict[system_template_version]

    train_data = []
    type2counter = collections.defaultdict(lambda : collections.Counter())
    label2lens = collections.defaultdict(list)
    pair_id2max_process_msg_idx = {} # 走流程策略前不出现解读策略

    for item in tqdm(data):
        if 'pair_id' not in item['info']:
            item['info']['pair_id'] = psychic_tool.convert_order_id2pair_id(item['info']['order_id'])
        if not item['conversation']:
            cprint(f"order_id: {item['info']} 没有 conversation")
            continue
        for sample in item['predict_samples']:
            msg_idx = sample['msg_idx']
            summary_desc = get_summary_desc(msg_idx, pair_id2summaries.get(item['info']['pair_id'], None))
            msc_dict = item['conversation'][:msg_idx]
            msc_dict = msc_dict[-23:]
            ord_time = msc_dict[-1]['ts_ms'] if msc_dict else item['conversation'][0]['ts_ms']

            if 'conv_stage' in sample:
                conv_stage = sample['conv_stage']
            else:
                conv_stage = sample.get("conversation_stage", None)
            enter_es_stage = sample.get('enter_es_stage', None)
            if filter_conv_stage:
                if conv_stage is None or enter_es_stage is None:
                    raise ValueError(f"order_id: {item['info']} msg_idx: {msg_idx} 没有 conv_stage 或 enter_es_stage")

            datetime = tools.format_ts_ms_for_train(ord_time)
            msc_xml = psychic_tool.build_msc_prompt_by_msc_dict(msc_dict)
            user_prompt = es_predict_line_user_prompt.format(
                summary=summary_desc,
                datetime=datetime,
                msc_xml=msc_xml,
            )
            if "predicts" in sample:
                if 'Secondary_label' not in sample['predicts'][0]:
                    predicts = []
                    for i in sample['predicts']:
                        sec_label = i['strategy_label']
                        pri_label = sec_label.split(".", 1)[0]
                        predicts.append(strategy_item(Primary_label=pri_label, Secondary_label=sec_label, Strategy=i['strategy_content']).model_dump())
                else:
                    predicts = [strategy_item(**i).model_dump() for i in sample['predicts']]
            else:
                sec_label = sample['strategy_label']
                pri_label = sec_label.split(".", 1)[0]
                predicts = [strategy_item(Primary_label=pri_label, Secondary_label=sec_label, Strategy=sample['strategy_content']).model_dump()]
            
            sec_label = predicts[0]['Secondary_label']
            if skip_process_strategy and any([i in sec_label for i in process_stage_tags]):
                continue

            # if filter_conv_stage and conv_stage != 1 and sec_label not in process_stage_tags:
            #     type2counter['filter'][f'filter_conv_stage | {sec_label}'] += 1
            #     continue
            # if filter_conv_stage and conv_stage == 1 and enter_es_stage != 2:
            #     type2counter['filter'][f'filter_es_stage | {sec_label}'] += 1
            #     continue
            if filter_conv_stage:
                if sec_label in process_stage_tags and (conv_stage == 1 or enter_es_stage == 2):
                    type2counter['filter'][f'解读阶段 | {sec_label} | 走流程数据'] += 1
                    continue
                if sec_label not in process_stage_tags and (conv_stage == 0 or enter_es_stage < 2):
                    type2counter['filter'][f'走流程阶段 | {sec_label} | 解读数据 '] += 1
                    continue

            if any(i for i in process_stage_tags if i in sec_label):
                pair_id2max_process_msg_idx[item['info']['pair_id']] = msg_idx
            
            if any(len(i['Strategy'].split()) <= 2 for i in predicts):
                continue

            # sample
            # if predicts[0]['Secondary_label'] in ['A2.5'] and random.random() > 0.7:
            #     continue
            # if predicts[0]['Secondary_label'] in ['A2.5', 'A2.2', 'A2.3'] and len(predicts[0]['Strategy'].split()) <= 4:
            #     continue

            for p in predicts[:1]:
                label2lens[p['Secondary_label']].append(len(p['Strategy'].split()))

            type2counter['strategy_lens'][len(predicts)] += 1
            type2counter['first_sec_label'][predicts[0]['Secondary_label']] += 1
            response = "```json\n" + json.dumps(predicts, ensure_ascii=False, indent=4) + "\n```"
            train_data.append(dict(
                conversations=[
                    {'from': 'system', 'value': system_prompt.strip()},
                    {'from': 'user', 'value': user_prompt.strip()},
                    {'from': 'assistant', 'value': response.strip()},
                ],
                pair_id=item['info']['pair_id'],
                msg_idx=msg_idx,
                strategy_label=sec_label,
            ))

    filtered_train_data = []
    ignore_before_reading_tags = ['A4.1', 'A4.2', 'A5.2', 'A6.1'] # 这些策略可以在走流程之前出现
    for item in train_data:
        type2counter['is_process'][item['strategy_label'] in process_stage_tags] += 1
        if item['pair_id'] in pair_id2max_process_msg_idx and item['msg_idx'] <= pair_id2max_process_msg_idx[item['pair_id']] and item['strategy_label'] not in process_stage_tags:
            if item['strategy_label'] not in ignore_before_reading_tags:
                type2counter['filter'][f'filter_reading_ss_before_reading | {item['strategy_label']}'] += 1
                type2counter['before_reading noise'][f'{item['strategy_label']} before reading'] += 1
                continue
        else:
            type2counter['filter']['other'] += 1
        filtered_train_data.append(item)

    train_data = filtered_train_data
    for type, counter in type2counter.items():
        tools.rich_print_counter(counter, title=type, show_top_k=20)

    print_label_count_and_label_lens_display(label2lens)
    input("continue to save data")
    save_path = './release_data/es_predict.sft.v2.4.3.jsonl'
    if os.path.exists(save_path):
        input(f"{save_path} already exists, continue to save?")
    tools.save2jsonl(train_data, save_path)

# 对比不同的es_predict 批量跑的结果, 找出其中的策略diff点人工对比
@script.command()
def diff_vs_predict_model_output():

    # A4.x;A3.1; A5 有和无得对比
    paths = [
        '/data/shi/gen/es_predict_tasks.jsonl.0716.done',
        '/data/shi/gen/es_predict_tasks.jsonl.0716.done.sft_v2',
    ]
    ctx_id2msc_prompt = {}
    ctx_id2old_predict_res = {}
    ctx_id2new_predict_res = {}
    for idx, path in enumerate(paths):
        data = tools.load_jsonl(path)
        label2lens = collections.defaultdict(list)
        for item in data:
            ctx_id = item['info']['pair_id'] + '_' + str(item['sample']['msg_idx'])
            ctx_id2msc_prompt[ctx_id] = item['format_prompt'].split("<latest_conversation>", 1)[1].split("</latest_conversation>")[0]
            target_dict = ctx_id2old_predict_res if idx == 0 else ctx_id2new_predict_res
            target_dict[ctx_id] = item['multi_res']
            for j in item['multi_res']:
                first_s = j[0]
                label2lens[first_s['Secondary_label']].append(len(first_s['Strategy'].split()))
        print_label_count_and_label_lens_display(label2lens)

    need_to_check_tag = ['A4', 'A3.1', 'A5']
    # need_to_check_tag2items = collections.defaultdict(list)
    final_diff_res = []
    for ctx_id, msc_prompt in ctx_id2msc_prompt.items():
        old_predict_res = ctx_id2old_predict_res.get(ctx_id, [])
        new_predict_res = ctx_id2new_predict_res.get(ctx_id, [])
        if not old_predict_res or not new_predict_res:
            continue
        all_tag_in_old = set([i[0]['Secondary_label'] for i in old_predict_res])
        all_tag_in_new = set([i[0]['Secondary_label'] for i in new_predict_res])
        if not all_tag_in_old.intersection(all_tag_in_new):
            final_diff_res.append(
                dict(
                    ctx_id=ctx_id,
                    msc_prompt=msc_prompt,
                    old_predict=old_predict_res,
                    new_predict=new_predict_res,
                    check_type='no_common_tag',
                )
            )
            continue

        for tag in need_to_check_tag:
            in_old = any(tag in i[0]['Secondary_label'] for i in old_predict_res)
            in_new = any(tag in i[0]['Secondary_label'] for i in new_predict_res)
            if in_old != in_new:
                final_diff_res.append(
                    dict(
                        ctx_id=ctx_id,
                        msc_prompt=msc_prompt,
                        in_old=in_old,
                        in_new=in_new,
                        old_predict=old_predict_res,
                        new_predict=new_predict_res,
                        check_type=tag,
                    )
                )
        # old_all_first_label = set([i[0]['Secondary_label'] for i in old_predict_res])
        # new_all_first_label = set([i[0]['Secondary_label'] for i in new_predict_res])
        # counter[f'old predict, sample_strategy euqal = {len(old_all_first_label) == 1}'] += 1
        # counter[f'new predict, sample_strategy euqal = {len(new_all_first_label) == 1}'] += 1

    counter = Counter([i['check_type'] for i in final_diff_res])
    tools.rich_print_counter(counter, title='diff_vs_predict_model_output')
    tools.save2jsonl(final_diff_res, "./tmp/es_predict.sft_v1_diff_v2.jsonl")

@script.command()
@click.option('--debug', default=True)
def build_filter_repeat_strategys_tasks(debug):
    """
    过滤策略中跟上文重复的情况, 要带上回复一起做判断
    """
    path = '/data/shi/gen/es_strategy_reply.v2.full.jsonl.0822.dpo_v2.done.for_predict'
    data = tools.load_jsonl(path, max_size=3000 if debug else None)

    random.shuffle(data)
    tasks = []
    gen_tasks = []
    for item in data:
        msc_prompt = psychic_tool.build_msc_prompt_by_msc_dict(item['msc_dict'][-23:])
        prompt = prompt_template.detect_repeat_strategy_template.format(
            msc_prompt=msc_prompt,
            strategy_desc=item['now_strategy']['Strategy'],
            strategy_code=strategy_code2desc[item['now_strategy']['Secondary_label']],
            candidates="\n".join(["- " + i for i in item['multi_res']]),
        )
        item['prompt'] = prompt

        msc_dict = item['msc_dict']
        stand_msc = [[i['from_user'], i['text'], i['ts_ms']] for i in msc_dict]
        tasks.append(dict(order_id=item['info']['pair_id'] + str(item['sample']['msg_idx']), msc_prompt=prompt, msc_dict=msc_dict, msc=stand_msc))

        # gen
        item['prompt'] = prompt_template.detect_repeat_strategy_user_prompt + item['prompt']
        gen_tasks.append(item)

    # tools.save2jsonl(tasks, "../algforge/data_source/detect_es_repeat_strategys.jsonl")

    save_path = tools.save2jsonl(gen_tasks, "/data/shi/gen/detect_es_repeat_strategys.jsonl")
    gen_config = dict(
        gen_type="dict",
        require_keys=['strategys', 'strategy code and description', 'strategy candidates'],
        model_keywords="openai/gpt-oss-20b",
        system_prompt="",
        generate_config={
            'temperature': 0.7,
        }
    )
    tools.save2json(gen_config, save_path.replace(".jsonl", ".json.config"))
    
@script.command()
def handle_filter_repeat_strategys_tasks_done_for_label():
    """predict 过滤重复，处理一下格式给标注标"""
    path = '/data/shi/gen/detect_es_repeat_strategys.jsonl.done'
    data = tools.load_jsonl(path)
    final_res = []
    data.sort(key=lambda x: str(x['res']['strategys']), reverse=True)
    counter = Counter()
    for item in tqdm(data):
        into_reading_msg_idx = gen_utils.judge_msc_dict_into_reading_msg_idx(item['msc_dict'])
        if not into_reading_msg_idx:
            continue
        if sum([int(i['from_user'] is False) for i in item['msc_dict'][into_reading_msg_idx:]]) < 5:
            continue
        counter[str(item['res']['strategys'])] += 1
        item['res_str'] = json.dumps(item['res'], ensure_ascii=False, indent=2)
        final_res.append(item)

    tools.rich_print_counter(counter, title='strategys')
    tools.save2jsonl(final_res, os.path.join("./tmp/", os.path.basename(path)))

rewrite_strategy_detail = """
origin strategy desc: {strategy}
strategy candidate: {output}
"""

@script.command()
@click.option("--debug", default=True)
def build_rewrite_predict_strategy_more_detail_tasks(debug):
    path = './release_data/es_dpo_data.v2.1.1.jsonl'
    data = tools.load_jsonl(path, max_size=50000 if debug else None)

    counter = Counter()
    tasks = []
    text_sets = set()

    for item in data:
        for sample in item['dpo_samples']:
            strategy = sample['instruction'].split("<response focus>")[1].strip().split("</response focus>")[0].strip()
            text = sample['dpo_pairs'][0]['chosen']
            if text in text_sets:
                continue
            else:
                text_sets.add(text)
            item_prompt=rewrite_strategy_detail.format(
                strategy=strategy,
                output=text,
            )
            tag = sample['sample_reason'].split("|")[-1].strip()
            if tag in ['A5.3', 'A1.4']:
                continue
            if counter[tag] >= 50000:
                continue
            counter[tag] += 1
            prompt = prompt_template.rewrite_strategy_more_detail_template + item_prompt
            tasks.append(dict(prompt=prompt, strategy=strategy, output=text, tag=tag))

    tools.rich_print_counter(counter, title='sample_reason')
    save_path = tools.save2jsonl(tasks, "/data/shi/gen/es_predict.rewrite_strategy_more_detail.jsonl")

    gen_config = dict(
        gen_type="str",
        model_keywords="deepseek-chat",
        system_prompt="",
        generate_config={
            'temperature': 0.7,
        }
    )
    tools.save2json(gen_config, save_path.replace(".jsonl", '.json.config'))

@script.command()
def export_yes_reply_ctx_for_check():
    """导出回复开头是yes的ctx和策略, 看怎么过滤"""
    path = "/data/shi/gen/es_reply_tasks.jsonl.1020.done"
    data = tools.load_jsonl(path)
    counter = Counter()

    label2res = collections.defaultdict(list)

    for item in data:
        if not any([i.lower().strip().startswith("yes") for i in item['multi_res']]):
            continue
        item['ss_desc'] = item['now_strategy']['Secondary_label'] + item['now_strategy']['Strategy']
        tag = item['now_strategy']['Secondary_label']
        if counter[tag] > 200:
            continue
        item['ss1'] = item['multi_res'][0]
        item['ss2'] = item['multi_res'][1]
        counter[tag] += 1
        label2res[tag].append(item)

    tools.rich_print_counter(counter)
    for label, res in label2res.items():
        tools.save2jsonl(res, f"./tmp/es_yes_reply_ctx_for_check.{label}.jsonl")


# 检查线上标注的es订单predict 数据
@script.command()
def format_es_predict_labeled_data():
    """
    226:/tmp/es_online_badcase_collect.jsonl
    226:/tmp/labeled_es_candidates.jsonl 
    # /data3/xiebingqing/data_collection/labeled_es_candidates.jsonl
    """

    # predict 逐项标注的case
    data = tools.load_jsonl("/data3/xiebingqing/data_collection/labeled_es_candidates.jsonl")
    type2counter = collections.defaultdict(Counter)
    filter_data = []
    for i in data:
        if 'prediction_label' not in i or not i['prediction_label']:
            type2counter['error']['not found predict label'] += 1
            continue
        filter_data.append(i)
        i['msc_dict'] = i['conversation']
        test_predicts = []
        label2grades = collections.defaultdict(list)
        for k, v in i['prediction_label'].items():
            label, strategy = k.split(": ")
            type2counter[f'grade _ {v}'][label] += 1
            test_predicts.append(dict(sec_label=label, strategy=strategy, grade=v))
            label2grades[label].append(v)
        i['note'] = []
        for label, grades in label2grades.items():
            if 'n' in grades and len(set(grades)) > 1:
                i['note'].append("策略标签对但是策略描述不对")
                type2counter['error']['sec_label ok but strategy is bad'] += 1
        i['predicts'] = test_predicts

        del_keys = ['conversation', 'candidate_labels', 'predict_info', 'candidates_info', 'prediction_label']
        for k in del_keys:
            del i[k]

    for type, counter in type2counter.items():
        tools.rich_print_counter(counter, title=f'{type}')

    tools.save2jsonl(filter_data, "./data/labeled_es_predict_ctx.jsonl")


@script.command()
def merge_predict_dpo_1_3_data():
    """
    合并predict v1.2 数据
    1. 过滤 A3.1 后置的数据
    2. 合并 rag_part 和 ruq_ctx_part
    """
    paths = [
        "./release_data/es_predict.dpo.v1.2_rag_part.not_ruq.sharegpt.jsonl",
        "./release_data/es_predict.dpo.ruq_rank_v2.dpo.jsonl",
    ]
    data = []
    for p in paths:
        data.extend(tools.load_jsonl(p))

    counter = Counter()
    filter_data = []
    label2lens = collections.defaultdict(list)
    for i in data:
        try:
            chosen_part = i['chosen']['content']
        except:
            import pdb;pdb.set_trace()
            continue
        chosen_item = extract_json_from_response(chosen_part)
        all_labels = [i['Secondary_label'] for i in chosen_item]
        if 'A3.1' in all_labels and all_labels[0] != 'A3.1':
            counter['filter A3.1 not in head'] += 1
            continue
        filter_data.append(i)
        label2lens[all_labels[0]].append(len(chosen_item[0]['Strategy'].split()))
    
    tools.rich_print_counter(counter)
    tools.print_label_count_and_label_lens_display(label2lens)
    input("check")
    tools.save2jsonl(filter_data, "./release_data/es_predict.dpo.v1.3.jsonl")

label2rw_user_prompt = {
    'A3.1': prompt_template.predict_rewrite_A3_1_user_prompt,
    'A2.2': prompt_template.predict_rewrite_A2_x_user_prompt,
    'A2.3': prompt_template.predict_rewrite_A2_x_user_prompt,
}
label2rw_gen_config = {
    'A3.1': prompt_template.predict_rewrite_A3_1_gen_config,
    'A2.2': prompt_template.predict_rewrite_A2_2_gen_config,
    'A2.3': prompt_template.predict_rewrite_A2_3_gen_config,
}

@script.command()
@click.option("--label", default="A3.1")
@click.option("--debug", default=False, is_flag=True)
@click.option("--max_size", default=30000)
def build_rewrite_predict_strategy(label, debug, max_size):
    path = "/data/shi/gen/es_predict_tasks.jsonl.0716.done"

    base_data = tools.load_pkl('/data3/public/data/sft_data.sum.v8.1.with_sum.pkl')
    pair_id2conv = {}
    for i in base_data:
        pair_id2conv[i['info']['pair_id']] = i['conversation']

    tasks = []
    for item in tools.yield_jsonl(path):
        todo_ss = []
        if 'multi_res' not in item:
            continue
        for i in item['multi_res']:
            if i[0]['Secondary_label'] == label:
                todo_ss.append(i[0])
        if not todo_ss:
            continue
        if item['info']['pair_id'] not in pair_id2conv:
            continue
        conv = pair_id2conv[item['info']['pair_id']]
        msc_prompt = psychic_tool.build_msc_prompt_by_msc_dict(conv[:item['sample']['msg_idx']])
        for ss in todo_ss:
            now_predict = {"label": ss['Secondary_label'], "strategy": ss['Strategy']}
            tasks.append(dict(
                info=item['info'],
                sample=item['sample'],
                msc_dict=conv[:item['sample']['msg_idx']],
                now_predict=ss,
                prompt=label2rw_user_prompt[label].format(
                    msc_prompt=msc_prompt,
                    strategy_desc=now_predict,
                ),
            ))
    gen_config = label2rw_gen_config[label]
    random.shuffle(tasks)
    path = tools.save2jsonl(tasks[:max_size], f"/data/shi/gen/es_predict.rewrite_{label}.jsonl")
    tools.save2json(gen_config, path.replace(".jsonl", ".json.config"))
    
def parse_msc_dict_from_msc_prompt(msc_prompt):
    msc_dict = []
    for line in msc_prompt.split("\n"):
        line = line.strip()
        if not line:
            continue
        if line.startswith("User:"):
            msc_dict.append({"from_user": True, "text": line[len("User:"):]})
        elif line.startswith("Advisor:"):
            msc_dict.append({"from_user": False, "text": line[len("Advisor:"):]})
        else:
            raise ValueError(f"invalid line: {line}")
    return msc_dict

@script.command()
def stat_predict_sft_v1_badcase():
    """
    统计predict SFT数据中的badcase占比情况
    1. 顾问连续多句之后出A3.1/A2.5
    2. 非用户提问ctx 出 A3.1/A2.5
    """
    path = './release_data/es_predict.sft.v2.2.fmtv2.jsonl'

    type2lists = collections.defaultdict(list)
    
    
    counter = Counter()
    for item in tools.yield_jsonl(path):
        msc_prompt = item['conversations'][1]['value'].split("<latest_conversation>")[1].split("</latest_conversation>")[0].strip()

        msc_dict = parse_msc_dict_from_msc_prompt(msc_prompt)
        item['msc_dict'] = msc_dict

        predicts = batch_official_script.extract_json_from_response(item['conversations'][2]['value'])
        all_labels = [i['Secondary_label'] for i in predicts]
        # 1. 顾问连续多句之后的 A3.1/A2.5
        advisor_continue_cnt = 0

        for i in msc_dict[::-1]:
            if i['from_user']:
                break
            advisor_continue_cnt += 1

        counter[f'advisor_continue_cnt={advisor_continue_cnt}'] += 1
        if advisor_continue_cnt >= 3 and ('A3.1' in all_labels or 'A2.5' in all_labels):
            type2lists['advisor_continue_speak_beforeA3_1'].append(dict(
                msc_dict=msc_dict,
                predicts=predicts,
            ))
    
    tools.rich_print_counter(counter)
    for k, v in type2lists.items():
        tools.save2jsonl(v, f"./tmp/es_predict.sft_check.{k}.jsonl")

@script.command()
def build_es_predict_dpo_from_stand_format():
    """
    将标准 format 的 process stage predict dpo 转换成 sharegpt dpo 格式
    """
    path = "save/process_stage_predict_dpo.jsonl"
    save_path = "./release_data/es_predict.dpo.v2.1.sharegpt.jsonl"
    source = "es_predict_dpo_process_stage"
    system_prompt = advisor_label_system_prompt_en_for_train_v2.strip()
    pair_id2summaries = gen_utils.load_pair_id2summary()
    log_id_set = set()
    dpo_items = []
    counter = Counter()
    chosen_label_counter = Counter()

    def normalize_strategy_list(strategy_list):
        """标准化策略结构"""
        if not strategy_list:
            return []
        if isinstance(strategy_list, dict):
            strategy_list = [strategy_list]
        formatted = []
        for raw in strategy_list:
            sec_label = raw.get('Secondary_label') or raw.get('strategy_label')
            strategy_desc = raw.get('Strategy') or raw.get('strategy_content')
            if not sec_label or not strategy_desc:
                counter['invalid_strategy_entry'] += 1
                continue
            pri_label = raw.get('Primary_label') or sec_label.split('.', 1)[0]
            formatted.append(dict(
                Primary_label=pri_label,
                Secondary_label=sec_label,
                Strategy=strategy_desc.strip(),
            ))
        return formatted

    chosen_counter = Counter()
    reject_counter = Counter()
    for item in tools.yield_jsonl(path):
        conversation = item.get('conversation') or []
        if not conversation:
            counter['empty_conversation'] += 1
            continue
        pair_id = item.get('info', {}).get('pair_id')
        summaries = item.get('summaries') or pair_id2summaries.get(pair_id, [])

        for sample in item.get('dpo_samples', []):
            msg_idx = sample.get('msg_idx')
            if msg_idx >= len(conversation) or msg_idx < 0:
                counter['msg_idx_out_of_range'] += 1
                continue

            try:
                user_prompt = gen_predict_prompt(conversation, msg_idx, summaries)
            except Exception:
                counter['prompt_error'] += 1
                continue

            dpo_pairs = sample.get('dpo_pairs') or []
            if not dpo_pairs:
                counter['empty_dpo_pairs'] += 1
                continue

            for pair in dpo_pairs:
                chosen_lines = normalize_strategy_list(pair.get('chosen'))
                rejected_lines = normalize_strategy_list(pair.get('rejected'))
                if not chosen_lines or not rejected_lines:
                    counter['empty_pair'] += 1
                    continue
                
                chosen_ss = make_response(chosen_lines)
                reject_ss = make_response(rejected_lines)
                # if chosen_counter[chosen_ss] > 100 or reject_counter[reject_ss] > 200:
                #     counter['too repeat strategy'] += 1
                #     continue
                chosen_counter[chosen_ss] += 1
                reject_counter[reject_ss] += 1

                first_label = chosen_lines[0]['Secondary_label']
                chosen_label_counter[first_label] += 1

                conversations_block = [
                    {"content": system_prompt, "role": "system"},
                    {"content": user_prompt.strip(), "role": "user"},
                ]
                dpo_item = dict(
                    conversations=conversations_block,
                    chosen=dict(content=make_response(chosen_lines), role='assistant'),
                    rejected=dict(content=make_response(rejected_lines), role='assistant'),
                    source=source,
                )
                dpo_item['id'] = tools.compute_md5_hash(
                    str(conversations_block) + str(dpo_item['chosen']) + str(dpo_item['rejected'])
                )
                if dpo_item['id'] in log_id_set:
                    counter['duplicate_id'] += 1
                    continue
                log_id_set.add(dpo_item['id'])
                dpo_items.append(dpo_item)
                counter['ok_pairs'] += 1

    tools.rich_print_counter(counter)
    tools.rich_print_counter(chosen_label_counter, title='chosen label distribution')
    tools.rich_print_counter({tools.compute_md5_hash(k): v for k, v in chosen_counter.items() if v > 10}, title='chosen strategy distribution', show_top_k=10)
    tools.rich_print_counter({tools.compute_md5_hash(k): v for k, v in reject_counter.items() if v > 10}, title='rejected strategy distribution', show_top_k=10)
    tools.save2jsonl(dpo_items, save_path+'.dedup_sample')

@backoff.on_exception(backoff.expo, ValueError, max_tries=3)
def req_conversation_stage(msc_dict):
    url = 'http://192.168.12.228:8701/api/v0/psy_clf/conversation_stage/clf/'
    req = dict(
        history=msc_dict,
        msg_idx=-1
    )
    res = requests.post(url, json=req)
    if res.status_code != 200:
        raise ValueError(f"req_energy_connect_tag failed: {res.text}")
    return res.json()['predict_label']

@script.command()
def export_es_extract_predict_for_algforge():
    base_data = tools.load_pkl('/data3/public/data/sft_data.sum.v8.1.with_sum.pkl')
    pair_id2conv = {}
    for i in base_data:
        pair_id2conv[i['info']['pair_id']] = i['conversation']
    
    algtasks = []
    for i in tqdm(base_data[:1000]):
        into_reading_msg_idx = 0
        for idx in range(8, len(i['conversation'])):
            if req_conversation_stage(i['conversation'][:idx]) == 1:
                into_reading_msg_idx = idx
                break
        msc_dict = i['conversation'][into_reading_msg_idx:into_reading_msg_idx+23]
        # 过滤长时间间隔
        # 过滤私信
        for end_idx, item in enumerate(msc_dict):
            if item['is_easy']:
                continue
            if end_idx != 0 and item['ts_ms'] - msc_dict[end_idx-1]['ts_ms'] > 120 * 1000:
                break

        msc_dict = msc_dict[:end_idx]
        stand_msc=[[i['from_user'], i['text'], i['ts_ms']] for i in msc_dict]
        if len(msc_dict) < 5:
            continue

        algtasks.append(dict(
            msc_prompt=psychic_tool.build_xml_prompt_by_msc_dict(msc_dict, idx_begin=into_reading_msg_idx),
            msc_dict=msc_dict,
            msc=stand_msc,
            order_id=i['info']['pair_id'] + "_" + str(into_reading_msg_idx),
            msg_idx_begin=into_reading_msg_idx,
        ))
        if len(algtasks) >= 1000:
            break
    tools.save2jsonl(algtasks, '../algforge/data_source/extract_predict.jsonl')

@script.command()
def temp_add_reply_result2predict_data():
    # 对predict 结果加一些reply回复，让标注做参考去标A3.1重复回复的问题
    path = "/data/shi/gen/es_predict.rewrite_A3.1.jsonl.done"
    from es_script import gen_es_reply
    data = tools.load_jsonl(path)
    url='http://192.168.12.226:9111/api/v0/es_suggest/'
    for item in tqdm(data):
        if item['res']['if_rep'] is False:
            continue
        predict_lines = [[item['now_predict']]]
        replys = gen_es_reply(url, item['msc_dict'], predict_lines=predict_lines)
        item['reply'] = replys['groups'][0]['replys'][0]['texts'][0]
        tools.append2jsonl(item, './tmp/es_predict_A3.1_for_label.jsonl')
    
@script.command()
def build_repeat_predict_tasks():
    path = "./tmp/es_predict_A3.1_for_label.jsonl"
    tasks = []
    for item in tools.yield_jsonl(path):
        msc_prompt=psychic_tool.build_msc_prompt_by_msc_dict(item['msc_dict'])
        response_prompt='Strategy: ' + item['now_predict']['Strategy'] + "\n" + "Reply: " + item['reply']
        prompt = prompt_template.repeat_strategy_detect_1202.format(
            msc_prompt=msc_prompt,
            response_prompt=response_prompt,
        )
        tasks.append(dict(prompt=prompt, msc_dict=item['msc_dict'], now_predict=item['now_predict'], reply=item['reply']))

    gen_config = {
        "system_prompt": "",
        "require_keys": [],
        "gen_type": "str",
        "generate_config": {
            'reasoning_effort': 'medium',
            "temperature": 0.9,
            "max_tokens": 4096,
        },
        "model_keywords": "doubao-seed-1-6-lite-251015"
    }
    path = tools.save2jsonl(tasks, "/data/shi/gen/detect_es_A3_1_repeat_strategy.jsonl")
    tools.save2json(gen_config, path.replace(".jsonl", '.json.config'))


@script.command()
@click.option("--skip-other", is_flag=True, default=False)
def temp_handle_repeat_reply_foralgforge_label(skip_other):
    """处理一些数据格式, 做algforge的标注"""
    path = "/data/shi/repos/prompt_engine/label_tmp/export_project_622_1127.jsonl"
    tasks = []
    fewshots = []

    counter = Counter()
    for idx, item in enumerate(tools.load_jsonl(path)):
        if skip_other:
            if item['annotation_result'][0] == 'other':
                counter['skip'] += 1
                continue
            if item['annotation_result'][0] == 'is_badcase' and 'annotation_when_tags' not in item:
                pass
            elif item['annotation_result'][0] == 'is_badcase' and item['annotation_when_tags'].get("is_badcase", []) != ['重复回复']:
                counter['skip'] += 1
                continue

        if item['annotation_result'][0] == 'is_badcase' and 'annotation_when_tags' not in item:
            label = True
            cprint("not found when tags")
        else:
            label=item['annotation_result'][0] == 'is_badcase' and item['annotation_when_tags']['is_badcase'][0] == '重复回复'

        counter[label] += 1
        tasks.append(dict(
            global_data_idx=idx,
            msc_prompt=psychic_tool.build_msc_prompt_by_msc_dict(item['msc_dict']),
            response_prompt='Strategy: ' + eval(item['now_predict'])['Strategy'] + "\n" + "Reply: " + item['reply'],
            msc_dict=item['msc_dict'],
            label=label,
        ))
        fewshots.append(
            "\n".join(
                [
                    'Conversation:',
                    psychic_tool.build_xml_prompt_by_msc_dict(item['msc_dict']),
                    'Strategy: ' + eval(item['now_predict'])['Strategy'],
                    'Reply: ' + item['reply'],
                    'Annotation: ' + item['annotation_result'][0] + ' ' + item.get('annotation_when_tags', {}).get('is_badcase', [''])[0],
                ]
            )
        )
    with open('./tmp/es_predict_repeat2clf.fewshot.txt', 'w') as f:
        cprint("save_path: ", './tmp/es_predict_repeat2clf.fewshot.txt')
        f.write("\n---\n".join(fewshots))

    path = "../algforge/data_source/es_predict_repeat2clf.part2.jsonl"
    if skip_other:
        path = path.replace('.jsonl', '.skip_other.jsonl')
    tools.save2jsonl(tasks, path)
    tools.rich_print_counter(counter, title='label distribution')


def cal_texts_repeat_rate(all_texts, dist_thresh=0.9, return_cases=True, max_cases=10):
    """
    优化的文本重复率计算函数
    使用聚类方法替代两两比较，时间复杂度从 O(n²) 降至近似 O(n)

    Args:
        all_texts: 待分析的文本列表
        dist_thresh: 相似度阈值，默认 0.9（越高越严格）
        return_cases: 是否返回重复案例
        max_cases: 最多返回的重复案例数量

    Returns:
        tuple: (counter, duplicate_cases)
            counter: 核心统计指标 {
                'total_texts': 总文本数,
                'unique_groups': 去重后的分组数,
                'duplicate_rate': 重复率（0-1之间）
            }
            duplicate_cases: 重复文本示例列表，按重复数量降序
    """
    if not all_texts:
        return Counter(), []

    # 先排序以提高聚类效率
    sorted_texts = sorted(all_texts, key=lambda x: x.lower())

    # 使用 dist_group 进行高效聚类
    group_dict, dist_dict = deduplicate_text.dist_group(
        sorted_texts,
        text_key=lambda x: x,
        dist_thresh=dist_thresh
    )

    # 核心统计指标
    counter = Counter()
    counter['total_texts'] = len(all_texts)
    counter['unique_groups'] = len(group_dict)
    counter['duplicate_rate'] = round((len(all_texts) - len(group_dict)) / len(all_texts), 4)

    # 收集重复案例
    duplicate_cases = []
    if return_cases:
        # 按组大小降序排序
        sorted_groups = sorted(
            group_dict.items(),
            key=lambda x: len(x[1]),
            reverse=True
        )

        for leader, members in sorted_groups[:max_cases]:
            if len(members) > 1:  # 只记录有重复的组
                case = {
                    'group_size': len(members),
                    'leader': leader,
                    'samples': members[:30],  # 最多展示 30 个样本
                    'avg_similarity': round(sum(dist_dict[leader]) / len(dist_dict[leader]), 4)
                }
                duplicate_cases.append(case)

    return counter, duplicate_cases

@script.command('stat_sft_data')
@click.option("--path", default=None)
@click.option("--eval_path", required=True, prompt='评估数据路径')
def stat_sft_data(path, eval_path):
    path = path or tools.path_choose("./release_data", ['predict.sft'], max_nums=20)

    from datasets import load_dataset, load_from_disk
    # 对于 jsonl 文件，需要指定格式
    if path.endswith('.jsonl'):
        data = load_dataset('json', data_files=path)
    else:
        data = load_dataset(path)

    save_path = os.path.join("./label_tmp/", os.path.basename(path) + '.for_label')
    process_stage_label = ['A1.1', 'A1.2', 'A1.3', 'A6.1', 'A1.5']

    if eval_path:
        eval_data = tools.load_jsonl(eval_path)
    else:
        eval_data = []

    counter = Counter()
    save_data = []
    type2counter = collections.defaultdict(Counter)
    all_label2lens = collections.defaultdict(list)
    first_label2lens = collections.defaultdict(list)

    eval_label2lens = collections.defaultdict(list)
    all_eval_label2lens = collections.defaultdict(list)
    label2train_texts = collections.defaultdict(list)
    label2eval_texts = collections.defaultdict(list)

    cprint("start to collection eval_data")
    for item in eval_data:
        for j in item['multi_res']:
            for idx, ss in enumerate(j):
                if idx == 0:
                    eval_label2lens[ss['Secondary_label']].append(len(ss['Strategy'].split()))
                all_eval_label2lens[ss['Secondary_label']].append(len(ss['Strategy'].split()))
                label2eval_texts[ss['Secondary_label']].append(ss['Strategy'])


    label2first_train_texts = collections.defaultdict(list)
    for i in tools.yield_jsonl(path):

        res = batch_official_script.extract_json_from_response(i['conversations'][-1]['value'])
        for idx, j in enumerate(res):
            if idx == 0:
                label2first_train_texts[j['Secondary_label']].append(j['Strategy'])
            label2train_texts[j['Secondary_label']].append(j['Strategy'])

        if 'strategy_label' not in i:
            i['strategy_label'] = res[0]['Secondary_label']
        is_process = i['strategy_label'] in process_stage_label
        if is_process:
            label = res[0]['Secondary_label'] + '_' + res[0]['Strategy']
        else:
            label = res[0]['Secondary_label']

        for idx, ss in enumerate(res):
            if idx == 0:
                first_label2lens[ss['Secondary_label']].append(len(ss['Strategy'].split()))
            all_label2lens[ss['Secondary_label']].append(len(ss['Strategy'].split()))

        msc_prompt = i['conversations'][1]['value'].split("<latest_conversation>")[1].split("</latest_conversation>")[0].strip()
        if 'This is a new conversation, no summary.' in i['conversations'][1]['value']:
            type2counter['包含Summary']['False'] += 1
        else:
            type2counter['包含Summary']['True'] += 1

        msc_dict = parse_msc_dict_from_msc_prompt(msc_prompt)
        type2counter['否走流程标签'][is_process] += 1
        if len(msc_dict) < 5:
            type2counter[f'msg_idx = {len(msc_dict)} 走流程标签占比'][is_process] += 1

        if msc_dict:
            ctx_end_with_advisor = msc_dict[-1]['from_user'] is False
        else:
            ctx_end_with_advisor = 'EMPTY_MSC'

        type2counter['对话以顾问结尾'][ctx_end_with_advisor] += 1
        type2counter['策略路径长度'][len(res)] += 1

        i['msc_dict'] = msc_dict
        i['strategys'] = res
        i['label'] = label
        if counter[label] < 100 and len(msc_dict) < 5:
            counter[label] += 1
            save_data.append(i)


    reports_dict = {'path': path, 'eval_path': eval_path, 'report': {}}
    report = tools.print_label_count_and_label_lens_display(first_label2lens, '首个策略以及长度分布')
    reports_dict['report']['1. 首个策略以及长度分布'] = report
    all_report = tools.print_label_count_and_label_lens_display(all_label2lens, '所有策略以及长度分布')
    reports_dict['report']['2. 所有策略以及长度分布'] = all_report

    def cal_repeat_report(label2texts):
        label2duplicate_cases = {}
        repeat_info = []
        for label, texts in label2texts.items():
            counter, cases = cal_texts_repeat_rate(texts)
            repeat_info.append([label, counter['total_texts'], counter['duplicate_rate']])
            if cases:
                label2duplicate_cases[f'{label} TRAIN OUTPUT 重复案例'] = cases
        repeat_info.sort(key=lambda x: x[0])
        repeat_report = tools.rich_print_list(repeat_info, columns=['策略类型', '数量', '重复率'], title='3. 训练数据策略重复率')
        return repeat_report, label2duplicate_cases

    def cal_full_repeat_report(label2texts):
        # 完全重复率
        repeat_info = []
        label2repeat_case = collections.defaultdict(list)
        for label, texts in label2texts.items():
            full_texts = Counter(texts)
            repeat_count = sum([v for v in full_texts.values() if v > 1])
            repeat_info.append([label, len(texts), repeat_count / len(texts)])
            label2repeat_case[label] = full_texts.most_common(30)

        repeat_info.sort(key=lambda x: x[0])
        repeat_report = tools.rich_print_list(repeat_info, columns=['策略类型', '数量', '完全重复率'], title='3.1 训练数据策略完全一样的数据占比')
        return repeat_report, label2repeat_case

    train_repeat_report, train_label2duplicate_cases = cal_repeat_report(label2train_texts)
    reports_dict['report']['3. TRAIN 策略重复率'] = train_repeat_report
    full_repeat_report, label2full_repeat_case = cal_full_repeat_report(label2train_texts)
    reports_dict['report']['3.1 TRAIN 策略完全一样的数据占比'] = full_repeat_report
    reports_dict['train_duplicate_cases'] = train_label2duplicate_cases
    reports_dict['train_full_repeat_cases'] = label2full_repeat_case

    first_train_repeat_report, first_train_label2duplicate_cases = cal_repeat_report(label2first_train_texts)
    reports_dict['report']['3.2 TRAIN 首个策略重复率'] = first_train_repeat_report
    reports_dict['first_train_duplicate_cases'] = first_train_label2duplicate_cases
    first_train_full_repeat_report, first_train_label2full_repeat_case = cal_full_repeat_report(label2first_train_texts)
    reports_dict['report']['3.2 TRAIN 首个策略完全一样的数据占比'] = first_train_full_repeat_report
    reports_dict['first_train_full_repeat_cases'] = first_train_label2full_repeat_case



    if eval_path:
        eval_repeat_report, eval_label2duplicate_cases = cal_repeat_report(label2eval_texts)
        reports_dict['report']['4. EVAL 策略重复率'] = eval_repeat_report
        reports_dict['eval_duplicate_cases'] = eval_label2duplicate_cases

    for k, v_counter in type2counter.items():
        reports_dict['report']["4. " + k] = tools.rich_print_counter(v_counter, title=k)

    if eval_path:
        report = tools.print_label_count_and_label_lens_display(eval_label2lens, '评估数据首个策略以及长度分布')
        reports_dict['report']['5. 评估数据首个策略以及长度分布'] = report
        report = tools.print_label_count_and_label_lens_display(all_eval_label2lens, '评估数据所有策略以及长度分布')
        reports_dict['report']['5. 评估数据所有策略以及长度分布'] = report

    # tools.save2jsonl(save_data, save_path)
    # cprint("save_path: ", save_path)
    report_path = os.path.join("./data/reports/", os.path.basename(path) + '.reports.json')
    tools.save2json(reports_dict, report_path)


@script.command()
def export_repeat_strategy_label_data_for_fewshot():
    """导出重复回复标注的数据用来做fewshot"""
    pass

@script.command()
@click.option("--path", required=True)
def dedup_train_data(path):
    dedup_data = []
    label2train_texts = collections.defaultdict(list)

    data = tools.load_jsonl(path)
    for i in data:
        res = batch_official_script.extract_json_from_response(i['conversations'][-1]['value'])
        j = res[0]
        label2train_texts[j['Secondary_label']].append(j['Strategy'])
        i['label'] = j['Secondary_label']
        i['first_text'] = j['Strategy']

    process_stage_label = ['A1.1', 'A1.2', 'A1.3', 'A6.1', 'A1.5']
    type2dedup_texts = collections.defaultdict(list)
    for label, texts in label2train_texts.items():
        if label in process_stage_label:
            cprint(f"skip {label}")
            continue
        dedup_texts = deduplicate_text.deduplicate_texts(texts, dist_thresh=0.85)
        cprint(f"label: {label}, before dedup: {len(texts)}, after dedup: {len(dedup_texts)}")
        type2dedup_texts[label] = set(dedup_texts)
    
    for i in data:
        if i['label'] in process_stage_label:
            dedup_data.append(i)
            continue
        if i['first_text'] in type2dedup_texts[i['label']]:
            dedup_data.append(i)
    
    for i in dedup_data:
        del i['label']
        del i['first_text']

    tools.save2jsonl(dedup_data, "./release_data/es_predict.sft.v2.3.2.jsonl")


def parse_msc_dict_from_msc_xml_prompt(prompt):
    msc_dict = []
    for i in prompt.split("\n"):
        if 'role=' not in i:
            continue
        from_user = 'role="User' in i
        text = i.split('">', 1)[-1].split("</message", 1)[0]
        msc_dict.append(dict(from_user=from_user, text=text, ts_ms=0))
    return msc_dict

def find_extract_msg_begin(msc_dict, extract_msg, debug=False):
    def handle_text(text):
        text = text.replace("\n", " ")
        text = text.strip()
        return text
    for i in range(len(msc_dict)):
        all_match = True
        for j in range(len(extract_msg)):
            if i+j >= len(msc_dict):
                all_match = False
                break
            if msc_dict[i+j]['from_user'] != extract_msg[j]['from_user']:
                all_match = False
                break
            if handle_text(msc_dict[i+j]['text']) != handle_text(extract_msg[j]['text']):
                if debug:
                    a=handle_text(msc_dict[i+j]['text'])
                    b=handle_text(extract_msg[j]['text'])
                    cprint(f'|{a}|\n|{b}|')
                    # import pdb;pdb.set_trace()
                all_match = False
                break
        if j != 0 and debug:
            cprint(f"from j not match: {j}")
            cprint(f"msc_dict: {msc_dict[i:i+j+1]}")
            cprint(f"extract_msg: {extract_msg[:j+1]}")
            cprint("-"*10)
            cprint(f"text: {msc_dict[i+j]['text']}")
        if all_match:
            return i
    return -1

def check_res(msc_dict, res) -> str:
    # 检查 res 合法性，返回错误信息
    cnt = 0
    for i in res:
        if not isinstance(i['msg_idx_begin'], int) or not isinstance(i['msg_idx_end'], int):
            return 'msg_idx_begin or msg_idx_end is not int'
        for j in range(i['msg_idx_begin'], i['msg_idx_end']+1):
            if j >= len(msc_dict):
                return 'index out of range'
            if msc_dict[j]['from_user']:
                cnt += 1
                # return f'idx: {j} role is not advisor'
    if cnt:
        return f'role is not advisor: {cnt}'
    return None

@script.command()
@click.option("--debug", is_flag=True, default=False)
def parse_v2_4_raw_output(debug):
    """v2_4 数据蒸馏模型跑出来的结果， 解析成predict_sample 跟xbq的去diff check"""
    path = './data/sft_strategy_extract_task.fix.1202.jsonl.done.all'
    data = tools.load_jsonl(path, max_size=50000 if debug else None)

    sft_data = tools.load_jsonl('/data3/public/data/sft_data.sum.v8.1.jsonl.with_sum', max_size=10000 if debug else None)
    info2conv = {}
    for i in sft_data:
        info2conv[str(i['info'])] = i['conversation']

    def merge_res2predicts(item_res, msc_from_prompt, msg_idx_offset):
        predicts = []
        prev = None
        for i in item_res:
            sft_msgs=[msc_from_prompt[j] for j in range(i['msg_idx_begin'], i['msg_idx_end'] +1)]
            # 可能会有跨用户消息合并顾问策略的情况
            sft_msgs=[j['text'] for j in sft_msgs if not j['from_user']]
            predict = dict(
                strategy_label=i['Secondary_label'],
                strategy_content=i['Strategy'],
                reply_candidates=[" ".join(sft_msgs)],
                sft_msgs=sft_msgs,
                msg_idx_interval=[msg_idx_offset+i['msg_idx_begin'], msg_idx_offset+i['msg_idx_end']]
            )
            if not predicts:
                predicts.append([predict])
                prev = i
                continue
            if prev['msg_idx_end'] +1 == i['msg_idx_begin']:
                predicts[-1].append(predict)
            else:
                predicts.append([predict])
            prev = i
        return predicts

    info2samples = collections.defaultdict(list)
    counter = Counter()
    for item in tqdm(data):
        if str(item['info']) not in info2conv:
            counter['not found info'] += 1
            continue
        msc_from_prompt = parse_msc_dict_from_msc_xml_prompt(item['prompt'])
        err_msg = check_res(msc_from_prompt, item['res'])
        if err_msg:
            counter[f'check res err | {err_msg}'] += 1
            continue

        conv = info2conv[str(item['info'])]
        extract_slice_begin = find_extract_msg_begin(conv, msc_from_prompt)
        char = '=' if extract_slice_begin == -1 else '!='
        if extract_slice_begin == -1:
            continue
        counter[f'extract_slice_begin {char} -1'] += 1
        predict_samples = []
        merged_predicts = merge_res2predicts(item['res'], msc_from_prompt, msg_idx_offset=extract_slice_begin)
        for j in merged_predicts:
            predict_samples.append(dict(
                msg_idx=j[0]['msg_idx_interval'][0],
                origin_text=conv[j[0]['msg_idx_interval'][0]]['text'],
                predicts=j,
            ))

        # 跳过空的 predict_samples
        if not predict_samples:
            counter['empty predict_samples'] += 1
            continue
        for sample in predict_samples:
            assert sample['origin_text'] == conv[sample['msg_idx']]['text'], f"{sample['origin_text']} != {conv[sample['msg_idx']]['text']}"

        item_msg_begin = predict_samples[0]['msg_idx']
        item_msg_end = item_msg_begin + len(msc_from_prompt)
        info2samples[str(item['info'])].extend(predict_samples)

    # 去重处理：同一个 msg_idx 可能因为不同切片而出现多次
    dedup_counter = Counter()
    for pair_id, samples in info2samples.items():
        # 按 msg_idx 分组
        msg_idx2samples = collections.defaultdict(list)
        for sample in samples:
            msg_idx2samples[sample['msg_idx']].append(sample)

        # 对每个 msg_idx，选择策略数量最多的那个
        dedup_samples = []
        for msg_idx in sorted(msg_idx2samples.keys()):
            sample_list = msg_idx2samples[msg_idx]
            if len(sample_list) == 1:
                dedup_samples.append(sample_list[0])
            else:
                dedup_counter[f'重复的 msg_idx (选择了{len(sample_list)}个中的1个)'] += 1
                # 选择 predicts 数量最多的
                best_sample = max(sample_list, key=lambda x: len(x['predicts']))
                dedup_samples.append(best_sample)

                # 记录去重信息
                for idx, s in enumerate(sample_list):
                    if s == best_sample:
                        dedup_counter['保留的样本（策略数最多）'] += 1
                    else:
                        dedup_counter['丢弃的样本'] += 1

        info2samples[pair_id] = dedup_samples

    final_res = []
    for i in sft_data:
        if str(i['info']) not in info2samples:
            continue
        samples = info2samples[str(i['info'])]
        i['predict_samples'] = samples
        if 'sft_samples' in i:
            del i['sft_samples']
        final_res.append(i)

    tools.rich_print_counter(counter)
    cprint("\n去重统计:", "yellow")
    tools.rich_print_counter(dedup_counter)
    final_res.sort(key=lambda x: str(x['info']))
    tools.save2jsonl(final_res, './tmp/parse_predict_v2_4_sft.jsonl')

@script.command("check_advisor_continue_strategy")
@click.option("--debug", is_flag=True, default=False)
def check_advisor_continue_strategy(debug):
    """
    顾问在连续多条消息中发送的是同一个策略的消息, 看要不要根据时间信息进行拆分。
    """
    path = './tmp/parse_predict_v2_4_sft.jsonl'
    data = tools.yield_jsonl(path, max_size=50000 if debug else None)
    counter = Counter()
    need_to_check_samples = []
    for item in data:
        for sample in item['predict_samples']:
            for predict in sample['predicts']:
                msg_d_cnt = predict['msg_idx_interval'][1] - predict['msg_idx_interval'][0] + 1
                # counter[msg_d_cnt] += 1
                duration = item['conversation'][predict['msg_idx_interval'][1]]['ts_ms'] - item['conversation'][predict['msg_idx_interval'][0]]['ts_ms']
                duration_s = duration/1000
                if msg_d_cnt >= 3 and len(predict['reply_candidates'][0].split()) > 20 and duration_s > 20:
                    counter['duration_s > 20, msg_d_cnt >= 3'] += 1
                    need_to_check_samples.append(dict(
                        info=item['info'],
                        msc_dict=item['conversation'],
                        msg_idx=sample['msg_idx'],
                        predict=predict,
                    ))
                else:
                    counter['else'] += 1

    tools.rich_print_counter(counter, show_top_k=10)
    tools.save2jsonl(need_to_check_samples[:1000], './tmp/parse_predict_v2_4_sft.need_to_check.jsonl')

@script.command("check_min_appear_words")
@click.option("--debug", is_flag=True, default=False)
def check_min_appear_words(debug):
    """
    检查策略中出现单词频率非常低的case
    """
    import spacy
    path = './tmp/parse_predict_v2_4_sft.jsonl'
    # path = 'predict_data_v2_4/es_predict_sftv3.with_sum.jsonl.fix_msg_idx.1205.clf_done'
    data = tools.load_jsonl(path, max_size=50000 if debug else None)

    counter = Counter()

    def extract_word_in_ss(ss):
        '''
        从字符串中提取单词
        '''
        words = ss.split()
        res_words = []
        for word in words:
            if word.isdigit():
                continue
            word = word.strip("., )()';").lower()
            if "'s" in word:
                word = word.replace("'s", "")
            split_char = ['/', '-']
            added = False
            for c in split_char:
                if c in word:
                    res_words.extend(word.split(c))
                    break
        return res_words

    nlp = spacy.load('en_core_web_sm')
    for i in tqdm(data):
        for s in i['predict_samples']:
            for p in s['predicts']:
                strategy = p['strategy_content']
                words = extract_word_in_ss(strategy)
                for j in words:
                    counter[j] += 1
    
    threshold = 1000
    res = []
    for i in tqdm(data):
        for s in i['predict_samples']:
            for p in s['predicts']:
                words = extract_word_in_ss(p['strategy_content'])
                need_to_check_words = [w for w in words if counter[w] <= threshold]
                if not need_to_check_words:
                    continue
                for word in need_to_check_words:
                    word_type = nlp('mubarak')[0].pos_
                    if word not in p['reply_candidates'][0]:
                        res.append(dict(
                            strategy=p["strategy_content"],
                            word=word,
                            word_type=word_type,
                            word_cnt=counter[word],
                            msgs=p["reply_candidates"][0],
                        ))

    res.sort(key=lambda x: x['word_cnt'], reverse=False)
    tools.save2jsonl(res, './tmp/parse_predict_v2_4_sft.min_appear_words.jsonl')

@script.command("check_predict_v2_4_by_self_and_xbq")
def cross_check_predict_v2_4():
    paths = [
        './tmp/parse_predict_v2_4_sft.jsonl',
        './tmp/badcase_cleaned.jsonl.1210.final_format.1210'
    ]
    pair_id2msg_idx2items = collections.defaultdict(lambda : collections.defaultdict(list))

    data1 = tools.load_jsonl(paths[0])
    data2 = tools.load_jsonl(paths[1])

    for path, data in zip(paths, [data1, data2]):
        path_name = os.path.basename(path)
        for item in data:
            pair_id = str(item['info'])
            for sample in item['predict_samples']:
                sample['source'] = path_name
                pair_id2msg_idx2items[pair_id][sample['msg_idx']].append(sample)

    def sample_equal(sample1, sample2):
        if sample1['origin_text'] != sample2['origin_text']:
            return 'origin_text not match'
        
        keys = ['strategy_label', 'strategy_content']
        for p1, p2 in zip(sample1['predicts'], sample2['predicts']):
            for k in keys:
                if p1[k] != p2[k]:
                    return f'{k} not match'
        return None

    type2counter = collections.defaultdict(Counter)
    pair2samples = collections.defaultdict(list) # 只取xbq过滤之后的sample并且出现了我自己数据中的
    for pair_id, msg_idx2items in pair_id2msg_idx2items.items():
        for msg_idx, items in msg_idx2items.items():
            if len(items) == 1:
                source = items[0]['source']
                type2counter['source'][f'only contain : {source}'] += 1
                continue
            if len(items) > 2:
                all_source = ",".join([item['source'] for item in items])
                type2counter['source'][f'contain more than 2 : {all_source}'] += 1
                continue
            err_msg = sample_equal(items[0], items[1])
            if err_msg:
                type2counter['sample'][err_msg] += 1
            else:
                type2counter['sample']['equal'] += 1
                pair2samples[pair_id].append(items[0])

    for s, counter in type2counter.items():
        tools.rich_print_counter(counter, show_top_k=10)

    final_res = []
    counter = Counter()
    for item in data1:
        if str(item['info']) not in pair2samples:
            counter["skip"] += 1
            continue
        origin_sample_cnt = len(item['predict_samples'])
        new_sample_cnt = len(pair2samples[str(item['info'])])
        counter[f"{origin_sample_cnt} -> {new_sample_cnt}"] += 1
        item['predict_samples'] = pair2samples[str(item['info'])]
        final_res.append(item)

    tools.rich_print_counter(counter, show_top_k=10)
    tools.save2jsonl(final_res, './tmp/es_predict_v24.cross_check.for_reply.jsonl')


if __name__ == "__main__":
    script()