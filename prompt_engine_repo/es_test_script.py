import re
import os
import sys
import json
import time
import click
import shutil
import datetime
import backoff
from collections import Counter
import random
import asyncio
import logging
import collections
import functools
import itertools
from functools import partial
from copy import deepcopy
import traceback


import requests
from tqdm import tqdm, trange
from sklearn.metrics.pairwise import cosine_similarity


from pytools.cli import script, make_sync
from pytools.tools import cprint, console
from pytools import tools, psychic_tool, gen_utils


@backoff.on_exception(backoff.expo, Exception, max_tries=3)
def gen_es_reply(url, msc_for_gen, reward_url="http://192.168.12.225:52675/api/v0/chat_rerank/", n=3, depth=None, predict_lines = None):
    """
    depth: 策略路径是否自动拼接的最大长度, 默认全部拼接输出
    n: 输出几个策略路径
    predict_lines: 直接用传入的策略，而不是调用API生成一个
    """
    req = dict(
        msgs=msc_for_gen,
        log_id="test_es_api",
        user_id='test_user_id',
        star_id="test_es_api",
        star_name="test_es_api",
        style_id="test_es_api",
    )
    if predict_lines is None:
        predict_url = url + "/predict"
        resp = requests.post(predict_url, json=req).json()
        predict_lines = resp['all_predicts']
        if len(predict_lines) <= 5:
            cprint("len(predict_lines): ", len(predict_lines), style='red')
        if len(predict_lines) < 2:
            raise ValueError("predict_lines len must be greater than 1")
        predict_model_info = resp['model_info']
    else:
        predict_model_info = '?'

    groups = []
    for predict_line in predict_lines:
        msc_dict_copy = deepcopy(msc_for_gen)
        line_texts = []
        for idx in range(depth or len(predict_line)):
            req_dict = deepcopy(req)
            req_dict['predicts'] = predict_line[idx:]
            req_dict['msgs'] = msc_dict_copy
            res = requests.post(url, json=req_dict)
            res.raise_for_status()
            reply_response = res.json()
            texts = [i['text'] for i in reply_response['msgs']]
            ranked_texts = gen_utils.rerank_reply_texts(msc_for_gen, texts, url=reward_url, conversation_stage=1)
            line_texts.append(dict(
                predict_line=predict_line[idx],
                texts=ranked_texts,
            ))
            msc_dict_copy.append(dict(from_user=False, text=ranked_texts[0], ts_ms=msc_dict_copy[-1]['ts_ms']+1))
            reply_model_info = reply_response['model_info']
        groups.append(dict(replys=line_texts, predicts=predict_line))
    return dict(
        groups=groups,
        predict_model_info=predict_model_info,
        reply_model_info=reply_model_info,
    )


def user_last_question_is_repeat_require(msc_dict):
    # 用户最后一句话是提问，并且是重复的提问
    user_msgs = [i['text'] for i in msc_dict][::-1]
    if not tools.sentence_is_question(user_msgs[0]):
        return False
    encode_model = tools.load_or_get_encode_model()
    msg_embeds = encode_model.encode(user_msgs, show_progress_bar=False)
    first_vec = msg_embeds[0].reshape(1, -1)          # (1, dim)
    other_vecs = msg_embeds[1:]                       # (n-1, dim)
    sims = cosine_similarity(first_vec, other_vecs)[0]
    repeat_threshold = 0.85
    if any(sim > repeat_threshold for sim in sims):
        return True
    return False


# ES 测试集跑
# path = "./data/es_model_panel_predict_testset.jsonl.1117"
# format_type = 'es_panel' # 自动评估平台上弄的
# path = "./tmp/ls_ctx_export_daily_check_filter.1229_1229.jsonl"
# format_type = 'ls_ctx' # 自动评估平台上弄的

@script.command('run_es_test_case_for_check')
@click.option("--debug", is_flag=True, help="调试模式,仅处理第一条数据")
@click.option("--path", default="./tmp/ls_ctx_export_daily_check_filter.1229_1229.jsonl", help="测试数据文件路径")
@click.option("--format_type",
              type=click.Choice(['es_collection', 'es_panel', 'ls_ctx']),
              default='ls_ctx',
              help="数据格式类型: es_collection(平台收集) | es_panel(评估平台) | ls_ctx(Label Studio导出)")
