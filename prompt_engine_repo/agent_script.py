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


import backoff
import requests
from tqdm import tqdm, trange


from pytools.cli import script, make_sync
from pytools.tools import cprint, console
from pytools import tools, psychic_tool

from template.agent import extract_template
from pytools.gpt_api_provider import request_lalg_gemini_2_5_pro

backend_base_url = "http://127.0.0.1:8031/"

def get_msc_dict_from_api(order_id, add_purchase=True):
    """
    order_id: 订单id
    add_purchase: 是否在prompt中添加购买记录
    """

    import xml.etree.ElementTree as ET
    msc_dict = requests.get(backend_base_url + f"messages/{order_id}").json()
    stand_msc = [[i['from_user'], i['text'], i['ts_ms']] for i in msc_dict]


    def build_xml_prompt_by_role(role_msc_dict, only_order=False, idx_begin=0):
        conversation = ET.Element("conversation")
        for idx, msc in enumerate(role_msc_dict, start=idx_begin):
            role, content, is_easy = msc['role'], msc['text'], msc.get('is_easy', False)
            content = content.replace("\n", " ")
            if only_order and is_easy:
                break
            message = ET.SubElement(conversation, "message", index=str(idx), role=role)
            message.text = content
        val = ET.tostring(conversation, encoding='unicode')
        val = val.replace("<message", "\n<message")
        val = val.replace("</conversation>", "\n</conversation>")
        return val.strip()

    if not add_purchase:
        prompt = psychic_tool.build_xml_prompt_by_msc_dict(msc_dict)
        return dict(order_id=order_id, msc=stand_msc, msc_prompt=prompt, msc_dict=msc_dict)
    else:
        order_attr = requests.get(backend_base_url + f"order_attrs/{order_id}").json()
        purchase_record = order_attr['purchase_record']
        msc_dict_with_purchase = []
        for idx, i in enumerate(purchase_record):
            msg = "user add credit" if idx == 0 else "user add credit"
            purchase_ts_ms = i['created_at']
            if i.get("is_refund", 0) != 0:
                msg += " [refunded]"
            msc_dict_with_purchase.append(dict(role="System", text=msg, ts_ms=purchase_ts_ms))

        for i in msc_dict:
            if i['from_user']:
                i['role'] = "User"
            else:
                i['role'] = "Advisor"

            msc_dict_with_purchase.append(i)

        msc_dict_with_purchase.sort(key=lambda x: x['ts_ms'])
        msc_dict_merged = []
        for idx, msg in enumerate(msc_dict_with_purchase):
            if idx != 0:
                prev_msg = msc_dict_merged[-1]
                drop_this = False
                if msg['role'] == prev_msg['role'] and msg['role'] == "System":
                    if " X" in prev_msg['text']:
                        prev_msg_c, count = prev_msg['text'].split(" X", 1)
                        prev_msg['text'] = f"{prev_msg_c} X {int(count)+1}"
                    else:
                        prev_msg['text'] = f"{prev_msg['text']} X 2"

                    drop_this = True
                if drop_this:
                    msc_dict_merged[-1] =  prev_msg
                else:
                    msc_dict_merged.append(msg)
            else:
                msc_dict_merged.append(msg)
        
        prompt = build_xml_prompt_by_role(msc_dict_merged)
        return dict(order_id=order_id, msc_prompt=prompt, msc_dict=msc_dict)

@backoff.on_exception(backoff.expo, ValueError, max_time=600, max_tries=3)
def request_openai_api(item, model='gemini-2.5-flash'):

    prompt = item['prompt']
    from openai import OpenAI
    begin_time = time.time()
    client = OpenAI(
        api_key=os.getenv("LIGHT_ALG_TOKEN"),
        base_url="http://150.136.111.38:8034/v1/",
    )
    response = client.chat.completions.create(
        model=model,
        messages=[{"role": "user", "content": prompt}],
        temperature=1,
        n=1,
    )
    cost = round(time.time() - begin_time, 1)
    content = response.choices[0].message.content
    logging.info("gpt_api cost: %s s, usage: %s", cost, response.usage)
    val = tools.extract_json_from_response(content)
    if not val:
        raise ValueError(f"extract_json_from_response failed: {content}")

    item['response'] = val
    return item


