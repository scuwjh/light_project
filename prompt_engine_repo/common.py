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


from pytools.cli import script, make_sync
from pytools.tools import cprint
from pytools import tools, psychic_tool, gpt_api_provider



@script.command()
@click.option("--data_path", "-p", default="./release_data/es_predict.dpo.v1.1.sharegpt.jsonl", help="sharegpt数据文件路径")
@click.option("--tokenizer_path", "-t", default="/data3/public/es_models/psy-l3.1-8b.es.predict.dpo.fsftv1.1e1.v1.e1/", help="tokenizer路径")
@click.option("--max_size", "-m", type=int, default=None, help="最大读取样本数量")
def stat_sharegpt_dataset(data_path, tokenizer_path, max_size):
    """统计sharegpt数据集的样本数/token数量分布

    支持两种格式：
    1. SFT格式: conversations使用from/value字段
    2. DPO格式: conversations使用role/content字段，包含chosen/rejected
    """
    from transformers import AutoTokenizer
    from tqdm import tqdm

    cprint(f"加载 tokenizer: {tokenizer_path}", style="green")
    tokenizer = AutoTokenizer.from_pretrained(tokenizer_path)

    cprint(f"加载数据: {data_path}", style="green")
    data = tools.load_jsonl(data_path, max_size=max_size)
    cprint(f"共加载 {len(data)} 条样本", style="yellow")

    # 自动判断数据格式
    first_item = data[0]
    is_dpo_format = "chosen" in first_item and "rejected" in first_item
    is_sft_format = "conversations" in first_item

    if is_dpo_format:
        dataset_type = "DPO"
        cprint("检测到数据格式: DPO (包含 chosen/rejected)", style="magenta")
    elif is_sft_format:
        dataset_type = "SFT"
        cprint("检测到数据格式: SFT (仅包含 conversations)", style="magenta")
    else:
        cprint("未识别的数据格式！", style="red")
        return

    def count_tokens(text):
        """计算文本的token数量"""
        return len(tokenizer.encode(text, add_special_tokens=False))

    def extract_content(msg):
        """从消息中提取内容，兼容两种格式"""
        # SFT格式: from/value
        if "value" in msg:
            return msg["value"]
        # DPO格式: role/content
        elif "content" in msg:
            return msg["content"]
        return ""

    # 统计各部分的token数量
    conversation_lens = []  # 对话部分的token数
    system_lens = []  # system消息的token数
    user_lens = []  # user消息的token数
    assistant_lens = []  # assistant消息的token数
    total_lens = []  # 总token数

    # DPO格式特有的统计
    if is_dpo_format:
        chosen_lens = []
        rejected_lens = []

    cprint("\n开始tokenize统计...", style="yellow")
    for item in tqdm(data, desc="统计token数量", ncols=100):
        conv_tokens = 0
        sys_tokens = 0
        usr_tokens = 0
        ast_tokens = 0

        # 1. 统计 conversations 部分
        if "conversations" in item:
            for msg in item["conversations"]:
                content = extract_content(msg)
                tokens = count_tokens(content)
                conv_tokens += tokens

                # 按角色分类统计
                role = msg.get("from") or msg.get("role", "")
                if role in ["system"]:
                    sys_tokens += tokens
                elif role in ["user", "human"]:
                    usr_tokens += tokens
                elif role in ["assistant", "gpt"]:
                    ast_tokens += tokens

        conversation_lens.append(conv_tokens)
        system_lens.append(sys_tokens)
        user_lens.append(usr_tokens)
        assistant_lens.append(ast_tokens)

        # 2. DPO格式：统计 chosen 和 rejected
        if is_dpo_format:
            chosen_tokens = 0
            if "chosen" in item:
                chosen_content = extract_content(item["chosen"])
                chosen_tokens = count_tokens(chosen_content)
            chosen_lens.append(chosen_tokens)

            rejected_tokens = 0
            if "rejected" in item:
                rejected_content = extract_content(item["rejected"])
                rejected_tokens = count_tokens(rejected_content)
            rejected_lens.append(rejected_tokens)

            # DPO总token = conversations + chosen + rejected
            total_tokens = conv_tokens + chosen_tokens + rejected_tokens
        else:
            # SFT总token = conversations
            total_tokens = conv_tokens

        total_lens.append(total_tokens)

    # 展示统计结果
    cprint("\n" + "="*70, style="blue")
    cprint(f"Token数量分布统计 - {dataset_type}格式", style="blue")
    cprint("="*70, style="blue")

    cprint("\n【Conversations总体】", style="cyan")
    tools.display_distribution(conversation_lens, "Conversations Token数量")

    cprint("\n【Conversations按角色分类】", style="cyan")
    if sum(system_lens) > 0:
        tools.display_distribution(system_lens, "System消息Token数量")
    if sum(user_lens) > 0:
        tools.display_distribution(user_lens, "User消息Token数量")
    if sum(assistant_lens) > 0:
        tools.display_distribution(assistant_lens, "Assistant消息Token数量")

    # DPO格式特有的统计
    if is_dpo_format:
        cprint("\n【DPO对比数据】", style="cyan")
        tools.display_distribution(chosen_lens, "Chosen回复Token数量")
        tools.display_distribution(rejected_lens, "Rejected回复Token数量")

    cprint("\n【总Token数量】", style="cyan")
    tools.display_distribution(total_lens, "Total Token数量")

    # 统计摘要
    cprint("\n" + "="*70, style="blue")
    cprint("统计摘要", style="blue")
    cprint("="*70, style="blue")
    print(f"数据格式: {dataset_type}")
    print(f"样本总数: {len(data):,}")
    print(f"\nConversations 统计:")
    print(f"  - 总Token数: {sum(conversation_lens):,}")
    print(f"  - 平均Token数: {sum(conversation_lens)/len(conversation_lens):.2f}")
    if sum(system_lens) > 0:
        print(f"  - System平均: {sum(system_lens)/len([x for x in system_lens if x > 0]):.2f}")
    if sum(user_lens) > 0:
        print(f"  - User平均: {sum(user_lens)/len([x for x in user_lens if x > 0]):.2f}")
    if sum(assistant_lens) > 0:
        print(f"  - Assistant平均: {sum(assistant_lens)/len([x for x in assistant_lens if x > 0]):.2f}")

    if is_dpo_format:
        print(f"\nDPO对比数据:")
        print(f"  - Chosen平均: {sum(chosen_lens)/len(chosen_lens):.2f}")
        print(f"  - Rejected平均: {sum(rejected_lens)/len(rejected_lens):.2f}")

    print(f"\n总体统计:")
    print(f"  - 总Token数: {sum(total_lens):,}")
    print(f"  - 平均Token数: {sum(total_lens)/len(total_lens):.2f}")
    print(f"  - 最大Token数: {max(total_lens):,}")
    print(f"  - 最小Token数: {min(total_lens):,}")



