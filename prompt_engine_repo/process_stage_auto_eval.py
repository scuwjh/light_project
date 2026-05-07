import os
import sys
import json
import time
from typing import Collection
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

from sklearn.metrics import classification_report, accuracy_score

from pytools.cli import script, make_sync
from pytools.tools import cprint, console
from pytools import tools, psychic_tool

random.seed(74751)

def build_fewshot_prompt(fewshots, add_reason=True, group_size=None) -> list[str]:
    """
    fewshots: dict(msg_idx: str, reply_text: str, reply_score: str, reason: str)
    add_reason: 是否在fewshot中展示人工标注的reason
    group_size: 如果传, 则对fewshots 进行随机分组, 每个组的大小为group_size
    """
    save_keys = ['reply_text', 'reply_score']
    if add_reason:
        save_keys.append('reason')

    if group_size is not None:
        random.shuffle(fewshots)
        groups = [fewshots[i:i+group_size] for i in range(0, len(fewshots), group_size)]
    else:
        groups = [fewshots]

    fewshot_prompts = []
    for group in groups:
        fewshot_prompt = ""
        for j in group:
            val = {k: j.get(k, '') for k in save_keys}
            fewshot_prompt += json.dumps(val, ensure_ascii=False) + "\n\n"
        fewshot_prompts.append(fewshot_prompt)
    return fewshot_prompts

template = """
{msc_prompt}
上面是顾问和用户之间已经发生的对话内容，现在的任务是对接续这个对话的回复进行评估打分。

在下面的人工评估过的fewshot。
=== fewshot ===
{shot_with_reason}
=== fewshot ===

现在
你需要抛弃所有通用对话评估标准，参考上面的人工评估结果，深度分析当前对话下的规则，并对下面这个回复给出评估结果。
=== 需要评估的回复 ===
{test_case}
=== 需要评估的回复 ===
使用如下json格式输出你的结果
{{
    reason: str # 给出对应的评估原因
    grade: Literal['p', 'm', 'n']
}}
"""

@script.command("build_tasks")
@click.option("--path", default="./data/reward_samples.eval.merged.with_reason.jsonl")
@click.option("--max_samples", default=5, type=int, help='使用多少样本进行测试')
@click.option("--fewshot_cnt", default=30, type=int)
@click.option("--fewshot_group_size", default=None, type=int, help='每个fewshot组的大小, 默认不分组')
@click.option("--add_reason", default=True, type=bool)
@click.option("--save_dir", default="./tmp/process_auto_eval")
def build_tasks(path, fewshot_cnt, fewshot_group_size, add_reason, save_dir, max_samples):
    fewshot_group_size = fewshot_group_size or fewshot_cnt

    data = tools.load_jsonl(path)
    # tools.display_distribution([len(i['reward_samples']) for i in data], "样本数量分布")
    data = [i for i in data if len(i['reward_samples']) >= fewshot_cnt + 20]
    random.shuffle(data)
    cprint(f"样本数量: {len(data)}")
    data = data[:max_samples]

    tasks = []

    def render_task_prompt(fewshot_prompt, msc_prompt, test_case, **kwargs):
        prompt = template.format(
            msc_prompt = msc_prompt,
            shot_with_reason = fewshot_prompt,
            test_case = test_case['reply_text'],
        )
        tasks.append(dict(
            prompt = prompt,
            test_case = test_case,
            **kwargs
        ))

    for i in data:

        fewshots = random.choices(i['reward_samples'], k=fewshot_cnt)
        test_cases = [i for i in i['reward_samples'] if i not in fewshots]

        msc_prompt = psychic_tool.build_msc_prompt_by_msc_dict(i['msc_dict'])
        fewshot_prompts = build_fewshot_prompt(fewshots, add_reason, fewshot_group_size)
        ctx_id = tools.compute_md5_hash(msc_prompt)
        for j in test_cases:
            for k in fewshot_prompts:
                render_task_prompt(k, msc_prompt, j, info=i['info'], msc_dict=i['msc_dict'], ctx_id=ctx_id)


    save_path = os.path.join(save_dir, f"f{fewshot_cnt}g{fewshot_group_size}_auto_eval_tasks_reason_{add_reason}.jsonl")
    tools.save2jsonl(tasks, save_path)
    gen_config = {
        "system_prompt": "",
        "require_keys": ['reason', 'grade'],
        "key2vaild_values": {
            "grade": ['p', 'm', 'n'],
        },
        "gen_type": "dict",
        "generate_config": {
            'reasoning_effort': 'medium',
            "temperature": 0.9,
            "max_tokens": 4096,
        },
        "model_keywords": "doubao-seed-1-6-lite-251015"
    }
    tools.save2json(gen_config, save_path.replace(".jsonl", ".json.config"))


@script.command("stat")
@click.option("--dir", default="./tmp/process_auto_eval")
def stat_tasks(dir):
    path = tools.path_choose(dir, 'done')
    data = tools.load_jsonl(path)
    ctx_id_text2res = collections.defaultdict(list)
    for i in data:
        ctx_id_text = f"{i['ctx_id']}_{i['test_case']['reply_text']}"
        ctx_id_text2res[ctx_id_text].append(i['res'])

    pred, true = [], []
    ctx_id2pred = collections.defaultdict(list)
    ctx_id2true = collections.defaultdict(list)
    for i in data:
        ctx_id_text = f"{i['ctx_id']}_{i['test_case']['reply_text']}"
        res = ctx_id_text2res[ctx_id_text]
        vote_res = tools.get_list_most_item([j['grade'] for j in res])
        true.append(i['test_case']['reply_score'])
        pred.append(vote_res)
        ctx_id2pred[i['ctx_id']].append(vote_res)
        ctx_id2true[i['ctx_id']].append(i['test_case']['reply_score'])
    
    cprint(classification_report(true, pred))
    accs = []
    for ctx_id in ctx_id2pred:
        accs.append(accuracy_score(ctx_id2true[ctx_id], ctx_id2pred[ctx_id]))
    # tools.display_distribution(accs, "上下文准确率分布")



if __name__ == "__main__":
    script()