@click.option("--es_api",
              multiple=True,
              default=['http://192.168.12.226:9112/api/v0/es_suggest'],
              help="ES API地址,可多次指定")
@click.option("--max_workers", default=5, type=int, help="并发worker数量")
@click.option("--timeout", default=60, type=int, help="单个任务超时时间(秒)")
@click.option("--output_path", default="./tmp/es_testset_run_results.jsonl", help="输出文件路径")
def run_es_test_case_for_check(debug, path, format_type, es_api, max_workers, timeout, output_path):
    """
    运行 ES 测试集检查

    支持三种数据格式:
    - es_collection: 平台收集的 badcase 数据
    - es_panel: 自动评估平台数据
    - ls_ctx: Label Studio 导出的标注数据

    示例:
        # 使用默认配置
        python es_test_script.py run_es_test_case_for_check

        # 指定多个 API 和自定义并发数
        python es_test_script.py run_es_test_case_for_check \
            --es_api http://192.168.12.226:9111/api/v0/es_suggest \
            --es_api http://192.168.12.226:9112/api/v0/es_suggest \
            --max_workers 10

        # 调试模式
        python es_test_script.py run_es_test_case_for_check --debug
    """
    # 转换为列表
    es_apis = list(es_api)

    def es_pannel_task_wapper(item):
        final_res = []
        api_responses = []
        for api in es_apis:
            res = gen_es_reply(api, item['msc_list'])
            api_responses.append(res)

        final_res.append(dict(
            order_id=item.get('order_id', '?'),
            msc_dict=item['msc_list'],
            msg_idx=len(item['msc_list']),
            api_responses=api_responses,
            badcase_info=item['now_strategy'],
        ))
        return final_res

    def ls_ctx_task_wapper(item):
        """
        处理 ls_ctx 格式的数据
        使用文件中已有的 predict_lines,不请求新的 predict
        """
        final_res = []
        msg_idx = item.get('msg_idx')
        msc_dict = item['msc_dict'][:msg_idx] if msg_idx else item['msc_dict']

        # predict_lines 保持字典格式,但需要 strip label 中的空格
        predict_lines_raw = item.get('predict_lines', [])
        cleaned_predicts = [
            {'label': p['label'].strip(), 'strategy': p['strategy'].strip()}
            for p in predict_lines_raw
        ]
        predict_lines = [cleaned_predicts]  # 包装成二维列表

        # 跳过空标签
        if not cleaned_predicts or not cleaned_predicts[0]['label']:
            return []

        api_responses = []
        for api in es_apis:
            # 使用已有的 predict_lines,不请求新的
            res = gen_es_reply(api, msc_dict, predict_lines=predict_lines)
            api_responses.append(res)

        # 构建 badcase_info
        badcase_info = {
            '问题类型': item.get('问题类型', []),
            'model_id': item.get('model_id', ''),
            'ls_link': item.get('ls_link', ''),
            'origin_text': item.get('text_0', ''),
        }

        final_res.append(dict(
            order_id=item.get('order_id', '?'),
            msc_dict=msc_dict,
            msg_idx=msg_idx,
            api_responses=api_responses,
            badcase_info=badcase_info,
        ))
        return final_res

    def task_wapper(item):
        """处理 es_collection 格式的数据"""
        conv = item['conversation']
        final_res = []
        for msg_idx, badcase_info in item['msg_idx2badcase_info'].items():
            api_responses = []
            for api in es_apis:
                msg_idx = int(msg_idx)
                msc_dict = conv[:msg_idx]
                res = gen_es_reply(api, msc_dict)
                api_responses.append(res)

            final_res.append(dict(
                order_id=item.get('order_id', '?'),
                msc_dict=msc_dict,
                msg_idx=msg_idx,
                api_responses=api_responses,
                badcase_info=badcase_info,
            ))
        return final_res

    # 加载数据
    data = tools.load_jsonl(path)
    cprint(f"\n>> 数据加载: 总计 {len(data)} 条", style='green')

    # 数据预处理
    if format_type == "es_panel":
        # 对 es_panel 格式去重
        prompt_set = set()
        filter_data = []
        for i in data:
            prompt_key = str(i['msc_list'])
            if prompt_key not in prompt_set:
                prompt_set.add(prompt_key)
                filter_data.append(i)
        data = filter_data
        cprint(f">> 数据去重: es_panel 格式去重后保留 {len(data)} 条", style='cyan')

    # 选择对应的 task_wapper 函数
    if format_type == 'es_panel':
        func = es_pannel_task_wapper
    elif format_type == 'ls_ctx':
        func = ls_ctx_task_wapper
    else:
        func = task_wapper

    # 调试模式: 只处理第一条数据
    if debug:
        cprint("\n>> 调试模式: 仅处理第一条数据", style='red')
        res = func(data[0])
        cprint(">> 调试结果:", style='cyan')
        import json
        print(json.dumps(res, indent=2, ensure_ascii=False)[:1000])
        import pdb
        pdb.set_trace()
        return

    # 正式运行: 并发处理所有数据
    cprint(f"\n>> 开始处理: 使用 {max_workers} 个 worker 并发处理...", style='green')
    tools.execute_tasks_concurrently_for_item(
        data,
        func=func,
        timeout=timeout,
        max_workers=max_workers,
        append_path=output_path,
    )


