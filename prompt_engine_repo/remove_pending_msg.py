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
import re


import requests
from tqdm import tqdm, trange


from pytools.cli import script, make_sync
from pytools.tools import cprint, console
from pytools import tools, psychic_tool


def extract_log(path):
    log_contents = open(path).readlines()
    pattern = r'text=(?P<quote>["\'])(?P<text>(?:(?!(?P=quote)).|\\.)*)(?P=quote)'
    data = []
    for idx, i in enumerate(tqdm(log_contents)):
        if "remove messages" not in i:
            continue
        order_id = i.split("[", 1)[-1].split("]")[0]
        msgs = re.findall(pattern, i)
        msgs = [j[1] for j in msgs]
        order_offset = 0
        log_offset = 1
        send_log_line = ""
        while idx - log_offset > 1 or order_offset > 5:
            log_line = log_contents[idx - log_offset]
            log_offset += 1
            if order_id not in log_line:
                continue
            order_offset += 1
            if "Send:" in log_line and "ACK" not in log_line:
                send_log_line = log_line
                break
        if send_log_line:
            user_msg = send_log_line.split("'text': '", 1)[-1].split(", 'createTime", 1)[0]
            data.append(dict(
                order_id=order_id,
                pending_msgs=msgs,
                user_msg=user_msg.strip("'"),
            ))
        else:
            continue
    return data


@script.command("export_pending_msgs_from_log")
def export_pending_msgs_from_log():
    path = "/data3/public/logs/psychic-star-bot-healux-prod/"
    log_path = [os.path.join(path, i) for i in os.listdir(path) if "app.log" in i and "2025-09" in i]

    data = []
    for i in log_path:
        data.extend(extract_log(i))
    cprint("len(data): ", len(data))
    contain_msc_dict = []
    err_counter = Counter()
    for i in tqdm(data):
        try:
            msc_dict = requests.get(f"http://192.168.12.226:8031/api/messages/{i['order_id']}").json()['result']
            all_user_msgs = [j['text'] for j in msc_dict if j['from_user']]
            i['msc_dict'] = msc_dict
        except:
            err_counter['not found msc_dict'] += 1
            continue
        if i['user_msg'] not in all_user_msgs:
            err_counter['user_msg not in msc_dict'] += 1
            continue
        truncate_idx = 0
        for idx, msg in enumerate(msc_dict):
            if msg['from_user'] and msg['text'] == i['user_msg']:
                truncate_idx = idx
                break
        i['msc_dict'] = msc_dict[:truncate_idx+1]
        err_counter['success'] += 1
        contain_msc_dict.append(i)

    tools.rich_print_counter(err_counter)
    for i in contain_msc_dict:
        _msc_prompt = psychic_tool.build_msc_with_time_pass(i['msc_dict'])
        prompt = template.format(
            msc_prompt=_msc_prompt,
            user_msg=i['user_msg'],
            pending_msg_prompts="\n".join([f"\"{j}\"" for j in i['pending_msgs']]),
        )
        i['msc_prompt'] = prompt
        i['msc'] = [[j['from_user'], j['text'], j['ts_ms']] for j in i['msc_dict']]
    tools.save2jsonl(contain_msc_dict, "./tmp/judge_remove_pending_msgs.jsonl")

template = """
{msc_prompt}

---

上面是用户和顾问的最新聊天记录, User开头表示用户消息，Advisor开头表示顾问消息，System开头表示是系统消息
在当前聊天记录下，用户新发送了最后一条消息，即: {user_msg} 
但是顾问已经根据之前的旧上文写出了如下回复(列表中如包含多条消息, 表示顾问按顺序组织的消息):
[
{pending_msg_prompts}
]
"""


if __name__ == "__main__":
    script()
