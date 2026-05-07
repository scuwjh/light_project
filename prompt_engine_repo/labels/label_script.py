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
from label_studio_sdk import Client


from pytools.tools import cprint, console
from pytools import tools, psychic_tool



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
                tools.send_fs_notify(msg=msg, title=f"{func.__name__} 执行结束")
        except Exception as e:
            logging.exception(e)
        return result
    return wrapper

def make_sync(func):
    @functools.wraps(func)
    def wrapper(*args, **kwargs):
        return asyncio.run(func(*args, **kwargs))
    return wrapper

cacheed_msc_ids_file = "./tmp/msc_ids.inserted.cache.jsonl"
inserted_msc_ids = None

def insert_msc2platform(
    msc_dict: list[dict],
    msc_id: str,
    msc_end_msg: str = "[CHAT END]",
    url: str = "http://192.168.12.226:8601/api/v0/tag_server/task/insert_msc"
):

    if not msc_dict:
        cprint("msc_dict is empty !!")
        return
    global inserted_msc_ids
    if inserted_msc_ids is None:
        if os.path.exists(cacheed_msc_ids_file):
            inserted_msc_ids = set([i['id'] for i in tools.load_jsonl(cacheed_msc_ids_file)])
        else:
            inserted_msc_ids = set()
        
    if msc_id in inserted_msc_ids:
        return

    if len(msc_dict) == 0:
        return
    assert isinstance(msc_dict[0], dict)
    messages = [
        {
            "from_user": item['from_user'],
            "text": item['text'],
            "message_timestamp": item['ts_ms'],
            "msg_idx": msg_idx
        }
        for msg_idx, item in enumerate(msc_dict)
    ]
    last_message_timestamp = msc_dict[-1]['ts_ms']
    if msc_end_msg is not None:
        end_msg = {
            "from_user": False,
            "text": msc_end_msg,
            "message_timestamp": last_message_timestamp + 1,
        }
        messages.append(end_msg)
    response = requests.post(url, json={"messages": messages, "msc_id": msc_id})
    response.raise_for_status()
    tools.append2jsonl(dict(id=msc_id), cacheed_msc_ids_file)
    return response.status_code


"""
tag_type: 标签类型，对应的是平台中的标签类型，目前支持的标签类型有：

"dpo": 对话标注, pair形式的标注, 用户可以在两个之间。注意：这种模式下面只支持两个candidates，candidates里面内容没有限制，在dpo标注场景下面就是chosen和reject
"rule-base": 一种可以进行多选，用户可以在多个选项里面选择、取消。注意：这种模式下面candidates里面内容和数量没有限制
"reward": 针对reward场景p、m、 n标注。注意：这种模式下面candidates必须是设置成["p", "m", "n"]

target_msg_idx: 标注点，对应的是平台中对msc_id对应的对话的标注点，这一个点以上的对话部分，一版我们理解成为context，也就是msc[:target_msg_idx]。
to_context: 参数仅仅在rule-base模式下面生效，代表是否针对context进行标注。 False - 标注在前端会展示response，True - 标注在前端不展示response。
description: 对应的一条描述，所有模式可用，可以任意编辑。
candidates: 候选，对应的标注候选项。
tag_dataset_id: 标签数据集id，对应这条tag的id，一般不需要因为有msc_id+target_msg_idx一般足够了。
response_text_content: 只对reward模式生效，代表对当前context下面的一个response进行标注。
labels: 预标注结果，所有模式可用，必须对应candidates中选项，可以设置为空，这个预标注将会在前端中展示出来。
"""

inserted_tag_msc_ids_file = "./tmp/tag_msc_ids.inserted.cache.jsonl"
inserted_tag_msc_ids = None


LABEL_STUDIO_URL = 'http://192.168.12.228:8080'
API_KEY = 'a7609b112daeebc7d7c1cb30c92e118d4853e9e8'
PROJECT_TYPE = {
    'basic': 0,
    'blind': 1,
}