@script.command("run_again_for_exist_test_case")
@click.option("--filter_single_predict", default=True) # 过滤策略链路只有单独路径的情况
@click.option("--file_path", default="./tmp/es_testset_run_results.jsonl.1215", help="测试结果文件路径")
@click.option("--es_api", default="http://192.168.12.226:9111/api/v0/es_suggest", help="ES API地址")
@click.option("--debug", is_flag=True, default=False)
def run_again_for_exist_test_case(filter_single_predict, file_path, es_api, debug):
    """
    重新对已有测试用例使用新的reply模型,但保持相同的predict策略
    用于对比不同reply模型在同一predict策略下的表现差异
    """
    # 读取测试结果
    data = tools.load_jsonl(file_path, max_size=100 if debug else None)
    cprint(f"加载测试数据: {len(data)} 条", style='cyan')

    # ES API地址列表
    es_apis = [es_api] if isinstance(es_api, str) else es_api

    tasks = []
    counter = Counter()

    for item in data:
        msc_dict = item['msc_dict']

        # 从原有的api_responses中提取predict_lines
        for api_response in item.get('api_responses', []):
            for group in api_response.get('groups', []):
                predict_line = group.get('predicts', [])

                # 过滤单路径
                if filter_single_predict and len(predict_line) <= 1:
                    counter['filtered_single_predict'] += 1
                    continue

                tasks.append(dict(
                    order_id=item.get('order_id'),
                    msc_dict=msc_dict,
                    msg_idx=item.get('msg_idx'),
                    predict_lines=[predict_line],  # 使用原有的predict路径
                    badcase_info=item.get('badcase_info', {}),
                    old_api_responses=item.get('api_responses', []),  # 保存旧的结果
                ))
                counter['added_tasks'] += 1
                break  # 每个api_response只取第一个group

        if debug and tasks:
            break

    tools.rich_print_counter(counter)
    cprint(f"总任务数: {len(tasks)}", style='green')

    if not tasks:
        cprint("没有任务需要执行!", style='red')
        return

    def task_wrapper(task_item):
        api_responses = []
        for api in es_apis:
            predict_lines_to_pass = task_item['predict_lines'][0]
            res = gen_es_reply(
                api,
                task_item['msc_dict'],
                predict_lines=[predict_lines_to_pass]  # 再包一层列表
            )
            api_responses.append(res)


        # 扁平化输出结构，便于对比
        predicts = task_item['predict_lines'][0]  # 使用的策略

        # 收集所有模型的回复
        replys = []

        # 添加旧模型的回复
        for old_resp in task_item.get('old_api_responses', []):
            if old_resp.get('groups'):
                # 收集连续的回复（保留所有策略步骤的回复列表）
                reply_texts = []
                for reply_item in old_resp['groups'][0]['replys']:
                    reply_texts.append(reply_item['texts'][0])

                replys.append({
                    'reply_texts': reply_texts,  # 回复列表，保持分离
                    'model_id': old_resp.get('reply_model_info', 'unknown'),
                    'source': 'old'
                })

        # 添加新模型的回复
        for new_resp in api_responses:
            if new_resp.get('groups'):
                # 收集连续的回复（保留所有策略步骤的回复列表）
                reply_texts = []
                for reply_item in new_resp['groups'][0]['replys']:
                    reply_texts.append(reply_item['texts'][0])

                replys.append({
                    'reply_texts': reply_texts,  # 回复列表，保持分离
                    'model_id': new_resp.get('reply_model_info', 'unknown'),
                    'source': 'new'
                })

        return dict(
            order_id=task_item['order_id'],
            msg_idx=task_item['msg_idx'],
            msc_dict=task_item['msc_dict'],
            predicts=predicts,
            replys=replys,
            badcase_info=task_item['badcase_info'],
        )

    # 根据是否debug选择不同的输出路径
    save_path = "/tmp/es_testset_rerun_debug.jsonl" if debug else "./tmp/es_testset_rerun_results.jsonl"

    tools.execute_tasks_concurrently_for_item(
        tasks,
        func=task_wrapper,
        timeout=60,
        max_workers=5,
        append_path=save_path,
    )