healux_good_star_ids = """
15b9011e-5cad-406f-b77c-e2969f5a4cfc
26d13fa3-f0e9-4ce9-b817-2df8a2d2ebc0
3220fc72-4790-4d64-bd00-6c87711bb969
40237ed9-93a1-4621-9e85-7af5d2707ee3
4157097e-5528-4c68-81a9-131f9285d87e
44308179-24de-410d-82a7-52989126bb5b
45b16261-6d80-4079-9948-2bb2afb32917
4f9c9b3b-edab-4a8f-8e4c-db6ee4a5dc8d
52afdd14-048a-42fc-9e0f-af1b25016c3e
658b565a-04a2-45fa-b59f-c919982747b9
691c0e5d-046c-4218-aaf2-d939f99be0ee
693383fd-ae0c-452a-ae86-54b28d4f7c5d
74133a77-e493-46ad-8cbf-4e1b609bc144
79698500-a2fd-4ce7-89d2-47a6700c88e4
824a08eb-60bc-49fa-b86c-43ba918e30e2
89e9b8b3-1168-460a-ae52-e498909dc83d
9bb8d270-9551-4d81-9b4d-4948fbfe170b
af8f2498-96fb-4be3-bae8-93669eb1fd24
bd2a236c-9b0d-405c-a91b-2fd452f049b3
c6955851-16fe-4f04-bf90-43eaef88fe06
de409919-0690-4ae9-b240-d16dbd9fd99c
e06e0119-73fc-4f28-9abe-08e2512f114f
e4ece7b8-4c97-4753-988e-8dfc9fa85496
ea433459-dcb1-43ca-8847-87fe779e9755
f2a606d6-2f41-4367-bb04-88756f9119b3"""

@script.command("extract_strategy")
def extract_strategy():
    healux_order_data = tools.load_jsonl("/data/shi/repos/light-data/data/healux_order_from_view.all.jsonl")
    healux_order_msc = tools.load_jsonl("/data/shi/repos/light-data/data/healux_order_msc.jsonl")
    order_id2msc = {i['order_id']: i['msc_dict'] for i in healux_order_msc}

    counter = Counter()
    data = []
    for i in healux_order_data:
        order_id = i['order_id']
        user_id, star_id, ts_ms = order_id.split("_")
        if star_id not in healux_good_star_ids:
            counter['star_id not in healux_good_star_ids'] += 1
            continue

        if i['is_robot'] != 0:
            counter['robot'] += 1
            continue

        if i['reason'] in ['用户质量差', '顾问服务差', '用户问题已解答']:
            counter[f"reason {i['reason']} != ?"] += 1
            continue
        if order_id not in order_id2msc:
            counter['not found order msc_dict'] += 1
            continue
        
        msc_dict = order_id2msc[order_id]
        if msc_dict[-1]['ts_ms'] - msc_dict[0]['ts_ms'] < 6 * 60 * 1000:
            counter['< 6 min'] += 1
            continue

        data.append(dict(
            order_id=order_id,
            msc_dict=order_id2msc[order_id],
        ))

    tools.rich_print_counter(counter)
    cprint(f"len healux_order_ids: {len(data)}")
    random.shuffle(data)
    for i in data[:1000]:
        msc_prompt = psychic_tool.build_xml_prompt_by_msc_dict(i['msc_dict'], only_msg=True)
        prompt = extract_template.format(msc_dict_with_user_add_credit=msc_prompt)
        i['prompt'] = prompt
    cprint("tasks: ", len(data))
    input('continue?')
    res = tools.execute_tasks_concurrently_for_item(data, request_openai_api, max_workers=5, append_path="./tmp/agent_extract_strategy_res.jsonl", append_time_str="%m%d")


if __name__ == "__main__":
    script()
