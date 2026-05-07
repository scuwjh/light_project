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

import difflib
from numpy.ma import count
import requests
from tqdm import tqdm, trange
from pydantic import BaseModel, model_validator

import hanzidentifier
from llm_filter_func import filter_es_reply_badcase
from pytools.tools import cprint, console
from pytools import tools, psychic_tool, gen_utils, corpus_utils
from pytools.deduplicate_text import levenshtein_dist_rate
from pytools.gen_utils import format_ts_ms_for_train, get_summary_desc
from pytools.cli import script, make_sync, with_rich_exception

import template.ctx_label as prompt_template
from template.ctx_label import advisor_label_system_prompt_en_for_train, user_prompt_template_en_for_extract_train, elo_system_prompt_0528
from template.ctx_label import emotion_support_strategy_predict_prompt, advisor_label_system_prompt_en_for_train
from template.ctx_label import es_predict_line_user_prompt, es_gen_reply_system_prompt, es_gen_reply_user_prompt, label2instruct_definition, es_pvp_user_prompt, es_label2words_interval, start_with_template, es_list_pvp_user_prompt, pvp_rank_system_prompt_0718, es_gen_reply_system_prompt_v2, pvp_rank_system_prompt_0718_shortened, strategy_instruct_format
from template.ctx_label import es_list_pvp_user_prompt_v2

random.seed(42)

default_style_desc_dict = {
    'Personality Traits': 'Nurturing, empathetic, and consistently reassuring with a positive outlook.',
    'Language Style': 'Informal, highly affectionate, and repetitive. Uses consistent comforting phrases and terms of endearment, mixed with procedural questions.',
    'Response Content' : 'Provides direct, often positive predictions and simplified advice focused on patience and mindset. Integrates mystical terms, but lacks deep analytical reasoning.',
    'Overall Atmosphere': 'Warm, highly supportive, and consistently hopeful, fostering comfort and reassurance.',
}

def load_instruct_rw_data(stat=True):
    import hanzidentifier
    rewrite_instruct_path = "./gen_save/es_predict.rewrite_strategy_more_detail.jsonl.done"
    rw_data = tools.load_jsonl(rewrite_instruct_path)
    all_lens = []
    text_inst2new_inst = {}
    counter = Counter()

    for item in rw_data:
        i = item['res']
        if hanzidentifier.has_chinese(i):
            counter['filter chinese'] += 1
            continue
        if "*" in i:
            counter['filter *'] += 1
            continue
        if len(i.split()) > 15:
            counter['filter len > 15'] += 1
            continue
        counter['ok'] += 1
        all_lens.append(len(i.split()))
        text_inst2new_inst[item['output']+item['strategy']] = i.strip('.')
    if stat:
        tools.rich_print_counter(counter)
        tools.display_distribution(all_lens)
    return text_inst2new_inst

class style_desc_schema(BaseModel):
    Personality_Traits: str
    Language_Style: str
    Response_Content: str
    Overall_Atmosphere: str

class info_schema(BaseModel):
    pair_id: str
    user_id: str
    star_id: str
    unique_id: str
    advisor_name: str
    style_code: str
    is_built_conversation: bool
    style_desc: dict

    @model_validator(mode='before')
    def check_ts_ms(cls, values):
        require_keys = ['Personality Traits', 'Language Style', 'Response Content', 'Overall Atmosphere']
        if any([k not in values['style_desc'] for k in require_keys]):
            raise ValueError(f"style_desc 必须包含 {require_keys}")
        return values

class conv_schema(BaseModel):
    from_user: bool
    text: str
    ts_ms: int
    is_easy: bool
    is_fold: bool
    is_del: bool

@script.command()
def stat_instuct_rw_data():
    """
    统计详细改写的催单指令
    """
    load_instruct_rw_data()

