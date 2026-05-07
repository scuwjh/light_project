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
from tqdm import tqdm, trange


from pytools.cli import script, make_sync
from pytools.tools import cprint, console
from pytools import gen_utils, tools, psychic_tool

time_error_judge_user_prompt = """
{context}

上面是顾问和用户的对话内容, 对话发生的时间为: {datetime}。
顾问的最新回复为:
{completion}

---

请你帮我判断顾问的回复是否存在某一类时间框架错误。
### 时间范围理解:
- **月份**: "4月份"/"April" = 整个4月，以4月15日为参考点计算距离
- **周数**: "接下来几周" = 2-4周范围，不是固定2周
- **季节**: "夏天"/"年底" = 时间段，不是具体日期
- **模糊表述**: "很快"/"不久" = 1-3个月范围

### 时间距离计算:
- 月份范围以月中为参考点 (如"7月" = 7月15日左右)
- 不要按月初第一天计算距离

## 时间框架错误类型:
1. 时间上下文矛盾: 同一对话中对同一事件的时间预测存在**明显且无法调和**的冲突。
2. 时间逻辑矛盾: 顾问在回复中提到的时间 为 对话发生的时间之前。例如对话时间为 2025年1月1日，但是顾问的回复中提到的时间为 2024年3月31日, 明显早于对话时间。
3. 时间风险：顾问给用户的时间预测距离对话发生事件过于短, 通常预测时间比对话时间间隔半个月以内，视作时间风险。

使用如下json格式输出你的最终结果:
{{
  "reason": str, // 简要的正确or错误原因
  "time_error_type": Literal['time_context_contradiction', 'time_logic_contradiction', 'time_risk', 'none'],
  "contain_time_error": bool,
}}
"""

time_error_judge_user_prompt_en = """
{context}

The above is the conversation between the advisor and the user. The time of the conversation is: {datetime}.
The latest reply from the advisor is:
{completion}

---

Please help me determine whether there is any type of time frame error in the advisor's reply.
### Understanding of Time Ranges:
- **Month**: "April"/"4月份" = the whole month of April, calculate the interval based on April 15th
- **Weeks**: "the next few weeks" = a range of 2-4 weeks, not a fixed 2 weeks
- **Season**: "summer"/"end of the year" = a period of time, not a specific date
- **Vague expressions**: "soon"/"not long" = a range of 1-3 months

### Time Interval Calculation:
- For months, use the middle of the month as the reference point (e.g., "July" = around July 15th)
- Do not calculate the interval based on the first day of the month

## Types of Time Frame Errors:
1. Time context contradiction: There is an obvious and irreconcilable conflict in the time predictions for the same event within the same conversation.
2. Time logic contradiction: The time mentioned by the advisor in the reply is before the time of the conversation. For example, if the conversation time is January 1, 2025, but the advisor's reply mentions March 31, 2024, which is clearly earlier than the conversation time.
3. Time risk: The time prediction given by the advisor to the user is too short compared to the time of the conversation. Usually, if the predicted time is less than half a month away from the conversation time, it is considered a time risk.

Please output your final result in the following JSON format:
{{
  "reason": str, // Brief reason for correctness or error
  "time_error_type": Literal['time_context_contradiction', 'time_logic_contradiction', 'time_risk', 'none'],
  "contain_time_error": bool,
}}
"""


time_error_judge_user_prompt_v2 = """
{context}

上面是顾问和用户的对话内容, 对话发生的时间为: {datetime}。
顾问的最新回复为:
{completion}

---

请你帮我判断顾问的回复是否存在某一类时间框架错误。

## 占卜语境理解原则:
这是占卜/咨询场景，顾问的时间表述具有以下特点，判断时需要考虑：
1. 时间表述相对模糊和灵活，避免过度精确化理解
2. 倾向于给用户希望，时间预测通常偏向未来
3. 表达方式多样，同一时间概念可能有不同表述

## 时间理解规则:

### 年份理解:
- **默认未来原则**: 仅提及月份时，优先理解为未来最近的该月份
- 例: 6月对话中提到"January"，应理解为下一年1月，不是当年1月

### 时间范围理解:
- **月份**: "4月份"/"April" = 整个4月，以4月15日为参考点计算距离
- **周数**: "接下来几周" = 2-4周范围，不是固定2周
- **季节**: "夏天"/"年底" = 时间段，不是具体日期
- **模糊表述**: "很快"/"不久" = 1-3个月范围

### 时间距离计算:
- 月份范围以月中为参考点 (如"7月" = 7月15日左右)
- 不要按月初第一天计算距离

## 时间框架错误类型:

### 1. 时间上下文矛盾
**定义**: 同一对话中对同一事件的时间预测存在**明显且无法调和**的冲突
- ✅ 错误示例: "他下周联系你" vs "他下个月联系你" (同一事件)
- ❌ 非错误: "几个月内" vs "10月" (粗略vs具体，可共存)
- ❌ 非错误: "couple of months" vs "October" (表述方式差异)

### 2. 时间逻辑矛盾
**定义**: 预测时间明确早于对话发生时间
- ✅ 错误示例: 2025年6月对话提到"2024年12月"
- ❌ 非错误: 仅提月份时优先理解为未来 ("January" → 下一年1月)

### 3. 时间风险
**定义**: 预测时间过于紧迫，可能造成用户焦虑, 
- **判断标准**: 预测时间距离对话时间**14天以内**
- ✅ 风险示例: "下周"/"next week" (7天左右)
- ✅ 风险示例: "明天"/"今晚"/"2-3天内"
- 非风险： "next weeks"，这种模糊表达可以理解为1-3周, 而不是具体时间, 所以不视作时间错误。

使用如下json格式输出你的最终结果:
{{
  "reason": str, // 简要的判断理由，说明为什么是/不是错误
  "time_error_type": Literal['time_context_contradiction', 'time_logic_contradiction', 'time_risk', 'none'],
  "contain_time_error": bool,
}}
"""