# 催单ctx下的 es的回复
@script.command()
@click.option("--debug", is_flag=True)
def run_add_time_ctx_es_reply(debug):
    path = '/data/shi/repos/light-data/tmp/robot_ctx_which_contain_add_time.jsonl.1113'
    save_path = "./tmp/es_reply_robot_add_time_ctx.jsonl"
    done_ids = set()
    if os.path.exists(save_path):
        for item in tools.load_jsonl(save_path):
            done_ids.add(item['order_id'] + str(item['update_at']))

    data = tools.load_jsonl(path, max_size=1000 if debug else None)
    data = [i for i in data if i['order_id'] + str(i['update_at']) not in done_ids]
    cprint("after filter done tasks, len(data): ", len(data))
    input('check')

    url = 'http://192.168.12.226:2111/api/v0/es_suggest'
    def task_wapper(item):
        # 催单的ctx, msg+idx+1 才能把催单的ctx那句消息加进去
        item['msg_idx'] = item['msg_idx'] + 1
        msc_dict = item['msc_dict'][:item['msg_idx']]
        res = gen_es_reply(url, msc_dict, depth=1)
        item['api_responses'] = res
        return item

    # res = task_wapper(data[0])
    # import pdb;pdb.set_trace()

    tools.execute_tasks_concurrently_for_item(
        data, func=task_wapper, timeout=60, max_workers=10, append_path=save_path, append_time_str="")


# 把es测试集跑的结果导入到label studio 标注
@script.command()
def format_es_testset_result_for_label():
    path = tools.path_choose("./tmp", 'es_testset_run_results')
    final_res = []
    model_infos = []
    counter = Counter()
    data = tools.load_jsonl(path)
    md5hash2api_responses = collections.defaultdict(list)
    for item in data:
        md5 = tools.compute_md5_hash(str(item['msc_dict']))
        md5hash2api_responses[md5].extend(item['api_responses'])

    md5set = set()
    for item in data:
        md5 = tools.compute_md5_hash(str(item['msc_dict']))
        if md5 in md5set:
            continue
        md5set.add(md5)
        item['api_responses'] = md5hash2api_responses[md5]

        new_item = {}
        new_item['msc_dict'] = item['msc_dict']

        origin_bad_info = {}
        if 'candidates_info' in item['badcase_info']:
            try:
                origin_bad_info['error_type'] = item['badcase_info']['error_type']
            except:
                origin_bad_info['error_type'] = ''
            try:
                origin_bad_info['predict_info'] = item['badcase_info']['predict_info']['now_predict']
            except:
                origin_bad_info['predict_info'] = ''
            try:
                origin_bad_info['candidates'] = item['badcase_info']['candidates_info']['candidates'][0]
            except:
                origin_bad_info['candidates'] = ''
        else:
            origin_bad_info = item['badcase_info']

        for_label_data = []
        for api_rsps in item['api_responses']:
            model_info = api_rsps['predict_model_info']  + " | " + api_rsps['reply_model_info'].replace("r112", "r113")
            if model_info not in model_infos:
                model_infos.append(model_info)

            for rsp in api_rsps['groups']:
                for_label_data.append(dict(predict=rsp['replys'][0]['predict_line'], reply=rsp['replys'][0]['texts'][0], model_code=model_info))
                counter[model_info] += 1

        for idx, res in enumerate(for_label_data):
            new_item[f'label_{idx}'] = res

        if len(for_label_data) != 10:
            for idx in range(10 - len(for_label_data), 10):
                new_item[f'label_{idx}'] = {}

        new_item['badcase_info'] = origin_bad_info
        final_res.append(new_item)

    tools.save2jsonl(final_res, "./tmp/es_testset_run_for_label.jsonl", time_str='%m%d')
    for idx, model_info in enumerate(model_infos):
        cprint(idx, model_info, counter[model_info])