@script.command()
@click.option("--add_len_instruct", default=True)
def build_dpo2sft_data(add_len_instruct):
    """
    dpo v2.1.1 to sft
    1. 用原始的部分数据
    2. 引入指令细化改写的数据 / 引入长度分布带来的短语句和长句指令
    3. 催单数据不要: xbq重新给, 这里面的催单数据质量有问题
    """
    path = "./release_data/es_dpo_data.v2.1.1.jsonl"
    skip_tag = ['A5.3']
    text_inst2new_inst = {}
    text_inst2new_inst = load_instruct_rw_data(stat=False)

    data = tools.load_jsonl(path)
    label2lens = collections.defaultdict(list)
    counter = Counter()
    for item in data:
        instruct_samples = []
        text_sets = set()
        for sample in item['dpo_samples']:
            inst = sample['instruction'].split("<response focus>")[1].strip().split("</response focus>")[0].strip()
            tag = sample["sample_reason"].split("|")[-1].strip()
            if tag in skip_tag:
                continue

            all_sentencs = sorted(list(set([i['chosen'] for i in sample['dpo_pairs']])))
            all_ss_lens = [len(i.split()) for i in all_sentencs]
            if len(all_sentencs) > 2 and max(all_ss_lens) - min(all_ss_lens) > 10 and add_len_instruct:
                counter['add length instruct'] += 1
                brief_sentence = all_sentencs[0]
                detail_sentence = all_sentencs[1]
                instruct_samples.extend([
                    dict(
                        msg_idx=sample['msg_idx'],
                        origin_text=sample['origin_text'],
                        rw_text=brief_sentence,
                        instruction= strategy_instruct_format.format(
                            strategy_definition=label2instruct_definition[tag],
                            strategy_direction="Briefly " + inst.lower(),
                        ).strip(),
                        sample_reason=f'briefly instruct - {sample["sample_reason"].split("|")[-1].strip()}'
                    ),
                    dict(
                        msg_idx=sample['msg_idx'],
                        origin_text=sample['origin_text'],
                        rw_text=detail_sentence,
                        instruction= strategy_instruct_format.format(
                            strategy_definition=label2instruct_definition[tag],
                            strategy_direction="Comprehensively " + inst.lower(),
                        ).strip(),
                        sample_reason=f'Comprehensively - {sample["sample_reason"].split("|")[-1].strip()}'
                    )
                    ]
                )

            for pair in sample['dpo_pairs']:
                if pair['chosen'] in text_sets:
                    continue
                text_sets.add(pair['chosen'])
                if pair['chosen']+inst in text_inst2new_inst:
                    rw_inst_desc = strategy_instruct_format.format(
                        strategy_definition=label2instruct_definition[tag],
                        strategy_direction=text_inst2new_inst[pair['chosen']+inst],
                    ).strip()
                    instruct_samples.append(dict(
                        msg_idx=sample['msg_idx'],
                        origin_text=sample['origin_text'],
                        rw_text=pair['chosen'],
                        instruction=rw_inst_desc,
                        sample_reason=f'rw instruct - {sample["sample_reason"].split("|")[-1].strip()}'
                    ))

                instruct_samples.append(dict(
                    msg_idx=sample['msg_idx'],
                    origin_text=sample['origin_text'],
                    rw_text=pair['chosen'],
                    instruction=sample['instruction'],
                    sample_reason=f'dpo v2.1.1 to sft - {sample["sample_reason"].split("|")[-1].strip()}'
                ))
        item['instruct_samples'] = instruct_samples
        del item['dpo_samples']
        for i in instruct_samples:
            label = i['sample_reason'].split('-')[-1].strip()
            label2lens[label].append(len(i['rw_text'].split()))

    tools.rich_print_counter(counter)
    tools.print_label_count_and_label_lens_display(label2lens)
    if add_len_instruct:
        tools.save2jsonl(data, "./es_data/es_reply_sft_v3/es_sft_data.from_dpo_v2.1.1.jsonl")
    else:
        tools.save2jsonl(data, "./es_data/es_reply_sft_v3_1/es_sft_data.from_dpo_v2.1.1.not_add_len_instruct.jsonl")

@script.command()
def extract_special_data_from_sft_v1():
    """
    从 v1 数据中把部分分布较少的指令数据抽取出来
    """
    target_tags = [
        'A5.1', 'A5.2', 'A2.4', 'A1.4', 'A4.2'
    ]
    path = "./release_data/strategy_sft.v1.1.jsonl"
    data = tools.load_jsonl(path)
    final_data = []
    counter = Counter()
    for item in data:
        instructs = []
        for sample in item['instruct_samples']:
            tag = sample['sample_reason'].split('-')[-1].strip()
            if tag in target_tags:
                instructs.append(sample)
        item['instruct_samples'] = instructs
        if item['instruct_samples']:
            final_data.append(item)
        for i in item['instruct_samples']:
            label = i['sample_reason'].split('-')[-1].strip()
            counter[label] += 1
    tools.rich_print_counter(counter)
    tools.save2jsonl(final_data, "./es_reply_sft_v3/es_sft_data.from_sft_v1.special.jsonl")

@script.command()
def extract_info_from_sft_v8():
    """
    从sft v8中按照star_id 提取info
    """
    data = tools.load_pkl("/data3/public/data/sft_data.sum.v8.1.with_sum.pkl")
    star_id2info = {}
    for item in data:
        star_id = item['info']['star_id']
        info = item['info']
        del_keys = ['pair_id', 'unique_id', 'user_id']
        for k in del_keys:
            del info[k]
        if star_id in star_id2info:
            if star_id2info[star_id] != info:
                cprint(star_id, info, star_id2info[star_id])
                import pdb;pdb.set_trace()
        star_id2info[star_id] = info

    tools.save2json(star_id2info, "./data/star_id2info.json")

def check_conversation(conv1, conv2):
    if len(conv1) != len(conv2):
        min_lens = min(len(conv1), len(conv2))
        conv1 = conv1[:min_lens]
        conv2 = conv2[:min_lens]
    for i, j in zip(conv1, conv2):
        if i['from_user'] != j['from_user'] or i['text'] != j['text']:
            return False
    return True