def insert_tag_data(msc_id: str, tag_list: list[dict], project_name: str, user_name: str):
    global inserted_tag_msc_ids
    if inserted_tag_msc_ids is None:
        if os.path.exists(inserted_tag_msc_ids_file):
            inserted_tag_msc_ids = set([i['msc_id'] + "_" + i['project_name'] for i in tools.load_jsonl(inserted_tag_msc_ids_file)])
        else:
            inserted_tag_msc_ids = set()

    if "shiluan" not in msc_id:
        msc_id = msc_id + "_shiluan"
    if msc_id + "_" + project_name in inserted_tag_msc_ids:
        return 0

    if len(tag_list) <= 1:
        return 0

    task_dict = dict(
        project_name=project_name,
        user_name=user_name,
        task_item_list=[
            {
                'target_msc_id': msc_id,
                'tag_item_list': tag_list
            }
        ],
    )
    # user_name_idx = (user_name_idx + 1) % len(user_name_list)
    res = requests.post(
        url="http://192.168.12.226:8601/api/v0/tag_server/task/insert_task",
        json=task_dict
    )
    if res.status_code != 200 or res.json().get('status') != "success":
        cprint(res.text)
    tools.append2jsonl(dict(msc_id=msc_id, project_name=project_name), inserted_tag_msc_ids_file)
    return 1

@script.command("es_pvp_dpo")
@click.option("--debug", is_flag=True)
@click.option("--max_size", type=int)
def insert_es_pvp_dpo_data(debug: bool, max_size: int):
    # user_name_list = ['QinWen', 'PengKe', 'YangWenMing']

    sft_data_path = "/data2/public/data/sft_data.sum.v8.1.jsonl"
    sft_data = tools.load_jsonl(sft_data_path, max_size=10000 if debug else None)
    pair_id2conv = {}
    for i in sft_data:
        pair_id2conv[i['info']['pair_id']] = i['conversation']

    if not debug:
        input("debug mode is false, please confirm")
    data = tools.load_jsonl("/tmp/shiluan_gen_tasks/es_reply_pvp_tasks.single.jsonl.0616.done", max_size=1000 if debug else 100000)
    random.shuffle(data)
    # user_name_list = ["ShiLuan"]
    user_name_list = ["ChenShiBei", "YangWenMing"] if not debug else ["ShiLuan"]
    user_name_idx = 0
    unique_id2tag_list = collections.defaultdict(list)
    all_rank = Counter([i['res']['rank'] for i in data])
    cprint("all_rank counter: ", all_rank)
    input("continue?")
    for item in tqdm(data):
        # msc_id = item['info']['pair_id']+'shiluan'
        if item['res']['rank'] == "A=B":
            continue
        grades = [item['res']['grade_A'], item['res']['grade_B']]
        if len(set(grades)) == 1 and grades[0].lower() == "bad":
            continue
        unique_id = item['info']['pair_id'] + "_" + str(item['sample']['msg_idx'])
        pair_id = item['info']['pair_id']
        if pair_id not in pair_id2conv:
            continue
        tag_lists = []
        obj = dict(
            tag_type='dpo',
            target_msg_idx=item['sample']['msg_idx'],
            to_context=False,
            description="回复策略: " + item['now_strategy']['Strategy'] + "\n" + "模型判定理由: " + item['res']['reason'] + "\n" + "模型判定分数: " + str(grades),
            # description="回复策略: " + item['now_strategy']['Strategy'] + "<br>" + "模型判定理由: " + item['res']['reason'] + "<br>" + "模型判定分数: " + str(grades),
            candidates=[item['text_group'][0], item['text_group'][1]],
            tag_dataset_id=unique_id,
            response_text_content="",
            labels=[item['text_group'][0] if item['res']['rank'] == "A>B" else item['text_group'][1]]
        )
        tag_lists.append(obj)
        unique_id2tag_list[unique_id].append(obj)

    input("continue to insert label data?")
    added_count = 0
    for unique_id, tag_list in tqdm(unique_id2tag_list.items(), total=max_size):
        tag_list = tag_list[:10]
        pair_id, msg_idx = unique_id.split("_")
        insert_msc2platform(pair_id2conv[pair_id], pair_id + "_shiluan_dpo")
        added = insert_tag_data(
            msc_id=pair_id + "_shiluan_dpo",
            tag_list=tag_list,
            project_name='shiluan_test_insert' if debug else "es_dpo_v0",
            user_name=user_name_list[user_name_idx],
        )
        user_name_idx = (user_name_idx + 1) % len(user_name_list)
        if debug and added:
            break
        added_count += added
        if added_count >= max_size:
            break


