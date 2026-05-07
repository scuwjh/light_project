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


from numpy import isin
import requests
from tqdm import tqdm, trange


from pytools.cli import script, make_sync
from pytools.tools import cprint, console
from pytools import tools, psychic_tool

@script.command("export_yes_begin_sentence")
def export_yes_begin_sentence():
    path = "/data/shi/gen/judge_filter_yes_begin_sentence.jsonl.1120.done"
    counter = collections.Counter()
    res = []
    for i in tools.yield_jsonl(path):
        label = tools.get_value_by_dict_path(i, "res.label")
        if label == "FILTER":
            res.append(i)
    tools.rich_print_counter(counter)

@script.command("filter_daily_check")
def filter_daily_check():
    path = "./data/order_check_results.jsonl"
    data = tools.load_jsonl(path, contain='is_badcase": "True')
    data = [i['fields'] for i in data]
    filter_data = []
    key2save = {
        '问题定位': ['gpt'],
        'stage': ['解读'],
        'is_es_order': ['True'],
        'is_badcase': ['True'],
    }
    ignore_prompt_type = ['时间框架不合理']
    for i in data:
        match_all = True
        for k, v in key2save.items():
            if isinstance(i[k], str):
                if i[k] not in v:
                    match_all = False
                    break
        if not match_all:
            continue
        if any(k in i['问题类型'] for k in ignore_prompt_type):
            continue
        filter_data.append(i)
    tools.save2jsonl(filter_data, './tmp/daily_check_filter.jsonl', time_str='%m%d')

@script.command("export_label_studio_ctx")
@click.option("--filter_path", default="./tmp/daily_check_filter.jsonl.1229")
@click.option("--output_path", default=None, help="输出文件路径，默认自动生成")
def export_label_studio_ctx(filter_path, output_path):
    """导出包含Label Studio链接的上下文信息

    从过滤后的daily check数据中提取Label Studio链接及相关上下文
    自动从Label Studio API获取完整对话数据和strategy信息
    """
    if not os.path.exists(filter_path):
        cprint(f"错误：输入文件不存在 - {filter_path}", style="red")
        return

    cprint(f"读取数据文件: {filter_path}", style="green")
    data = tools.load_jsonl(filter_path)
    cprint(f"共加载 {len(data)} 条数据", style="yellow")

    if not data:
        cprint("没有数据可导出", style="red")
        return

    # Label Studio配置
    LABEL_STUDIO_URL = 'http://192.168.12.228:8080'
    API_KEY = 'a7609b112daeebc7d7c1cb30c92e118d4853e9e8'

    def get_task_from_ls(task_id):
        """从Label Studio获取task数据"""
        try:
            response = requests.get(
                f'{LABEL_STUDIO_URL}/api/tasks/{task_id}',
                headers={'Authorization': f'Token {API_KEY}'},
                timeout=10
            )
            if response.status_code == 200:
                return response.json()
        except Exception as e:
            cprint(f"获取task {task_id} 失败: {e}", style="dim")
        return None

    def parse_task_id_from_ls_link(ls_link):
        """从LS链接中解析task_id"""
        # http://192.168.12.228:8080/projects/644/data?tab=552&task=179373
        if 'task=' in ls_link:
            return ls_link.split('task=')[-1].split('&')[0]
        return None

    # 提取关键信息
    exported_data = []
    counter = Counter()

    for item in tqdm(data, desc="提取Label Studio上下文"):
        try:
            # 提取LS链接
            ls_link_obj = item.get("LS链接", {})
            ls_link = ls_link_obj.get("link", "") if isinstance(ls_link_obj, dict) else str(ls_link_obj)

            # 提取候选集链接
            candidate_link_obj = item.get("候选集链接", {})
            candidate_link = candidate_link_obj.get("link", "") if isinstance(candidate_link_obj, dict) else str(candidate_link_obj)

            # 构建导出记录
            export_item = {
                "order_id": item.get("order_id", ""),
                "msg_idx": item.get("msg_idx", ""),
                "ls_link": ls_link,
                "candidate_link": candidate_link,
                "问题定位": item.get("问题定位", ""),
                "问题类型": item.get("问题类型", []),
                "stage": item.get("stage", ""),
                "is_badcase": item.get("is_badcase", ""),
                "is_es_order": item.get("is_es_order", ""),
                "model_id": item.get("model_id", ""),
                "anno_by": item.get("anno_by", ""),
                "order_date": item.get("order_date", ""),
                "anno_date": item.get("anno_date", ""),
                "备注": item.get("备注", ""),
            }

            # 从Label Studio获取对话上下文和strategy信息
            if ls_link:
                task_id = parse_task_id_from_ls_link(ls_link)
                if task_id:
                    task_data = get_task_from_ls(task_id)
                    if task_data and 'data' in task_data:
                        # 提取对话历史
                        msc_list = task_data['data'].get('msc_list', [])
                        if msc_list:
                            # 转换为msc_dict格式
                            msc_dict = []
                            for msg in msc_list:
                                msc_dict.append({
                                    'from_user': msg.get('author', '') == 'User',
                                    'text': msg.get('text', ''),
                                    'ts_ms': msg.get('timestamp', '')
                                })
                            export_item['msc_dict'] = msc_dict
                            counter["获取到对话上下文"] += 1

                        # 提取strategy字段
                        if 'strategy' in task_data['data']:
                            label, content = task_data['data']['strategy'].split("|")
                            label = label.strip()
                            content = content.strip()
                            export_item['predict_lines'] = [{'label': label, 'strategy': content}]
                            counter["获取到strategy"] += 1

                        # 提取回复相关信息
                        for key, value in task_data['data'].items():
                            if 'response' in key.lower() or 'reply' in key.lower() or 'text' in key.lower():
                                if key not in export_item and key != 'msc_list':
                                    export_item[key] = value

            exported_data.append(export_item)

            # 统计
            counter["总数"] += 1
            if ls_link:
                counter["有LS链接"] += 1
            if candidate_link:
                counter["有候选集链接"] += 1
            counter[f"问题定位_{item.get('问题定位', 'unknown')}"] += 1
            counter[f"阶段_{item.get('stage', 'unknown')}"] += 1

        except Exception as e:
            cprint(f"处理数据时出错: {e}", style="red")
            traceback.print_exc()
            counter["错误"] += 1
            continue

    # 生成输出路径
    if not output_path:
        timestamp = datetime.datetime.now().strftime("%m%d")
        base_name = os.path.basename(filter_path).replace(".jsonl", "")
        output_path = f"./tmp/ls_ctx_export_{base_name}_{timestamp}.jsonl"

    # 保存数据
    cprint(f"\n保存导出数据到: {output_path}", style="green")
    tools.save2jsonl(exported_data, output_path)

    # 显示统计信息
    cprint("\n" + "="*60, style="blue")
    cprint("导出统计", style="blue")
    cprint("="*60, style="blue")

    tools.rich_print_counter(counter, title="数据统计")

    cprint(f"\n✅ 导出完成！", style="green")
    cprint(f"   输出文件: {output_path}", style="green")
    cprint(f"   导出数量: {len(exported_data)} 条", style="green")
    cprint(f"   对话上下文: 已自动获取", style="green")


if __name__ == "__main__":
    script()