@script.command()
@click.option("--debug", default=True)
def build_es_reply_sft_v3_data(debug):
    paths = [
        "./es_reply_sft_v3/es_sft_data.from_dpo_v2.1.1.jsonl",
        './es_reply_sft_v3/detail_description_reply_sft.jsonl',
        './es_reply_sft_v3/process_stage_reply_sft.jsonl',
        './es_reply_sft_v3/user_mind_interpret_reply_sft.jsonl',
        "./es_reply_sft_v3/es_reply_sftv3.finetune.a5.3.1106",
        './es_reply_sft_v3/es_sft_data.from_sft_v1.special.jsonl',
    ]
    data = []
    for path in paths:
        data.extend(tools.load_jsonl(path, max_size=5000 if debug else None))

    star_id2info = tools.load_json("./data/star_id2info.json")
    star_id2name = tools.load_json("../light-data/data/star_id2name.json")
    sft_data = tools.load_pkl("/data3/public/data/sft_data.sum.v8.1.with_sum.pkl")
    pair_id2summaries = {item['info']['pair_id']: item['summaries'] for item in sft_data}
    pair_id2conv = {item['info']['pair_id']: item['conversation'] for item in sft_data}

    label2lens = collections.defaultdict(list)
    counter = Counter()
    not_found_star_ids = []

    for item in tqdm(data):
        for i in item['conversation']:
            if 'is_easy' not in i:
                i['is_easy'] = False
            if 'is_fold' not in i:
                i['is_fold'] = False
            if 'is_del' not in i:
                i['is_del'] = False

        star_id = item['info']['star_id']
        if star_id not in star_id2info:
            updated_info = dict(
                advisor_name = star_id2name[star_id],
                style_code='000',
                is_built_conversation=False,
                style_desc=default_style_desc_dict,
            )
            item['info'].update(updated_info)
        else:
            item['info'].update(star_id2info[star_id])

        instruct_samples = []
        for sample in item['instruct_samples']:
            is_badcase = False
            text = sample['rw_text']
            sample['instruction'] = sample['instruction'].strip()
            tag = sample['sample_reason'].split('-')[-1].strip()
            if sample['msg_idx'] == len(item['conversation']):
                sample['origin_text'] = None
            else:
                if sample['origin_text'] != item['conversation'][sample['msg_idx']]['text']:
                    sample['origin_text'] = item['conversation'][sample['msg_idx']]['text']
            is_badcase = corpus_utils.filter_yes_begin_sentence(item['conversation'][:sample['msg_idx']], tag, text)
            if is_badcase:
                counter['filter yes begin sentence'] += 1
                continue
            is_badcase, reason = corpus_utils.filter_es_badcase_factory(text)
            if is_badcase:
                if reason == 'add time/credit' and tag == 'A5.3':
                    pass
                else:
                    counter[reason] += 1
                    continue
            is_badcase = corpus_utils.filter_repeat_es_reply_badcase(item['conversation'][:sample['msg_idx']], text)
            if is_badcase:
                counter['repeat sentence'] += 1
                continue
            counter['not badcase'] += 1
            instruct_samples.append(sample)
        item['instruct_samples'] = instruct_samples

        if 'summaries' not in item:
            item['summaries'] = []

        item['summaries'] = item['summaries'] or pair_id2summaries.get(item['info']['pair_id'], [])
        if not item['summaries']:
            item['instruct_samples'] = [i for i in item['instruct_samples'] if i['msg_idx'] <= 23]

        all_msg_idxs = [sample['msg_idx'] for sample in item['instruct_samples']]
        if not item['summaries'] and any([i>24 for i in all_msg_idxs]):
            logging.error(f"msg_idx > 24 but summaries is empty: {all_msg_idxs}")

    for item in data:
        for sample in item['instruct_samples']:
            tag = sample['sample_reason'].split('-')[-1].strip()
            label2lens[tag].append(len(sample['rw_text'].split()))

    tools.print_label_count_and_label_lens_display(label2lens)
    tools.rich_print_counter(counter)
    tools.save2json(not_found_star_ids, "/tmp/not_found_star_ids.json")
    tools.save2jsonl(data, "./release_data/es_sft_data.v3.jsonl")

def test_dataset_compatibility(path, output_problem_file="/tmp/problem_items.jsonl"):
    """
    测试jsonl文件是否能转换为HuggingFace dataset格式
    使用二分查找精确定位有问题的数据行

    Args:
        path: jsonl文件路径
        output_problem_file: 输出问题数据的文件路径

    Returns:
        dict: 包含测试结果和问题数据索引的字典
    """
    from datasets import load_dataset
    import tempfile
    import os

    logging.info(f"开始测试 {path} 的 dataset 兼容性...")

    # 加载所有数据
    all_data = list(tools.yield_jsonl(path))
    total = len(all_data)
    logging.info(f"总共 {total} 条数据")

    def test_batch(data_batch, start_idx=0):
        """测试一批数据是否能转换为dataset"""
        if not data_batch:
            return True, None

        with tempfile.NamedTemporaryFile(mode='w', suffix='.jsonl', delete=False, encoding='utf-8') as f:
            for item in data_batch:
                f.write(json.dumps(item, ensure_ascii=False) + '\n')
            temp_path = f.name

        try:
            _ = load_dataset('json', data_files=temp_path)
            os.unlink(temp_path)
            return True, None
        except Exception as e:
            os.unlink(temp_path)
            return False, str(e)

    # 首先测试整个数据集
    logging.info("测试整个数据集...")
    success, error = test_batch(all_data)
    if success:
        logging.info("✓ 整个数据集可以正常转换为dataset格式")
        return {
            'success': True,
            'total': total,
            'problem_indices': []
        }

    logging.error(f"✗ 整个数据集转换失败: {error}")
    logging.info("开始二分查找定位问题数据...")

    # 二分查找所有有问题的数据
    problem_indices = []

    def binary_search_problems(start, end):
        """递归二分查找问题数据"""
        if start >= end:
            return

        # 测试这个范围
        success, error = test_batch(all_data[start:end], start)

        if success:
            # 这个范围没问题
            return

        if end - start == 1:
            # 找到单个问题数据
            problem_indices.append(start)
            logging.error(f"✗ 发现问题数据: 索引 {start}")
            return

        # 分成两半继续查找
        mid = (start + end) // 2
        logging.info(f"  测试范围 [{start}, {mid}) ...")
        binary_search_problems(start, mid)
        logging.info(f"  测试范围 [{mid}, {end}) ...")
        binary_search_problems(mid, end)

    # 执行二分查找
    binary_search_problems(0, total)

    if problem_indices:
        logging.error(f"\n{'='*60}")
        logging.error(f"共发现 {len(problem_indices)} 条问题数据")
        logging.error(f"{'='*60}")

        # 保存问题数据到文件
        problem_items = []
        for idx in problem_indices[:20]:  # 最多显示前20条
            item = all_data[idx]
            problem_items.append({
                'index': idx,
                'pair_id': item.get('info', {}).get('pair_id', 'N/A'),
                'data': item
            })

            logging.error(f"\n问题数据 #{idx}:")
            logging.error(f"  pair_id: {item.get('info', {}).get('pair_id', 'N/A')}")

            # 尝试显示可能的问题字段
            conv_count = len(item.get('conversation', []))
            instruct_count = len(item.get('instruct_samples', []))
            logging.error(f"  conversation长度: {conv_count}")
            logging.error(f"  instruct_samples长度: {instruct_count}")

            # 检查conversation中的ts_ms
            if item.get('conversation'):
                first_ts = item['conversation'][0].get('ts_ms')
                logging.error(f"  第一个conversation的ts_ms: {first_ts} (类型: {type(first_ts).__name__})")

        if problem_items:
            tools.save2jsonl([p['data'] for p in problem_items], output_problem_file)
            logging.info(f"\n✓ 问题数据已保存到: {output_problem_file}")

        return {
            'success': False,
            'total': total,
            'problem_count': len(problem_indices),
            'problem_indices': problem_indices,
            'problem_file': output_problem_file
        }
    else:
        logging.info("✓ 未找到明确的问题数据，可能是整体schema问题")
        return {
            'success': False,
            'total': total,
            'problem_indices': [],
            'error': error
        }