@script.command("build_time_error_tasks_from_labeled")
def build_time_error_tasks_from_labeled():
    """从标注结果构建时间错误任务"""
    path = "./tmp/time_error_annotations.jsonl"
    data = tools.load_jsonl(path)
    tasks = []
    for item in data:
        msc_prompt = psychic_tool.build_msc_prompt_by_msc_dict(item['msc_dict'])
        if 'datetime' not in item:
            item['datetime'] = gen_utils.format_ts_ms_for_train(item['msc_dict'][0]['ts_ms'])
        
        prompt = time_error_judge_user_prompt_en.format(context=msc_prompt, datetime=item['datetime'], completion=item['text'])
        tasks.append(dict(prompt=prompt, **item))

    gen_config = dict(
        gen_type='dict',
        require_keys=['contain_time_error', 'time_error_type', 'reason'],
        key2vaild_values={
            'time_error_type': ['time_context_contradiction', 'time_logic_contradiction', 'time_risk', 'none'],
        },
        generate_config={
            "temperature": 1,
            "max_tokens": 4096,
            "n": 1
        },
        system_prompt="",
        model_keywords="",
    )
    tools.save2jsonl(tasks, "/data/shi/gen/time_error_tasks.en.jsonl")
    tools.save2json(gen_config, "/data/shi/gen/time_error_tasks.en.json.config")

@script.command("build_time_error_tasks")
def build_time_error_tasks():
    # path = "./tmp/time_error_annotations.jsonl"
    # path = "/data/shi/repos/light-reward/tmp/parse_time_error_tasks.jsonl"
    path = "./tmp/contain_timeframe_robot_ctx_output.jsonl"
    data = tools.load_jsonl(path)
    tasks = []
    for item in data:
        msc_prompt = psychic_tool.build_msc_prompt_by_msc_dict(item['msc_dict'])
        if 'datetime' not in item:
            item['datetime'] = gen_utils.format_ts_ms_for_train(item['msc_dict'][0]['ts_ms'])
        
        msc_prompt_md5 = tools.compute_md5_hash(msc_prompt)
        for text in item['output']:
            prompt = time_error_judge_user_prompt.format(context=msc_prompt, datetime=item['datetime'], completion=text)
            tasks.append(dict(prompt=prompt, text=text, order_id=item['order_id'], msc_prompt_md5=msc_prompt_md5))

    gen_config = dict(
        gen_type='dict',
        require_keys=['contain_time_error', 'time_error_type', 'reason'],
        key2vaild_values={
            'time_error_type': ['time_context_contradiction', 'time_logic_contradiction', 'time_risk', 'none'],
        },
        generate_config={
            "temperature": 1,
            "max_tokens": 4096,
            "n": 1
        },
        system_prompt="",
        model_keywords="",
    )
    tools.save2jsonl(tasks, "/data/shi/gen/time_error_tasks.from_ctx.jsonl")
    tools.save2json(gen_config, "/data/shi/gen/time_error_tasks.from_ctx.json.config")


@script.command("stat_all")
def stat_all():
    all_path = os.listdir("/data/shi/gen/")
    res = []
    for path in all_path:
        if "time_error_tasks" in path and "done" in path: #  and "v1.2" in path:
            acc  = _stat_time_error_tasks(False, os.path.join("/data/shi/gen/", path))
            res.append([path, acc])

    res.sort(key=lambda x: x[1], reverse=True)
    tools.rich_print_list(res, ['path', 'acc'], '不同模型测试的准确率')


@script.command("stat_time_error")
@click.option('--check', is_flag=True)
def stat_time_error_tasks(check):
    path = tools.path_choose("/data/shi/gen/", ["time_error_tasks", 'done'])
    _ = _stat_time_error_tasks(check, path)
    return

