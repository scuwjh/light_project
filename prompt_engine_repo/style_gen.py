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
import concurrent.futures
import requests
from tqdm import tqdm, trange
from rich.console import Console
console = Console()


from pytools import tools, psychic_tool, gpt_api_provider


def send_fs_notify(msg="default msg.", title="通知"):

    resp = requests.post(
        "https://feishu.light-do.com/robot/markdown",
        json={
            "token": "8220440c-535b-4f1a-9bf0-937d6bb80068",
            "title": title,
            "content_md": msg,
        },
    )

    try:
        print(resp.text)
    except Exception as err:
        logging.exception(err)

    headers = {"Content-Type": "application/json"}
    data = {"msg_type": "markdown", "content": {"text": msg}}
    url = "https://open.feishu.cn/open-apis/bot/v2/hook/e66940d8-8cdd-4fe2-9647-80cbd793205d"
    try:
        _ = requests.post(url=url, json=data, headers=headers)
        print("send fs notify end.")
    except Exception:
        print("send feishu notify error.")

@click.group()
def script():
    pass

_original_command = click.Group.command

def custom_command(self, *args, **kwargs):
    def decorator(f):
        f = with_rich_exception(f)
        f = time_decorator(f)
        return _original_command(self, *args, **kwargs)(f)
    return decorator

click.Group.command = custom_command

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
                send_fs_notify(msg=msg, title=f"{func.__name__} 执行结束")
        except Exception as e:
            logging.exception(e)
        return result
    return wrapper

def make_sync(func):
    @functools.wraps(func)
    def wrapper(*args, **kwargs):
        return asyncio.run(func(*args, **kwargs))
    return wrapper

def load_jsonl(file_path, max_size=None):
    data = []
    with open(file_path, "r") as f:
        for line in f:
            data.append(json.loads(line))
            if max_size and len(data) >= max_size:
                break
    return data

def split_msgs(hist_lens, max_lens=60, min_lens=30, overlap=3):
    if hist_lens <= max_lens:
        return [[0, hist_lens-1]]
    num_segments = (hist_lens + max_lens - 1) // max_lens
    base_length = hist_lens // num_segments
    if base_length < min_lens:
        num_segments = hist_lens // min_lens
        if hist_lens % min_lens > 0:
            num_segments += 1
        base_length = hist_lens // num_segments
    extra = hist_lens % num_segments
    segments = []
    start = 0
    for i in range(num_segments):
        length = base_length + (1 if i < extra else 0)
        end = start + length - 1
        segments.append([max(0, start-overlap), end])
        start = end + 1
    return segments

from xml.etree import ElementTree as ET

def build_xml_prompt_by_msc_dict(msc_dict, bot_prefix="Advisor", user_prefix="User", only_order=False):

    conversation = ET.Element("conversation")
    for idx, msc in enumerate(msc_dict, start=1):
        role, content, is_easy = bot_prefix if not msc['from_user'] else "User", msc['text'], msc.get('is_easy', False)
        content = content.replace("\n", " ")
        message = ET.SubElement(conversation, "message", role=role)
        message.text = content
    val = ET.tostring(conversation, encoding='unicode')
    val = val.replace("<message", "\n<message")
    val = val.replace("</conversation>", "\n</conversation>")
    return val.strip()

http_bases = [
        'http://shiluan.space:18300/v1',
        'http://shiluan.space:18301/v1',
]

def vllm_model_info(base_url):
    base_url = base_url.strip("/")
    url = base_url + "/models"
    rsp = requests.get(url, verify=False)
    resp = rsp.json()
    model_info = resp.get('data', [{}])[0].get('id', '')
    return model_info

def check_http_base():
    for url in http_bases:
        try:
            model = vllm_model_info(url)
            print(url, model)
        except Exception as e:
            print(f"error: {e}")

@backoff.on_exception(backoff.expo, Exception, max_tries=10)
def req_style_desc_gen(item):
    user_prompt = item['prompt']
    if "role=\"Advisor" not in user_prompt:
        print("not found advisor content")
        return "NO_ADVISOR_CONTENT"
    from template.style_desc import system_template
    while True:
        try:
            base_url = random.choice(http_bases)
            model_info = vllm_model_info(base_url)
        except:
            logging.error("base_url %s error", base_url)
            time.sleep(random.randint(5, 20))
            continue
        break
    url = base_url + "/chat/completions"
    data = {
        "model": model_info,
        "messages": [
            {"role": "system", "content": "You are a helpful assistant. Your response should only be in english and no other language."},
            {"role": "user", "content": user_prompt.strip()}
        ],
        "temperature": 1,
        "enable_thinking": False,
    }
    try:
        res = requests.post(url, json=data, verify=False)
        val = res.json()['choices'][0]['message']['content']
    except Exception as e:
        print("error: ", e)
        raise e

    parsed_res = extract_res(val)
    item['result'] = parsed_res
    return item