@script.command()
@click.option("--path", required=True, help="jsonl文件路径")
@click.option("--output", default="/tmp/problem_items.jsonl", help="输出问题数据的文件路径")
def test_dataset_format(path, output):
    """测试jsonl文件是否能转换为HuggingFace dataset格式，并定位问题数据"""
    result = test_dataset_compatibility(path, output)

    if result['success']:
        cprint(f"\n✓ 测试通过！所有 {result['total']} 条数据都可以正常转换", "green")
    else:
        cprint(f"\n✗ 测试失败！", "red")
        if result.get('problem_count', 0) > 0:
            cprint(f"  发现 {result['problem_count']} 条问题数据", "red")
            cprint(f"  问题数据索引: {result['problem_indices'][:10]}", "yellow")
            if len(result['problem_indices']) > 10:
                cprint(f"  ... 还有 {len(result['problem_indices']) - 10} 条", "yellow")
            cprint(f"  问题数据已保存到: {result['problem_file']}", "cyan")
        else:
            cprint(f"  错误信息: {result.get('error', 'Unknown')}", "red")

def find_schema_inconsistency(path, max_check=10000):
    """快速检测字段类型不一致问题"""
    logging.info(f"开始分析字段类型不一致问题...")

    def get_all_paths(obj, prefix=""):
        """递归获取所有字段路径和类型"""
        paths = {}
        if isinstance(obj, dict):
            for k, v in obj.items():
                key = f"{prefix}.{k}" if prefix else k
                if v is None:
                    paths[key] = "null"
                elif isinstance(v, (list, dict)):
                    paths.update(get_all_paths(v, key))
                else:
                    paths[key] = type(v).__name__
        elif isinstance(obj, list) and obj:
            # 只检查列表的第一个元素
            paths.update(get_all_paths(obj[0], prefix + "[0]"))
        return paths

    field_types = collections.defaultdict(set)
    problematic_items = []

    for idx, item in enumerate(tools.yield_jsonl(path)):
        if idx >= max_check:
            break
        paths = get_all_paths(item)
        for field, ftype in paths.items():
            field_types[field].add(ftype)

    # 找出类型不一致的字段
    inconsistent_fields = {}
    for field, types in field_types.items():
        if len(types) > 1:
            inconsistent_fields[field] = list(types)

    if inconsistent_fields:
        logging.error(f"\n{'='*60}")
        logging.error(f"✗ 发现 {len(inconsistent_fields)} 个字段类型不一致:")
        logging.error(f"{'='*60}")
        for field, types in sorted(inconsistent_fields.items()):
            logging.error(f"  • {field}: {types}")

        # 找出具体哪些item有问题
        logging.info(f"\n正在查找具体的问题item...")
        for idx, item in enumerate(tools.yield_jsonl(path)):
            if idx >= max_check:
                break
            paths = get_all_paths(item)
            for field in inconsistent_fields:
                if field in paths and paths[field] in inconsistent_fields[field]:
                    problematic_items.append({
                        'index': idx,
                        'field': field,
                        'type': paths[field],
                        'pair_id': item.get('info', {}).get('pair_id', 'N/A')
                    })
                    if len(problematic_items) >= 20:  # 最多显示20个
                        break
            if len(problematic_items) >= 20:
                break

        logging.error(f"\n问题item示例 (前{min(10, len(problematic_items))}个):")
        for item in problematic_items[:10]:
            logging.error(f"  索引 {item['index']}, pair_id: {item['pair_id']}, 字段 '{item['field']}' 类型为 {item['type']}")

        return inconsistent_fields
    else:
        logging.info("✓ 未发现字段类型不一致问题")
        return None