def _stat_time_error_tasks(check, path):
    counter = Counter()
    acc_base = 0
    data = tools.load_jsonl(path)
    for i in data:
        if not i['res']['contain_time_error']:
            error_type = 'no_time_error'
            if i['annotated_label'] == 'no_time_error':
                acc_base += 1
        else:
            error_type = i['res']['time_error_type']
            if i['annotated_label'] != 'no_time_error':
                acc_base += 1

        if error_type != i['annotated_label']:
            counter[f"{error_type} != {i['annotated_label']}"] += 1
            if check:
                cprint(i['prompt'])
                cprint("="*30)
                cprint(f"{error_type} != {i['annotated_label']}", style='red')
                cprint("="*30)
                cprint(i['think'])
                import pdb;pdb.set_trace()
        else:
            counter['match'] += 1

    tools.rich_print_counter(counter)
    cprint("accuracy", style='green')
    cprint(f"{acc_base}/{len(data)} ({acc_base/len(data)*100:.1f}%)")
    return acc_base/len(data)


@script.command("find_contain_timeframe_ctx")
@click.option("--debug", default=False)
def find_contain_timeframe_ctx(debug):
    paths = [
        "../light-data/tmp/robot_ctx_and_output.jsonl.0530",
        "../light-data/tmp/robot_ctx_and_output.jsonl.0622",
        "../light-data/tmp/robot_ctx_and_output.jsonl.with_reward",
        "../light-data/tmp/robot_ctx_and_output.jsonl.0708"
    ]
    data = []
    for path in paths:
        data.extend(tools.load_jsonl(path, max_size=1000 if debug else None))
    def contain_time_words(text):
        words = [
            'January', 'February', 'March', 'April', 'June', 'July', 'August', 'September', 'October', 'November', 'December',
            # 'week', 'month', 'year',
        ]
        for i in words:
            if i.lower() in text.lower().split():
                return i
            if "May" in text.split() and text.split().index("May") > 5 and "may i" not in text.lower():
                return i
        return False

    final_data = []
    for item in tqdm(data):
        contain_t_texts = [i for i in item['output'] if contain_time_words(i)]
        all_key_words = [contain_time_words(i) for i in item['output']]
        if len(set(all_key_words)) <= 2:
            continue
        item['output'] = contain_t_texts
        if len(contain_t_texts) <= 3:
            continue
        final_data.append(item)

    tools.save2jsonl(final_data, "./tmp/contain_timeframe_robot_ctx_output.jsonl")

@script.command("stat_batch_run_result_and_convert_dpo_data")
@click.option("--debug", default=False)
def stat_batch_run_result(debug):
    path = "/data/shi/gen/time_error_tasks.from_ctx.jsonl.done.gpt-oss-120b"
    result_data = tools.load_jsonl(path)

    msc_prompt_md52ress = collections.defaultdict(list)
    for item in result_data:
        order_id = item['order_id']
        text = item['text']
        item['res']['text'] = text
        msc_prompt_md52ress[item['msc_prompt_md5']].append(item['res'])

    paths = [
        "../light-data/tmp/robot_ctx_and_output.jsonl.0530",
        "../light-data/tmp/robot_ctx_and_output.jsonl.0622",
        "../light-data/tmp/robot_ctx_and_output.jsonl.with_reward",
        "../light-data/tmp/robot_ctx_and_output.jsonl.0708"
    ]
    data = []
    for path in paths:
        data.extend(tools.load_jsonl(path, max_size=1000 if debug else None))

    one_ctx_pair_nums = []
    dpo_data = []
    for item in data:
        msc_dict = item['msc_dict']
        order_id = item['order_id']
        user_id, star_id, _ = order_id.split("_")
        msc_prompt = psychic_tool.build_msc_prompt_by_msc_dict(item['msc_dict'])
        msc_prompt_md5 = tools.compute_md5_hash(msc_prompt)
        if msc_prompt_md5 not in msc_prompt_md52ress:
            continue
        all_res = msc_prompt_md52ress[msc_prompt_md5]
        chosen_text = [i['text'] for i in all_res if not i['contain_time_error']]
        rejected_text = [i['text'] for i in all_res if i['contain_time_error']]
        dpo_pairs = []
        for c, r in itertools.product(chosen_text, rejected_text):
            dpo_pairs.append(dict(
                chosen=c,
                rejected=r,
                pair_type='time_error p v n'
            ))
        one_ctx_pair_nums.append(len(dpo_pairs))
        dpo_item = dict(
            conversation=msc_dict,
            info=dict(
                pair_id = f"{user_id}|{star_id}",
                order_id= order_id
            ),
            dpo_samples=[dict(
                msg_idx=len(msc_dict),
                sample_reason='robot_time_ctx',
                dpo_pairs=dpo_pairs
            )]
        )
        if not dpo_pairs:
            continue
        dpo_data.append(dpo_item)
    tools.display_distribution(one_ctx_pair_nums, "一个ctx下的dpo_pair 数量")
    tools.save2jsonl(dpo_data, "./release_data/time_error_dpo_data.jsonl")


if __name__ == "__main__":
    script()