# 把新的扁平化结构的测试集结果格式化为 Label Studio 格式
@script.command()
@click.option("--file_path", default="./tmp/es_testset_rerun_results.jsonl.1222", help="扁平化结果文件路径")
def format_es_rerun_result_for_label(file_path):
    """
    格式化新的扁平化结构的测试结果，用于 Label Studio 标注
    新结构: {msc_dict, predicts, replys: [{text, model_id, source}], badcase_info}
    """
    # 优先使用指定路径，如果不存在则选择
    if not os.path.exists(file_path):
        file_path = tools.path_choose("./tmp", 'es_testset_rerun_results')

    final_res = []
    model_infos = []
    counter = Counter()
    data = tools.load_jsonl(file_path)

    cprint(f"加载数据: {len(data)} 条", style='cyan')

    # 按照 msc_dict + predict 进行合并去重
    key2items = collections.defaultdict(list)
    for item in data:
        # 使用 msc_dict + predict 作为唯一键
        msc_md5 = tools.compute_md5_hash(str(item['msc_dict']))
        predict_md5 = tools.compute_md5_hash(str(item['predicts']))
        key = f"{msc_md5}_{predict_md5}"
        key2items[key].append(item)

    processed_keys = set()
    for item in data:
        # 计算唯一键
        msc_md5 = tools.compute_md5_hash(str(item['msc_dict']))
        predict_md5 = tools.compute_md5_hash(str(item['predicts']))
        key = f"{msc_md5}_{predict_md5}"

        if key in processed_keys:
            continue
        processed_keys.add(key)

        # 合并所有相同 key 的 replys
        all_replys = []
        for same_item in key2items[key]:
            all_replys.extend(same_item.get('replys', []))

        new_item = {}
        new_item['msc_dict'] = item['msc_dict']
        new_item['predicts'] = item['predicts']  # predict 放在最外层

        # 处理 badcase_info
        origin_bad_info = {}
        badcase_info = item.get('badcase_info', {})
        if 'candidates_info' in badcase_info:
            try:
                origin_bad_info['error_type'] = badcase_info['error_type']
            except:
                origin_bad_info['error_type'] = ''
            try:
                origin_bad_info['predict_info'] = badcase_info['predict_info']['now_predict']
            except:
                origin_bad_info['predict_info'] = ''
            try:
                origin_bad_info['candidates'] = badcase_info['candidates_info']['candidates'][0]
            except:
                origin_bad_info['candidates'] = ''
        else:
            origin_bad_info = badcase_info

        # 格式化为 Label Studio 格式
        for_label_data = []
        for reply_item in all_replys:
            model_code = reply_item['model_id']
            source_label = f"({reply_item['source']})"  # 标记是旧模型还是新模型

            if model_code not in model_infos:
                model_infos.append(model_code)

            for_label_data.append(dict(
                replys=reply_item['reply_texts'],
                model_code=f"{model_code} {source_label}",
                source=reply_item['source']
            ))
            counter[model_code] += 1

        # 按照 source 排序，旧模型在前，新模型在后
        for_label_data.sort(key=lambda x: (0 if x['source'] == 'old' else 1, x['model_code']))

        # 填充 label_0 到 label_9
        for idx, res in enumerate(for_label_data[:10]):  # 最多10个
            new_item[f'label_{idx}'] = {
                'replys': res['replys'],
                'model_code': res['model_code']
            }

        # 如果不足10个，补充空字典
        if len(for_label_data) < 10:
            for idx in range(len(for_label_data), 10):
                new_item[f'label_{idx}'] = {}

        new_item['badcase_info'] = origin_bad_info
        final_res.append(new_item)

    # 保存结果
    output_path = "./tmp/es_rerun_for_label.jsonl"
    tools.save2jsonl(final_res, output_path, time_str='%m%d')

    cprint(f"  - 总共: {len(final_res)} 条数据", style='cyan')
    cprint("\n【模型统计】", style='yellow')
    for idx, model_info in enumerate(model_infos):
        cprint(f"  {idx}. {model_info}: {counter[model_info]} 条", style='cyan')