@script.command()
@click.option("--path", default="./release_data/es_sft_data.v3.jsonl")
@click.option('--format', type=click.Choice(['sft', 'dpo']))
def check_es_sft_format_valid(path, format):
    """检查es sft数据格式问题"""
    data = tools.yield_jsonl(path)

    from datasets import load_dataset
    counter = Counter()

    # 对于 jsonl 文件，需要指定格式
    try:
        if path.endswith('.jsonl'):
            _ = load_dataset('json', data_files=path)
        else:
            _ = load_dataset(path)
        logging.info("Dataset loading successful")
    except Exception as e:
        error_trace = traceback.format_exc()
        logging.error("✗ Failed to load dataset with HuggingFace datasets library:")
        logging.error(f"  Error type: {type(e).__name__}")
        logging.error(f"  Error message: {str(e)}")
        if "Couldn't cast array of type" in error_trace or "Couldn't cast array of type" in str(e):
            logging.error(f"\n  >> 数据类型不一致问题：某些字段在不同行中类型不同（如 string vs null）")
            logging.error(f"  >> 正在定位具体的问题item...")
            problem_fields = find_schema_inconsistency(path)
            if problem_fields is not None:
                logging.error(f"  >> 已找到并记录问题字段")
        else:
            logging.error(f"Traceback: {error_trace}")
        counter['ERROR: load_dataset failed'] += 1

    error_items = []
    for idx, item in enumerate(tqdm(data)):
        try:
            info_ok = info_schema.model_validate(item['info'])
        except Exception as e:
            logging.error(f"✗ Item {idx} - info validation failed: {type(e).__name__}: {str(e)}")
            logging.error(f"  item['info']: {item.get('info', 'N/A')}")
            error_items.append({'index': idx, 'error_type': 'info_validation', 'error': str(e)})
            counter['ERROR: info validation failed'] += 1
            continue

        try:
            for conv_idx, sample in enumerate(item['conversation']):
                text_ok = conv_schema.model_validate(sample)
        except Exception as e:
            logging.error(f"✗ Item {idx} - conversation[{conv_idx}] validation failed: {type(e).__name__}: {str(e)}")
            logging.error(f"  sample: {sample}")
            error_items.append({'index': idx, 'error_type': 'conversation_validation', 'conv_idx': conv_idx, 'error': str(e)})
            counter['ERROR: conversation validation failed'] += 1
            continue
        
        if format == 'sft':
            item['dpo_samples'] = []

        try:
            for sample_idx, sample in enumerate(item.get('dpo_samples', [])):
                if format != 'dpo':
                    break
                if sample['msg_idx'] == len(item['conversation']):
                    if sample['origin_text'] is not None:
                        logging.error(f"✗ Item {idx} - dpo_samples[{sample_idx}] origin_text should be None but got: {sample['origin_text']}")
                        counter['ERROR: origin_text should be None'] += 1
                    else:
                        counter['origin_text is None'] += 1
                else:
                    if sample['origin_text'] != item['conversation'][sample['msg_idx']]['text']:
                        logging.error(f"✗ Item {idx} - dpo_samples[{sample_idx}] origin_text not match:")
                        logging.error(f"  Expected: {item['conversation'][sample['msg_idx']]['text']}")
                        logging.error(f"  Got: {sample['origin_text']}")
                        counter['ERROR: origin_text not match'] += 1
        except Exception as e:
            logging.error(f"✗ Item {idx} - dpo_samples validation failed: {type(e).__name__}: {str(e)}")
            error_items.append({'index': idx, 'error_type': 'dpo_samples_validation', 'error': str(e)})
            counter['ERROR: dpo_samples validation failed'] += 1

        try:
            for sample_idx, sample in enumerate(item.get('instruct_samples', [])):
                if format != 'sft':
                    break
                if sample['instruction'].strip() != sample['instruction']:
                    logging.error(f"✗ Item {idx} - instruct_samples[{sample_idx}] instruction 需要 strip(): {repr(sample['instruction'])}")
                    counter['WARN: instruction needs strip'] += 1

                if sample['msg_idx'] > len(item['conversation']):
                    logging.error(f"✗ Item {idx} - instruct_samples[{sample_idx}] msg_idx {sample['msg_idx']} > len(conversation) {len(item['conversation'])}")
                    counter['ERROR: msg_idx out of range'] += 1

                if len(sample['rw_text'].strip().split()) == 0:
                    logging.error(f"✗ Item {idx} - instruct_samples[{sample_idx}] rw_text is empty: {repr(sample['rw_text'])}")
                    counter['ERROR: rw_text is empty'] += 1

                if sample['msg_idx'] == len(item['conversation']):
                    if sample['origin_text'] is not None:
                        sample['origin_text'] = None
                else:
                    if sample['origin_text'] != item['conversation'][sample['msg_idx']]['text']:
                        logging.error(f"✗ Item {idx} - instruct_samples[{sample_idx}] origin_text not match:")
                        logging.error(f"  Expected: {item['conversation'][sample['msg_idx']]['text']}")
                        logging.error(f"  Got: {sample['origin_text']}")
                        counter['ERROR: instruct origin_text not match'] += 1
        except Exception as e:
            logging.error(f"✗ Item {idx} - instruct_samples validation failed: {type(e).__name__}: {str(e)}")
            logging.error(f"  Traceback: {traceback.format_exc()}")
            error_items.append({'index': idx, 'error_type': 'instruct_samples_validation', 'error': str(e)})
            counter['ERROR: instruct_samples validation failed'] += 1

        if format == 'sft':
            all_sample_msg_idxs = [sample['msg_idx'] for sample in item.get('instruct_samples', [])]
        else:
            all_sample_msg_idxs = [sample['msg_idx'] for sample in item.get('dpo_samples', [])]
        if any([i>24 for i in all_sample_msg_idxs]) and not item.get('summaries'):
            counter['WARN: msg_idx > 24 but summaries is empty'] += 1

    logging.info("\n" + "="*50)
    logging.info("Validation Summary:")
    tools.rich_print_counter(counter)

    if error_items:
        logging.warning(f"\nTotal {len(error_items)} items with errors. Saving error details to /tmp/validation_errors.json")
        tools.save2json(error_items, "/tmp/validation_errors.json")