@script.command("es_dpo_pair_by_elo")
@click.option("--debug", is_flag=True)
def insert_es_dpo_pair_by_elo(debug: bool):
    if not debug:
        input("debug mode is false, please confirm")
    data = tools.load_jsonl("./tmp/es_dpo_pair_by_elo.jsonl", max_size=1000 if debug else None)
    sft_data_path = "/data2/public/data/sft_data.sum.v8.1.jsonl"
    sft_data = tools.load_jsonl(sft_data_path)
    pair_id2conv = {}
    for i in sft_data:
        pair_id2conv[i['info']['pair_id']] = i['conversation']
    user_name_list = ["ChenShiBei", "YangWenMing"] if not debug else ["ShiLuan"]
    user_name_idx = 0
    for item in tqdm(data):
        pair_id = item['pair_id']
        if pair_id not in pair_id2conv:
            cprint("pair_id not in pair_id2conv: ", pair_id)
            continue
        msg_id = item['msg_id']
        strategy = item['strategy']
        tag_list = []
        for pairs in item['dpo_pairs']:
            tag_list.append(dict(
                tag_type='dpo',
                target_msg_idx=msg_id,
                to_context=False,
                description=f"回复策略: {strategy}",
                candidates=pairs,
                tag_dataset_id=f"{pair_id}_{msg_id}_{strategy}",
                response_text_content="",
                labels=[pairs[0]],
            ))
        insert_msc2platform(pair_id2conv[pair_id], pair_id + "_shiluan_dpo")
        added = insert_tag_data(
            msc_id=pair_id + "_shiluan_dpo",
            tag_list=tag_list,
            project_name='shiluan_test_insert' if debug else "es_dpo_v0_by_elo",
            user_name=user_name_list[user_name_idx],
        )
        user_name_idx = (user_name_idx + 1) % len(user_name_list)
        if debug and added:
            break


@script.command("insert_dpo_to_check_common")
@click.option("--path")
@click.option("--debug", default=False)
@click.option("--max_size", type=int)
@click.option("--project_name", type=str)
def insert_dpo_to_check_common(path, debug, max_size, project_name):
    data = tools.load_jsonl(path, max_size=100000 if debug else max_size*20)
    user_name_list = ["HuaXue"] if not debug else ["ShiLuan"]
    user_name_idx = 0
    total_added = 0
    random.shuffle(data)
    for i in tqdm(data, total=max_size):
        if 'pair_id' not in i['info']:
            pair_id = psychic_tool.convert_order_id2pair_id(i['info']['order_id'])
        else:
            pair_id = i['info']['pair_id']

        tag_list = []
        for j in i['dpo_samples']:
            if not j['dpo_pairs']:
                continue
            for k in j['dpo_pairs']:
                tag_list.append(dict(
                    tag_type='dpo',
                    target_msg_idx=j['msg_idx'],
                    to_context=False,
                    description="CTX采样原因: " + j['sample_reason'] + " | pair 类型: " + k['pair_type'],
                    candidates=[k['chosen'], k['rejected']],
                    tag_dataset_id=f"{pair_id}_{j['msg_idx']}",
                    response_text_content="",
                    labels=[k['chosen']],
                ))
        if not tag_list:
            continue
        insert_msc2platform(i['conversation'], pair_id + "_shiluan_dpo")
        added = insert_tag_data(
            msc_id=pair_id + "_shiluan_dpo",
            tag_list=tag_list,
            project_name='shiluan_test_insert' if debug else project_name,
            user_name=user_name_list[user_name_idx],
        )
        user_name_idx = (user_name_idx + 1) % len(user_name_list)
        if debug and added:
            break
        total_added += added
        if total_added >= max_size:
            break

@script.command("check_es_dpo_data")
@click.option("--debug", default=False)
@click.option("--max_size", type=int)
@click.option("--only_gender_error", default=False)
def check_es_dpo_data(debug, max_size, only_gender_error):
    path = "./release_data/es_dpo_data.v0.jsonl"
    data = tools.load_jsonl(path, max_size=1000 if debug else max_size*100)
    user_name_list = ["ChenShiBei", "YangWenMing"] if not debug else ["ShiLuan"]
    user_name_idx = 0
    total_added = 0
    random.shuffle(data)
    for i in tqdm(data):
        pair_id = i['info']['pair_id']
        tag_list = []
        for j in i['dpo_samples']:
            if not j['dpo_pairs']:
                continue
            for k in j['dpo_pairs']:
                if 'gender error' not in k['pair_type'] and only_gender_error:
                    continue
                tag_list.append(dict(
                    tag_type='dpo',
                    target_msg_idx=j['msg_idx'],
                    to_context=False,
                    description=j['instruction'] + "dpo类型: " + k['pair_type'],
                    candidates=[k['chosen'], k['rejected']],
                    tag_dataset_id=f"{pair_id}_{j['msg_idx']}_{j['instruction']}",
                    response_text_content="",
                    labels=[k['chosen']],
                ))
        if not tag_list:
            continue
        insert_msc2platform(i['conversation'], pair_id + "_shiluan_dpo")
        added = insert_tag_data(
            msc_id=pair_id + "_shiluan_dpo",
            tag_list=tag_list,
            project_name='shiluan_test_insert' if debug else "es_dpo v0 0618 | 修正版 | 性别错误专项",
            user_name=user_name_list[user_name_idx],
        )
        user_name_idx = (user_name_idx + 1) % len(user_name_list)
        if debug and added:
            break
        total_added += added
        if total_added >= max_size:
            break