@script.command("gen_group_by_advisor")
@click.option("--max_sentences", default=2000)
@click.option("--debug", default=True)
def gen_group_by_advisor(max_sentences, debug):
    file_path = "/tmp/release_bonus_data/v8/base_train.sum.v8.jsonl"
    from template.style_desc import system_template
    data = tools.load_jsonl(file_path, max_size=100 if debug else None)

    star_id2sentences = collections.defaultdict(list)
    for item in data:
        star_id = item['info']['star_id']
        for msc in item['conversation']:
            if msc['from_user']:
                continue
            star_id2sentences[star_id].append(msc['text'])
        
    @backoff.on_exception(backoff.expo, Exception, max_tries=10)
    def do(prompt):
        res, think = gpt_api_provider.request_gemini25_flash(prompt)
        parsed_res = extract_res(res)
        return parsed_res
    
    print(f"len(star_id2sentences): {len(star_id2sentences)}")
    star_id2style_descs = tools.load_json("./data/style_id2text_desc.json")

    tasks = []
    for star_id, sentences in tqdm(star_id2sentences.items()):
        if star_id in star_id2style_descs:
            continue
        random.shuffle(sentences)
        ss = ["Advisor: {}".format(i) for i in sentences[:max_sentences]]
        msc_join = "\n".join(ss)
        prompt = system_template.format(msc_prompt=msc_join)
        tasks.append(dict(star_id=star_id, prompt=prompt))
        # star_id2style_descs[star_id] = do(prompt)
    res = tools.execute_tasks_concurrently(tasks, "prompt", func=do, timeout=120, max_workers=5)
    for i in res:
        star_id2style_descs[i['star_id']] = i['result']

    tools.save2json(star_id2style_descs, "./data/style_id2text_desc.json")


@script.command("gen")
@click.option("--debug", default=True)
@click.option("--add_qwen3_nothink", default=True)
def gen(debug, add_qwen3_nothink):
    done_data = tools.load_jsonl("./data/corpus.style_desc.jsonl.0417")
    # done_pair_ids = tools.load_json("/tmp/style_desc_done_pair_ids.json")
    done_pair_ids = set([(i['info']['pair_id'], False) for i in done_data])

    file_path = "/tmp/release_bonus_data/v8/base_train.sum.v8.jsonl"
    from template.style_desc import system_template
    data = tools.load_jsonl(file_path, max_size=100 if debug else None)
    tasks = []
    for item in tqdm(data):
        pair_id = item['info']['pair_id']
        if (pair_id, item['info']['is_built_conversation']) in done_pair_ids and not debug:
            continue
        conversation = item['conversation']
        idxs = split_msgs(len(conversation), max_lens=40, min_lens=30)
        if not idxs:
            continue
        for s, e in idxs:
            msc_dict = conversation[s:e]
            msc_prompt = build_xml_prompt_by_msc_dict(msc_dict)
            prompt = system_template.format(msc_prompt=msc_prompt)
            if add_qwen3_nothink:
                prompt = prompt.strip() + "//no think"
            tasks.append(dict(
                pair_id=pair_id,
                is_built_conversation=item['info']['is_built_conversation'],
                start_idx=s,
                end_idx=e,
                last_text=msc_dict[-1]['text'],
                prompt=prompt,
            ))
        if len(tasks) > 10 and debug:
            break
    print(len(tasks))
    tools.display_distribution([i['end_idx']-i['start_idx'] for i in tasks])
    input("check distribution")

    tools.save2jsonl(tasks, "./data/style_desc_tasks.todo.jsonl", time_str="%m%d")
    return 

@script.command("do")
def do():

    path = tools.path_choose("./data/", "style_desc_tasks.todo.jsonl")
    tasks = tools.load_jsonl(path)

    check_http_base()
    for i in tasks[:3]:
        print(i['prompt'])
        res = req_style_desc_gen(i)
        print(res)
        input("check")

    input("Check tasks")
    res = tools.execute_tasks_concurrently_for_item(
        tasks, func=req_style_desc_gen, timeout=120, max_workers=20,
        append_path=path,
    )
    # tools.save2jsonl(res, "./data/style_desc_res.jsonl", add_timestamp=True)