@script.command()
def check_sentence_is_ok():
    ss = """I see that he does love you and he wants to be with you but he is confused. He is confused because he has a lot of insecurities and doubts. He has a lot of doubts because he is afraid to lose you."""
    is_ok, reason = corpus_utils.filter_es_badcase_factory(ss)
    print(is_ok, reason)

# v3 sft 模型 在不同长度指令下的输出分布对比
@script.command()
def stat_sft_v3_length_instruct_result():
    path = "/data/shi/gen/es_reply_tasks.inst-length.jsonl.1111.done"
    data = tools.load_jsonl(path)
    short_label2lens = collections.defaultdict(list)
    long_label2lens  = collections.defaultdict(list)
    for item in data:
        target_label2lens = None
        if item['now_strategy']['Strategy'].startswith("Comprehensively"):
            target_label2lens = long_label2lens
        elif item['now_strategy']['Strategy'].startswith("Briefly"):
            target_label2lens = short_label2lens
        else:
            raise ValueError(f"now_strategy {item['now_strategy']['Strategy']} not support")
        label = item['now_strategy']['Secondary_label']
        for text in item['multi_res']:
            target_label2lens[label].append(len(text.split()))

    tools.print_label_count_and_label_lens_display(short_label2lens, title='短指令下输出分布')
    tools.print_label_count_and_label_lens_display(long_label2lens, title='长指令下输出分布')

def load_predict_v2_4_for_reply():
    path = './tmp/es_predict_v24.cross_check.for_reply.jsonl'
    data = tools.load_jsonl(path)
    return data

@script.command()
def build_es_reply_sft_v3_1_from_predict_v2_4():
    """从predict v2.4 中拆一部分样本出来做 es sft v3.1"""
    data = load_predict_v2_4_for_reply()
    _build_es_reply_sft_v3_1_from_predict_v2_4(data)

def merge_sft_continue_msgs(msgs):
    # ['hello, ', 'how are you?'] -> ['hello, how are you?']
    # ['hello', 'hello'] -> None # 无标点符号合并了可能会出问题

    counter = Counter()
    skip_this_predict = False
    for k in msgs:
        if not k.strip():
            counter['empty msg'] += 1
            skip_this_predict = True
            break
        if len(msgs) == 1:
            break
        if (k.strip()[-1]).isalpha():  # 最后一个字符是字母，说明没有标点
            counter['msg without punctuation'] += 1
            skip_this_predict = True
            break
        else:
            # type2counter['char end with'][k.strip()[-1]] += 1
            pass

    if skip_this_predict and len(msgs) != 1:
        return None, counter

    counter['merge success'] += 1
    reply_text = " ".join(msgs)
    return reply_text, counter

def find_next_strategy(msg_idx, predict_samples, user_msg_max_gap=2):
    # 找 msg_idx 后顾问的策略, 最大间隔为user_msg_max_gap
    for i in predict_samples:
        for j in i['predicts']:
            if j['msg_idx_interval'][0] > msg_idx and j['msg_idx_interval'][0] - msg_idx <= user_msg_max_gap:
                return j['strategy_content']
    return None

def _build_es_reply_sft_v3_1_from_predict_v2_4(data, debug=False):
    type2counter = collections.defaultdict(Counter)
    label2lens = collections.defaultdict(list)
    droped_labels = ['A1.1', 'A1.2', 'A1.3', 'A1.5', 'A6.1', 'A5.3']
    final_data = []
    for item in data:
        instruct_samples = []

        for sample in item['predict_samples']:
            type2counter['predict lens'][len(sample['predicts'])] += 1
            for idx, predict in enumerate(sample['predicts']):
                label = predict['strategy_label']
                # 统计消息条数
                # 检查每条消息是否都以标点符号结尾, 过滤掉某条消息不带标点符号的数据
                reply_text, merge_msg_counter = merge_sft_continue_msgs(predict['sft_msgs'])
                # reply_text = " ".join(predict['sft_msgs'])
                # type2counter['merge msg counter'] += merge_msg_counter
                if reply_text is None:
                    type2counter['droped reply_text']['can\'t merge msg'] += 1
                    continue
                if label in droped_labels:
                    type2counter['droped reply_text']['label in droped_labels'] += 1
                    continue

                if label in es_label2words_interval:
                    # planning 模式允许短消息
                    if 3 > len(reply_text.split()):
                        type2counter['droped reply_text'][label + " | short"] += 1
                        continue
                    if es_label2words_interval[label][1] < len(reply_text.split()):
                        type2counter['droped reply_text'][label + " | long"] += 1
                        continue

                if (idx == 0 and len(sample['predicts']) == 1) or idx == len(sample['predicts']) - 1:
                    # 可以跳跃的往后面一些
                    next_focus_on = find_next_strategy(predict['msg_idx_interval'][0], item['predict_samples'], user_msg_max_gap=2)
                    # next_focus_on = None
                else:
                    next_focus_on = "\n".join([k['strategy_content'] for k in sample['predicts'][idx+1:]])

                if next_focus_on == predict['strategy_content']:
                    type2counter['droped reply_text']['next_focus_on == predict'] += 1
                    continue

                if next_focus_on:
                    type2counter['planning template']['true'] += 1
                    sample_item = dict(
                        msg_idx=predict['msg_idx_interval'][0],
                        origin_text=item['conversation'][predict['msg_idx_interval'][0]]['text'],
                        rw_text=reply_text,  # 修复 bug: 使用 join 合并所有 sft_msgs
                        instruction=prompt_template.strategy_instruct_format_with_planning.format(
                            strategy_definition=label2instruct_definition[predict['strategy_label']],
                            strategy_direction=predict['strategy_content'],
                            next_response_focus=next_focus_on,
                        ).strip(),
                        sample_reason=f'predict sft v2_4 - {predict["strategy_label"]}_plan'
                    )
                else:
                    # 没有后续的planning用传统的指令结构, 否则用planning模板
                    type2counter['planning template']['false'] += 1
                    sample_item = dict(
                        msg_idx=predict['msg_idx_interval'][0],
                        origin_text=item['conversation'][predict['msg_idx_interval'][0]]['text'],
                        rw_text=reply_text,  # 修复 bug: 使用 join 合并所有 sft_msgs
                        instruction=strategy_instruct_format.format(
                            strategy_definition=label2instruct_definition[predict['strategy_label']],
                            strategy_direction=predict['strategy_content'],
                        ).strip(),
                        sample_reason=f'predict sft v2_4 - {predict["strategy_label"]}'
                    )

                instruct_samples.append(sample_item)
        item['instruct_samples'] = instruct_samples
        if instruct_samples:
            final_data.append(item)

        if len(set([s['msg_idx'] for s in instruct_samples])) != len(instruct_samples):
            logging.error(f"msg_idx 重复: {[s['msg_idx'] for s in instruct_samples]}")

        for s in instruct_samples:
            label2lens[s['sample_reason']].append(len(s['rw_text'].split()))
            if type2counter['check'][s['sample_reason']] < 10 and random.random() < 0.1 and debug:
                type2counter['check'][s['sample_reason']] += 1
                conv = item['conversation'][:s['msg_idx']]
                conv = conv[-10:]
                msc_prompt = psychic_tool.build_msc_prompt_by_msc_dict(conv)
                cprint(msc_prompt)
                cprint('--'*10)
                cprint(f"sample_reason: {s['sample_reason']}")
                cprint('--'*10)
                cprint(f"rw_text: {s['rw_text']}")
                cprint('--'*10)
                cprint(f"instruction: {s['instruction']}")
                input()

    tools.print_label_count_and_label_lens_display(label2lens, title='不同策略下输出分布')
    for type, counter in type2counter.items():
        if not counter:
            continue
        tools.rich_print_counter(counter, title=f'{type} 分布')
    cprint("next_focus_on == predict 数量:", type2counter['droped reply_text']['next_focus_on == predict'])
    
    tools.save2jsonl(final_data, "./es_data/es_reply_sft_v3_2/es_reply.from_predict_v2.4_with_planning.jsonl")