@script.command("export_dpo_task_stat")
@click.option("--project_id", type=int)
@click.option("--debug", is_flag=True)
def export_dpo_task_stat(project_id: int, debug: bool):
    prefix_url = "http://192.168.12.226:8601/api/v0/tag_server"
    get_msc_data = False
    tag_result = []

    page = 0
    print(f"get tag result from {prefix_url}")
    counter = Counter()
    tag_msc_id_and_msg_idx = set()
    while(True):
        response = requests.get(f"{prefix_url}/task/get_tag_task_result?project_id={project_id}&page={page}")
        result_item = response.json()
        if len(result_item["data"]) == 0:
            break
        tag_result.extend(result_item["data"])
        total_page = result_item["total_page"]
        print(f"processed: {page}/{total_page}")
        page += 1
        if debug:
            break
    for i in tag_result:
        msc_id_msg_idx = i['target_msc_id'] + "_" + str(i['target_msg_idx'])
        tag_msc_id_and_msg_idx.add(msc_id_msg_idx)
        if len(i['user_labels']) == 1 and i['user_labels'][0] == i['model_labels'][0]:
            counter['正确'] += 1
        elif len(i['user_labels']) == 1 and i['user_labels'][0] != i['model_labels'][0]:
            counter['错误'] += 1
        elif len(i['user_labels']) == 2:
            counter['模糊'] += 1
        else:
            continue
            counter['其他'] += 1
    # cprint(counter)
    tools.rich_print_counter(counter, title=f"Project_id {project_id} 标签统计")
    cprint("标注的CTX数量: ", len(tag_msc_id_and_msg_idx))
    return 



@script.command('label_studio_import') 
@click.option("--title", type=str)
@click.option("--desc", type=str)
@click.option("--data_type", type=str) # reward , dpo
@click.option("--data_path", type=str)
@click.option("--max_size", type=int, default=100)
@click.option("--project_id", type=int, default=0)
def label_studio_import(title, desc, data_type, data_path, max_size, project_id):

    PROJECT_TYPE = {
        'basic': 0,
        'blind': 1,
    }

    data_list = tools.load_jsonl(data_path)
    data_list = data_list[:max_size]

    project_type = PROJECT_TYPE['basic']

    # 创建新task
    if project_id == 0:
        project_id = create_new_project(title, desc, data_type, project_type)
    
    # 导入到已有的task
    import_tasks_batch_to_label_studio(project_id, data_list) 
    return