@script.command()
@click.option("--data_path", "-p", default="./release_data/es_reply.sft.v3.1.jsonl", help="es_reply训练数据文件路径")
@click.option("--tokenizer_path", "-t", default="/data3/public/es_models/psy-l3.1-8b.es.predict.dpo.fsftv1.1e1.v1.e1/", help="tokenizer路径")
@click.option("--max_size", "-m", type=int, default=None, help="最大读取样本数量（用于快速测试）")
@click.option("--check_count", default=0, type=int, help='check prompt 次数')
@click.option("--fast_tokenizer", default=True, type=bool, help='是否使用fast tokenizer批量编码（更快）')
def stat_es_reply_sft_dataset(data_path, tokenizer_path, max_size, check_count, fast_tokenizer):
    """ 统计es_reply SFT训练数据的token数量分布

    基于 gen_reply_prompt 函数正确构造完整的训练 prompt
    """
    from transformers import AutoTokenizer
    from tqdm import tqdm
    from template.ctx_label import es_gen_reply_system_prompt_v2, es_gen_reply_user_prompt, label2instruct_definition
    from pytools.gen_utils import format_ts_ms_for_train, gen_formated_prompt

    cprint(f"加载 tokenizer: {tokenizer_path}", style="green")
    tokenizer = AutoTokenizer.from_pretrained(tokenizer_path)

    cprint(f"加载数据: {data_path}", style="green")
    data = tools.load_jsonl(data_path, max_size=max_size*10 if max_size else None)
    cprint(f"共加载 {len(data)} 条对话记录", style="yellow")
    random.shuffle(data)

    def count_tokens(text):
        """计算文本的token数量"""
        return len(tokenizer.encode(text, add_special_tokens=False))

    def build_style_desc(style_desc):
        """构建 style_desc 字符串"""
        if isinstance(style_desc, dict):
            require_keys = ['Personality Traits', 'Language Style', 'Response Content', 'Overall Atmosphere']
            desc = ""
            for i in require_keys:
                desc += f"{i}: {style_desc[i]}\n"
            return desc.strip()
        return style_desc

    def gen_reply_prompt(msc_dict, strategy_definition, strategy_direction, star_name, style_code, style_desc, memory_desc=""):
        """构造 reply prompt（参考 es_script.py）"""
        msc_dict_window = msc_dict[-23:]
        msc_prompt = psychic_tool.build_msc_with_time_pass(msc_dict_window)
        begin_system = "System: start, in paid live chating" if len(msc_dict_window) == len(msc_dict) else "System: continue, in paid live chating"

        if msc_dict:
            time_desc = format_ts_ms_for_train(msc_dict[-1]['ts_ms'] or time.time()*1000)
        else:
            time_desc = format_ts_ms_for_train(time.time()*1000)

        style_desc_str = build_style_desc(style_desc)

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

    # 收集所有的 prompts 和 msg_idxs
    all_prompts = []
    msg_idxs = []
    total_samples = 0

    cprint("\n开始构造 prompts...", style="yellow")
    cprint(f"Fast Tokenizer 模式: {'启用（批量编码）' if fast_tokenizer else '禁用（逐个编码）'}", style="cyan")

    cnt = 0
    for item in tqdm(data[:max_size], desc="构造prompts"):
        if 'instruct_samples' not in item:
            continue

        for sample in item['instruct_samples']:
            # 提取 strategy 信息（从 instruction 中解析或使用 sample_reason）
            instruction = sample['instruction']

            # 从 instruction 中提取 strategy（在 <strategy> 标签中）
            if '<strategy>' in instruction and '</strategy>' in instruction:
                strategy_direction = instruction.split('<strategy>')[1].split('</strategy>')[0].strip()
            else:
                strategy_direction = "Provide appropriate emotional support"

            # 从 sample_reason 中提取二级标签
            sample_reason = sample.get('sample_reason', '')
            # 格式如 "信息收集 - A1.2"
            if ' - ' in sample_reason:
                secondary_label = sample_reason.split(' - ')[-1].strip()
            else:
                secondary_label = 'A1.2'  # 默认值

            # 获取 strategy_definition
            strategy_definition = label2instruct_definition.get(secondary_label, "Provide appropriate response")

            # 构造对话历史（截取到 msg_idx）
            msg_idx = sample.get('msg_idx', len(item['conversation']))
            msc_dict = item['conversation'][:msg_idx]
            msg_idxs.append(msg_idx)

            # 处理 summary
            memory_desc = ""
            if 'summaries' in item and item['summaries']:
                summaries = item['summaries']
                for summary in summaries:
                    if msg_idx >= summary['end_idx']:
                        try:
                            memory_desc = "\n" + psychic_tool.transfer_last_summary_dict2memory_v4(summary['summary']).strip()
                        except Exception as e:
                            cprint(f"处理 summary 时出错: {e}", style="red")
                            memory_desc = ""
                        break

            # 构造 user prompt
            user_prompt = gen_reply_prompt(
                msc_dict,
                strategy_definition,
                strategy_direction,
                item['info']['advisor_name'],
                item['info']['style_code'],
                item['info']['style_desc'],
                memory_desc=memory_desc
            )

            # 使用 gen_formated_prompt 拼接完整格式
            format_prompt = gen_formated_prompt(
                user_prompt,
                es_gen_reply_system_prompt_v2,
                tokenizer_path,
                "llama3"
            )

            # 拼接 assistant 回复
            full_prompt = format_prompt + sample['rw_text'] + "<|eot_id|>"

            if cnt < check_count:
                cprint(f"\n【第 {cnt+1} 条样本】", style="cyan")
                cprint("="*50)
                cprint(f"{full_prompt}")
                cprint("="*50)
                input("按Enter键继续...")
                cnt += 1

            all_prompts.append(full_prompt)
            total_samples += 1

    # 统计 token 数量
    cprint("\n开始 tokenize 统计...", style="yellow")
    if fast_tokenizer:
        cprint("使用批量编码模式（分片处理）...", style="cyan")
        # 分片批量编码，避免内存溢出
        batch_size = 1000  # 每批处理1000条
        total_lens = []

        num_batches = (len(all_prompts) + batch_size - 1) // batch_size
        cprint(f"总计 {len(all_prompts)} 条，分 {num_batches} 批处理", style="cyan")

        for i in tqdm(range(0, len(all_prompts), batch_size), desc="批量编码"):
            batch_prompts = all_prompts[i:i+batch_size]
            encoded = tokenizer(batch_prompts, add_special_tokens=False, padding=False, truncation=False)
            batch_lens = [len(ids) for ids in encoded['input_ids']]
            total_lens.extend(batch_lens)
    else:
        cprint("使用逐个编码模式...", style="cyan")
        # 逐个编码
        total_lens = [count_tokens(p) for p in tqdm(all_prompts, desc="计算token数")]

    # 展示统计结果
    cprint("\n" + "="*70, style="blue")
    cprint("ES Reply SFT 数据 Token 数量分布统计", style="blue")
    cprint("="*70, style="blue")

    cprint("\n【总Token数量（完整拼接）】", style="cyan")
    tools.display_distribution(total_lens, "Total Token数量")

    tools.display_distribution(msg_idxs, "对话记录中 msg_idx 分布")

    # 统计摘要
    cprint("\n" + "="*70, style="blue")
    cprint("统计摘要", style="blue")
    cprint("="*70, style="blue")
    print(f"对话记录数: {len(data):,}")
    print(f"训练样本数: {total_samples:,}")
    print(f"\n总体统计:")
    print(f"  - 总Token数: {sum(total_lens):,}")
    print(f"  - 平均Token数: {sum(total_lens)/len(total_lens):.2f}")
    print(f"  - 最大Token数: {max(total_lens):,}")
    print(f"  - 最小Token数: {min(total_lens):,}")


if __name__ == "__main__":
    script()