def load_es_reply_v3_1_badcase():
    """
    加载es的badcase text
    - 部分可能是从dpo2sft的数据, 不是原始的sft语料!
    """
    pair_id2msg_idx2badcase_rw_text = collections.defaultdict(lambda : collections.defaultdict(list))
    base_dir = '/data/shi/gen/'
    # repeat_text
    path = base_dir + 'es_sft_repeat_text_detect.jsonl.1210.done'
    data = tools.load_jsonl(path)
    for item in data:
        if item['res'][0]['is_repeat']:
            pair_id2msg_idx2badcase_rw_text[item['info']['pair_id']][item['msg_idx']].append(item['text'])

    path = base_dir + 'judge_filter_yes_begin_sentence_sft.jsonl.1210.done'
    data = tools.load_jsonl(path)
    for item in data:
        if item['res']['label'] != "KEEP": 
            pair_id2msg_idx2badcase_rw_text[item['pair_id']][item['msg_idx']].append(item['text'])

    path = base_dir + 'extract_full_name.jsonl.1210.done'
    data = tools.load_jsonl(path)
    for item in data:
        if item['res']['contain_name']:
            pair_id2msg_idx2badcase_rw_text[item['pair_id']][-1].append(item['text'])

    total_bad_texts = sum(len(texts) for msg_idx2texts in pair_id2msg_idx2badcase_rw_text.values() for texts in msg_idx2texts.values())
    cprint(f"es_badcase_item: pair_ids: {len(pair_id2msg_idx2badcase_rw_text)}, total_texts: {total_bad_texts}")
    # 转为普通dict，避免后续访问未命中pair_id时被defaultdict静默插入
    return {pair_id: dict(msg_idx2texts) for pair_id, msg_idx2texts in pair_id2msg_idx2badcase_rw_text.items()}

def load_es_sft_v3_1_data():
    base_dir = './es_data/es_reply_sft_v3_1'
    paths = [
        "process_stage_reply_sft_1209.jsonl",
        "detail_description_reply_sft.jsonl",
        "es_sft_data.from_dpo_v2.1.1.not_add_len_instruct.jsonl",
        "es_sft_data.from_sft_v1.special.jsonl",
        "es_reply.from_predict_v2.4.jsonl",
        "es_reply_sftv3.finetune.a5.3.jsonl.1210"
    ]
    data = []
    for path in paths:
        for item in tools.load_jsonl(os.path.join(base_dir, path)):
            item['source_path'] = path
            data.append(item)
    return data

def load_es_sft_v3_2_data():
    paths = [
        './es_data/es_reply_sft_v3_1/process_stage_reply_sft_1209.jsonl',
        './es_data/es_reply_sft_v3_1/detail_description_reply_sft.jsonl',
        './es_data/es_reply_sft_v3_1/es_sft_data.from_sft_v1.special.jsonl',
        './es_data/es_reply_sft_v3_1/es_reply_sftv3.finetune.a5.3.jsonl.1210',
        './es_data/es_reply_sft_v3_2/es_reply.from_predict_v2.4_with_planning.jsonl'
    ]
    data = []
    for path in paths:
        for item in tools.load_jsonl(path):
            item['source_path'] = path
            data.append(item)
    return data