# 用户提问的ctx，跑完整的es回复流, 看会不会存在A3.1后置之后策略重复回复的情况
@script.command()
def run_es_ruq_ctx_reply_lines():
    path = "./tmp/reply_user_question_robot_ctx.jsonl"
    tasks = []
    for i in tools.yield_jsonl(path):
        if i['msc_dict'][0]['text'].startswith("Name:") and random.random() > 0.1:
            continue
        tasks.append(i)
        if len(tasks) > 1000:
            break

    url = 'http://192.168.12.226:2111/api/v0/es_suggest'
    def task_wapper(item):
        res = gen_es_reply(url, item['msc_dict'], depth=2)
        item['api_responses'] = res
        return item

    tools.execute_tasks_concurrently_for_item(
        tasks,
        func=task_wapper,
        timeout=60,
        max_workers=10,
        append_path="./tmp/robot_ruq_ctx_es_reply_lines.jsonl",
        append_time_str="",
    )


@script.command()
def filter_run_es_ruq_ctx_reply_lines():
    path = "./tmp/robot_ruq_ctx_es_reply_lines.jsonl"
    for_check = []
    for_check_2 = []
    for item in tqdm(tools.load_jsonl(path)):
        user_repeat_require = user_last_question_is_repeat_require(item['msc_dict'])
        for group in item['api_responses']['groups']:
            all_labels = [i['label'] for i in group['predicts']]
            if 'A3.1' in all_labels and all_labels[0] != "A3.1":
                for_check.append(dict(msc_dict=item['msc_dict'], group=group, user_repeat_require=user_repeat_require))
            if user_repeat_require:
                for_check_2.append(dict(msc_dict=item['msc_dict'], group=group, user_repeat_require=user_repeat_require))
    tools.save2jsonl(for_check, path+'.A3.1')
    for_check_2.sort(key=lambda x: x['group']['predicts'][0]['label'])
    tools.save2jsonl(for_check_2, path+'.user_repeat_question')

project_id2err_key2name = {
    "694": {
        "A": "内容和上文重复",
        "B": "消极话术",
        "C": "逻辑问题",
        'D': '时间框架过近',
        'E': '走流程错误',
    },
    '724': {
        "A": "未明确用户信息主体",
        "B": "内容与上文重复",
        "C": "风险话术",
        "D": "无中生有",
        "E": "性别错误",
    }
}

@script.command("stat_es_testset_annotation")
def stat_es_testset():
    """
    统计 es 测试集的样本数
    """
    paths = [
        'label_tmp/export_project_694_1216.jsonl',
        'label_tmp/export_project_619_1215.jsonl'
    ]
    model_id2base_cnt = Counter()
    model_id2error_cnt = Counter()
    model_id2reason_counter = collections.defaultdict(Counter)

    def stat_item(item):
        # 统计badcase
        label_key2model_id = {}
        for idx in range(0, 10):
            key = f'label_{idx}'
            label_key = f'label{idx}'
            val = eval(item[key])
            if val:
                model_id = val['model_code']
                model_id2base_cnt[model_id] += 1
                label_key2model_id[label_key] = model_id
                if label_key in item['annotation_result']:
                    model_id2error_cnt[model_id] += 1
        # 具体的badcase原因
        field_name2reasons = item.get("annotation_when_tag_fields", {}).get('field_name', {})
        for field_name, reasons in field_name2reasons.items():
            model_id2reason_counter[label_key2model_id[field_name]][','.join(reasons)] += 1


    for path in paths:
        for item in tools.yield_jsonl(path, max_size=None):
            stat_item(item)

    shows = []
    for key, total_cnt in model_id2base_cnt.items():
        error_cnt = model_id2error_cnt[key]
        shows.append((key, f"{round(error_cnt/total_cnt, 2)} %", error_cnt, total_cnt))
    for model_id, reason_counter in model_id2reason_counter.items():
        tools.rich_print_counter(reason_counter, show_top_k=10, title=model_id)
    tools.rich_print_list(shows, columns=['model_id', 'error rate', 'error cnt', 'total cnt'])