def create_new_project(
        title, description, data_type, project_type, target_user_id=0
    ):
    if data_type == 'dpo':
        label_config_xml ='''
        <View>
          <Paragraphs name="prg" value="$msc_list" layout="dialogue"/>

           
            <View>
             <Choices name="ctx_error" toName="prg" required="false" choice="single" showInline="true">
               <Choice value="ctx_error" style="background-color: #FFF0F5; "/>
             </Choices>           
           
          	  <Header value="$pair_type_0"/>
              <Choices name="pair_0" toName="prg" required="false" choice="multiple" showInline="true">
                <Choice value="$chosen_0"/>
                <Choice value="$rejected_0"/>
              </Choices>

              <Header value="$pair_type_1"/>
              <Choices name="pair_1" toName="prg" required="false" choice="multiple" showInline="true">
                <Choice value="$chosen_1"/>
                <Choice value="$rejected_1"/>
              </Choices>

              <Header value="$pair_type_2"/>
              <Choices name="pair_2" toName="prg" required="false" choice="multiple" showInline="true">
                <Choice value="$chosen_2"/>
                <Choice value="$rejected_2"/>
              </Choices>

              <Header value="$pair_type_3"/>
              <Choices name="pair_3" toName="prg" required="false" choice="multiple" showInline="true">
                <Choice value="$chosen_3"/>
                <Choice value="$rejected_3"/>
              </Choices>

              <Header value="$pair_type_4"/>
              <Choices name="pair_4" toName="prg" required="false" choice="multiple" showInline="true">
                <Choice value="$chosen_4"/>
                <Choice value="$rejected_4"/>
              </Choices> 

              <Header value="$pair_type_5"/>
              <Choices name="pair_5" toName="prg" required="false" choice="multiple" showInline="true">
                <Choice value="$chosen_5"/>
                <Choice value="$rejected_5"/>
              </Choices>

              <Header value="$pair_type_6"/>
              <Choices name="pair_6" toName="prg" required="false" choice="multiple" showInline="true">
                <Choice value="$chosen_6"/>
                <Choice value="$rejected_6"/>
              </Choices>

              <Header value="$pair_type_7"/>
              <Choices name="pair_7" toName="prg" required="false" choice="multiple" showInline="true">
                <Choice value="$chosen_7"/>
                <Choice value="$rejected_7"/>
              </Choices>

              <Header value="$pair_type_8"/>
              <Choices name="pair_8" toName="prg" required="false" choice="multiple" showInline="true">
                <Choice value="$chosen_8"/>
                <Choice value="$rejected_8"/>
              </Choices>

              <Header value="$pair_type_9"/>
              <Choices name="pair_9" toName="prg" required="false" choice="multiple" showInline="true">
                <Choice value="$chosen_9"/>
                <Choice value="$rejected_9"/>
              </Choices>

             <Header value="$pair_type_10"/>
              <Choices name="pair_10" toName="prg" required="false" choice="multiple" showInline="true">
                <Choice value="$chosen_10"/>
                <Choice value="$rejected_10"/>
              </Choices>

             <Header value="$pair_type_11"/>
              <Choices name="pair_11" toName="prg" required="false" choice="multiple" showInline="true">
                <Choice value="$chosen_11"/>
                <Choice value="$rejected_11"/>
              </Choices>


            </View>

        </View>
        '''
    elif data_type == 'reward':
        label_config_xml = '''
        <View>
              <Paragraphs name="prg" value="$msc_list" layout="dialogue"/>

                <View>
                <Choices name="ctx_error" toName="prg" required="false" choice="single" showInline="true">
                    <Choice value="ctx_error" style="background-color: #FFF0F5; "/>
                </Choices>

                  <Header value="$text_0"/>
                  <Choices name="text_0" toName="prg" required="false" choice="single" showInline="true">
                    <Choice value="p"/>
                    <Choice value="m"/>
                    <Choice value="n"/>
                  </Choices>


              	  <Header value="$text_1"/>
                  <Choices name="text_1" toName="prg" required="false" choice="single" showInline="true">
                    <Choice value="p"/>
                    <Choice value="m"/>
                    <Choice value="n"/>
                  </Choices>

                  <Header value="$text_2"/>
                  <Choices name="text_2" toName="prg" required="false" choice="single" showInline="true">
                    <Choice value="p"/>
                    <Choice value="m"/>
                    <Choice value="n"/>
                  </Choices>

                  <Header value="$text_3"/>
                  <Choices name="text_3" toName="prg" required="false" choice="single" showInline="true">
                    <Choice value="p"/>
                    <Choice value="m"/>
                    <Choice value="n"/>
                  </Choices>

                  <Header value="$text_4"/>
                  <Choices name="text_4" toName="prg" required="false" choice="single" showInline="true">
                    <Choice value="p"/>
                    <Choice value="m"/>
                    <Choice value="n"/>
                  </Choices> 

                  <Header value="$text_5"/>
                  <Choices name="text_5" toName="prg" required="false" choice="single" showInline="true">
                    <Choice value="p"/>
                    <Choice value="m"/>
                    <Choice value="n"/>
                  </Choices>


                </View>

            </View>
        '''
    else:
        print('datatype 不匹配')
        return
    
    json = {
        "title": title,
        "label_config": label_config_xml,
        "description": description,
        "is_public": True, 
    } 
    if project_type == PROJECT_TYPE['blind']:
        json['project_type'] = project_type
        json['target_user_id'] = target_user_id
       
    response = requests.post(
        f'{LABEL_STUDIO_URL}/api/projects/',
        headers={'Authorization': f'Token {API_KEY}'}, 
        json=json
    )
    project_id = response.json()['id']
    return project_id

def import_tasks_batch_to_label_studio(project_id, data):
    response = requests.post(
        f'{LABEL_STUDIO_URL}/api/projects/{project_id}/import',
        headers={'Authorization': f'Token {API_KEY}'}, 
        json=data
    )
    if response.status_code != 200:
        logging.error(f"import tasks to label studio failed, status code: {response.status_code}, error: {response.text}")
        return
    resp = response.json()
    return resp

if __name__ == "__main__":
    script()