@script.command()
@click.option("--output", default="./release_data/es_reply.sft.v3.2.1.jsonl")
def merge_es_reply_sft_v3_2(output):
    data = load_es_sft_v3_2_data()
    pair_id2msg_idx2text = load_es_reply_v3_1_badcase()
    merged_data = func_merge_es_reply_sft_v3_1(data, pair_id2msg_idx2text, debug=False)
    tools.save2jsonl(merged_data, output)
    cprint(f"save merged data with badcase filtered to: {output}")

@script.command()
@click.option("--output", default="./release_data/es_reply.sft.v3.1.jsonl")
def merge_es_reply_sft_v3_1(output):
    data = load_es_sft_v3_1_data()
    pair_id2msg_idx2text = load_es_reply_v3_1_badcase()
    merged_data = func_merge_es_reply_sft_v3_1(data, pair_id2msg_idx2text, debug=False)
    tools.save2jsonl(merged_data, output)
    cprint(f"save merged data with badcase filtered to: {output}")

def func_merge_es_reply_sft_v3_1(data, pair_id2msg_idx2text, debug=True):
    label2lens = collections.defaultdict(list)
    counter = Counter()

    star_id2info = tools.load_json("./data/star_id2info.json")
    star_id2name = tools.load_json("../light-data/data/star_id2name.json")
    if not debug:
        sft_data = tools.load_pkl("/data3/public/data/sft_data.sum.v8.1.with_sum.pkl")
        pair_id2summaries = {item['info']['pair_id']: item['summaries'] for item in sft_data}
    else:
        pair_id2summaries = {}

    for item in tqdm(data):
        for i in item['conversation']:
            if 'is_easy' not in i:
                i['is_easy'] = False
            if 'is_fold' not in i:
                i['is_fold'] = False
            if 'is_del' not in i:
                i['is_del'] = False
            i['is_easy'] = bool(i['is_easy'])
            i['ts_ms'] = int(i['ts_ms'])
            assert len(str(i['ts_ms'])) == 13, f"ts_ms: {i['ts_ms']}"
        star_id = item['info']['star_id']
        if star_id not in star_id2info:
            updated_info = dict(
                advisor_name = star_id2name[star_id],
                style_code='000',
                is_built_conversation=False,
                style_desc=default_style_desc_dict,
            )
            item['info'].update(updated_info)
        else:
            item['info'].update(star_id2info[star_id])

        pair_id = item['info']['pair_id']
        msg_idx2bad_texts = pair_id2msg_idx2text.get(pair_id, {})
        filter_samples = []
        if 'summaries' not in item:
            item['summaries'] = []
        item['summaries'] = item['summaries'] or pair_id2summaries.get(item['info']['pair_id'], [])

        for sample in item['instruct_samples']:
            if sample['msg_idx'] == len(item['conversation']):
                if sample['origin_text'] is not None:
                    sample['origin_text'] = ''
            else:
                if sample['origin_text'] != item['conversation'][sample['msg_idx']]['text']:
                    logging.error(f"source: {item['source_path']} origin_text not match: {sample['origin_text']} != {item['conversation'][sample['msg_idx']]['text']}")
                    import pdb;pdb.set_trace()

            msg_idx = sample['msg_idx']
            need_filter_texts = msg_idx2bad_texts.get(msg_idx, []) + msg_idx2bad_texts.get(-1, [])
            need_filter = False
            if msg_idx < len(item['conversation']) and item['conversation'][msg_idx].get('is_del', False) is True:
                counter['filtered by is_del'] += 1
                need_filter = True
            if sample['rw_text'] in need_filter_texts:
                counter['filtered'] += 1
                need_filter = True
            if need_filter and debug:
                continue

            text = sample['rw_text']
            if hanzidentifier.has_chinese(text):
                counter['has chinese'] += 1
                continue
            tag= sample['sample_reason'].split("-")[-1].strip()
            is_badcase, reason = corpus_utils.filter_es_badcase_factory(text)
            if is_badcase:
                if reason == 'add time/credit' and tag == 'A5.3':
                    pass
                else:
                    counter[reason.split(" ")[0]] += 1
                    continue
            is_badcase = corpus_utils.filter_repeat_es_reply_badcase(item['conversation'][:sample['msg_idx']], text)
            if is_badcase:
                counter['repeat sentence'] += 1
                continue

            label = sample['sample_reason'].split("-")[-1].strip()
            counter['not filtered'] += 1
            label2lens[label + " " + prompt_template.label2simple_zh.get(label, label)].append(len(sample['rw_text'].split()))
            filter_samples.append(sample)
            # pair_id2instruct_samples[pair_id].append(sample)
        item['instruct_samples'] = filter_samples 
        if 'predict_samples' in item:
            del item['predict_samples']

    tools.rich_print_counter(counter, title='badcase')
    tools.print_label_count_and_label_lens_display(label2lens, title='不同策略下输出分布')
    return data


@script.command()
@click.option("--debug", default=False, is_flag=True)
def check_es_reply_v3_2_bug(debug):
    data = tools.yield_jsonl('./release_data/es_reply.sft.v3.2.1.jsonl', max_size=10000 if debug else None)
    counter = Counter()
    for item in data:
        for sample in item['instruct_samples']:
            inst = sample['instruction']
            if '<next reponse foucs>' not in inst:
                counter['no next reponse foucs'] += 1
            else:
                next_focus = inst.split('<next reponse foucs>')[-1].split('</next reponse foucs>')[0].strip()
                now_focus = inst.split("<response focus>")[-1].split("</response focus>")[0].strip()
                if now_focus == next_focus:
                    counter['now = next'] += 1
                else:
                    counter['now != next'] += 1
    tools.rich_print_counter(counter)


if __name__ == '__main__':
    script()