@script.command("stat_es_rerun_testset")
def stat_es_rerun_testset():
    """
    统计 es 重跑测试集的样本数, 对比不同reply模型在同一个predict下的效果的
    """
    paths = [
        # './label_tmp/export_project_718_1223.jsonl'
        './label_tmp/export_project_722_1225.jsonl'
    ]
    model_ids2vs_counter = collections.defaultdict(Counter)
    model_id2lens = collections.defaultdict(list)
    data = []
    for p in paths:
        data.extend(tools.load_jsonl(p))
    for item in data:
        all_models = []
        key2model_code = {}
        for i in range(0, 10):
            key = f'label_{i}'
            val = eval(item[key])
            if val:
                model_id = val['model_code']
                key2model_code[f"label{i}"] = model_id
                all_models.append(model_id)
                texts = val['replys']
                for text in texts:
                    model_id2lens[model_id].append(len(text.split()))
        all_models.sort()
        anno_results = [key2model_code.get(i, i) for i in item['annotation_result']]
        anno_results.sort()
        for model_id in all_models:
            model_ids2vs_counter[",".join(all_models)][','.join(anno_results)] += 1

    for model_id, counter in model_ids2vs_counter.items():
        tools.rich_print_counter(counter, show_top_k=10, title=model_id + " 对比, 模式: 标记最差")
    for model_id, lens in model_id2lens.items():
        tools.display_distribution(lens, title = f'model id :{model_id}, lens distribution')

@script.command("temp_analysis_r116_worse_case")
@click.option('--path', default='label_tmp/export_project_724_1230.jsonl')
@click.option("--method", default='worse', help='worse or better')
def temp_analy_r116_worse_case(path, method):
    """
    分析 r116 比r111 更差的样本
    """
    match = re.search(r'export_project_(\d+)', path)
    project_id = match.group(1) if match else None
    data = tools.load_jsonl(path)
    tools.rich_print_counter(Counter(str(i['annotation_result']) for i in data))
    if method == 'worse':
        data = [i for i in data if i['annotation_result'] and i['annotation_result'][0] == 'label0']
    else:
        data = [i for i in data if i['annotation_result'] and 'better_than_origin' in i['annotation_result']]
    counter = Counter()
    for item in data:
        msc_prompt = psychic_tool.build_msc_prompt_by_msc_dict(item['msc_dict'])
        label = eval(item['label_0'])
        item['badcase_info'] = eval(item['badcase_info'])
        try:
            reason = item['annotation_when_tag_fields']['when_annotation']['label0'][0]
            if reason in project_id2err_key2name[project_id]:
                reason = project_id2err_key2name[project_id][reason]
        except:
            reason = '未标注原因'
        counter[reason] += 1
        prompt = (
            f'当前ctx的回复策略方向: {label['predict']}\n\n'
            f'回复1: {item['badcase_info']['origin_text']}\n',
            f'回复1 错误类型: {item['badcase_info']['问题类型']}\n',
            f'回复2: {label['reply']}\n',
            f'回复2 错误类型: {reason}\n',
            f'标注备注: {item.get('annotation_notes', '无备注')}\n'
        )
        item['prompt'] = f'conversation:\n{msc_prompt}\n' + "\n".join(prompt)
            
    tools.save2jsonl(data, f'tmp/export_project_{project_id}_1230_r116_{method}_case.jsonl')
    tools.rich_print_counter(counter)
    all_prompt = [i['prompt'] for i in data]
    path = f"./tmp/export_project_{project_id}_1230_r116_{method}_case_prompt.txt"
    with open(path, "w") as f:
        cprint(path)
        f.write("\n-------\n".join(all_prompt))



if __name__ == "__main__":
    script()