@script.command("merge_desc")
def merge_desc():
    data_file_path = "./data/base.filter.sum.v7.jsonl"
    files = [
        './data/style_desc_res.jsonl.04170019',
         "./data/style_desc_res.jsonl.04111630",
         "./data/style_desc_res.jsonl.04112115.continue",
         "./data/style_desc_tasks.todo.jsonl.0520.05201200"
    ]
    result = []
    for path in files:
        result.extend(tools.load_jsonl(path))
    # check
    counter = collections.Counter()
    for i in tqdm(result):
        if isinstance(i, str):
            continue
        if "result"not in i and "parsed_res" in i and i['parsed_res']:
            i['result'] = i['parsed_res']
        try:
            if not i['result']:
                counter['not found result'] += 1
        except:
            import pdb;pdb.set_trace()
            pass
        counter['is_built'] += int(i.get('is_built_conversation', False))
    print(counter)
    input("check")

    # data = tools.load_jsonl(data_file_path)
    pair_id2style_descs = collections.defaultdict(list)
    for i in result:
        if isinstance(i, str):
            continue
        pair_id = i['pair_id']
        dels = ['prompt', 'pair_id']
        for k in dels:
            i.pop(k)
        pair_id2style_descs[pair_id].append(i)

    final_data = []
    max_end_idxs = []
    for pair_id, style_descs in pair_id2style_descs.items():
        style_descs.sort(key=lambda x: x['start_idx'])
        prev = style_descs[0]
        for i in range(1, len(style_descs)):
            item = style_descs[i]
            if not item['result']:
                item['result'] = prev['result']
            if item['start_idx'] > prev['end_idx']:
                item['start_idx'] =  prev['end_idx']
                counter['start_idx_gt_end_idx'] += 1
            prev = item
        max_end_idxs.append(prev['end_idx'])

        final_data.append(
            dict(
                info=dict(pair_id=pair_id),
                style_desc=style_descs,
            )
        )
    print(counter)
    tools.display_distribution(max_end_idxs)
    print(f"len(final_data) pairs: {len(final_data)}")
    tools.save2jsonl(final_data, "./data/corpus.style_desc.jsonl", time_str="%m%d")


def extract_res(res):
    keys = ["Personality Traits", "Language Style", "Response Content", "Overall Atmosphere"]
    if isinstance(res, str):
        extracted_data = {}
        for line in res.split('\n'):
            for key in keys:
                if line.startswith(key):
                    value = line[len(key) + 2:]  # +2 to account for ": "
                    extracted_data[key] = value.strip()
    else:
        extracted_data = res
    
    # 确保所有的key都在字典中
    if all(k in extracted_data for k in keys):
        # 检测每个value是否为全英文
        for value in extracted_data.values():
            if not value.isascii():
                print(res)
                raise ValueError("输入的res中有非英文字符")
        return extracted_data
    else:
        print(res)
        raise ValueError("输入的res缺少必要的键")

@script.command("continue")
def continue_gen():
    check_http_base()
    path = tools.path_choose("./data/", "style_desc_res")
    error_counter = collections.defaultdict(int)
    data = tools.load_jsonl(path)
    done_pair_ids = set()
    for i in data:
        pair_id = i['pair_id']
        done_pair_ids.add(pair_id)
        if not i['result'] and not i['parsed_res']:
            error_counter['not found res'] +=1
            continue
        try:
            i['parsed_res'] = extract_res(i['result'])
        except Exception as e:
            i['parsed_res'] = None
            continue

    todo_data = [i for i in data if not i['parsed_res']]
    done_data = [i for i in data if i['parsed_res']]
    print(f"len(todo_data): {len(todo_data)}")
    print(f"len(done_data): {len(done_data)}")
    print(error_counter)
    tools.save2json(done_pair_ids, "/tmp/style_desc_done_pair_ids.json")

    print("check todo data")
    input("check")
    todo_res = tools.execute_tasks_concurrently(todo_data, arg_key='prompt', func=req_style_desc_gen, timeout=120, max_workers=20)
    all_res = done_data + todo_res
    tools.save2jsonl(all_res, path+'.continue')


@script.command("merge_by_advisor")
def merge_by_advisor():
    pass

if __name__ == "__main__":
    script()
