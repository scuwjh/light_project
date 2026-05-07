import os
import pdb
import sys
import json
import time
import click
import shutil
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
import matplotlib.pyplot as plt
import numpy as np
from datetime import datetime as dt
import time
from datetime import datetime, timedelta

import requests
from tqdm import tqdm, trange

# from template.convert_analysis import reply_user_question_user_prompt
import template.convert_analysis as prompt_template
reply_user_question_user_prompt = prompt_template.reply_user_question_user_prompt

from pytools.cli import script, make_sync
from pytools.tools import cprint, console
from pytools import tools, psychic_tool

print = tools.cprint


@script.command("pi_stop_time")
@click.option("--exclude_refund", default=True)
def pi_stop_time(exclude_refund):
    """
    pi 暂停时间转化率相关分析
    """
    path = "/data/shi/repos/light-data/data/pi_first_order_and_attrs.jsonl"
    data = tools.load_jsonl(path)

    for i in data:
        i['duration_minute'] = (i['msc_dict'][-1]['ts_ms'] - i['msc_dict'][0]['ts_ms']) / 60000
        # is_robot = 10 表示是机器人订单
        purchase_in_order = False
        for j in i['purchase_record']:
            if exclude_refund and j['is_refund'] == 1:
                continue
            if j['create_at'] > i['msc_dict'][0]['ts_ms'] and j['create_at'] < i['msc_dict'][-1]['ts_ms']:
                purchase_in_order = True
                break
        i['purchase_in_order'] = purchase_in_order

def load_pi_app_data_robot_and_human_orders():
    pass

def load_pi_mixpanel_data():
    data = tools.load_json("./tmp/mixpanel_jql_result.json")
    user_id2purchase_router = {}
    for i in data:
        if 'route_current_action_from' not in i or 'user_id' not in i:
            continue
        user_id2purchase_router[i['user_id']] = i['route_current_action_from']
    return user_id2purchase_router


@script.command("pi")
@click.option("--exclude_refund", default=True, help="排除退款记录")
@click.option("--ignore_no_messages", default=True, help="忽略无订单消息的记录")
@click.option("--ignore_short_orders", default=True, help="忽略短订单（订单时长小于1分钟）")
@click.option("--start_date", default=None, help="统计开始时间 (yyyy-mm-dd)")
@click.option("--end_date", default=None, help="统计结束时间 (yyyy-mm-dd)")
@click.option("--filter_user_purchase_route", default="dialogFreeThreeMinutes/starCard/chatBtn", help="过滤指定的用户购买路由")
def robot_human_comparison(exclude_refund, ignore_no_messages, ignore_short_orders, start_date, end_date, filter_user_purchase_route):
    """
    机器人和真人的数值对比分析
    """
    user_id2purchase_router = load_pi_mixpanel_data()
    # all_routers = Counter(user_id2purchase_router.values())
    # tools.rich_print_counter(all_routers)
    cprint(f"len(user_id2purchase_router) = {len(user_id2purchase_router)}")
    # 解析时间参数
    start_timestamp = None
    end_timestamp = None

    if start_date:
        try:
            start_dt = dt.strptime(start_date, "%Y-%m-%d")
            start_timestamp = int(start_dt.timestamp() * 1000)  # 转换为毫秒
            console.print(f"[cyan]开始时间：{start_date} ({start_timestamp})[/cyan]")
        except ValueError:
            console.print(f"[red]开始时间格式错误：{start_date}，应为 yyyy-mm-dd[/red]")
            return

    if end_date:
        try:
            end_dt = dt.strptime(end_date, "%Y-%m-%d")
            end_dt = end_dt.replace(hour=23, minute=59, second=59)
            end_timestamp = int(end_dt.timestamp() * 1000)  # 转换为毫秒
            console.print(f"[cyan]结束时间：{end_date} ({end_timestamp})[/cyan]")
        except ValueError:
            console.print(f"[red]结束时间格式错误：{end_date}，应为 yyyy-mm-dd[/red]")
            return

    console.print(f"[cyan]过滤选项：排除退款={exclude_refund}, 忽略无消息={ignore_no_messages}, 忽略短订单={ignore_short_orders}[/cyan]")

    # 加载回应用户问题分数数据
    reply_data = tools.load_jsonl("/data/shi/gen/pi_reply_user_question_tasks.jsonl.done")
    order_id2reply_score = {}
    for item in reply_data:
        if item['res']['reply_user_question_score'] != -1:
            order_id2reply_score[item['order_id']] = item['res']['reply_user_question_score']

    path = "/data/shi/repos/light-data/data/pi_first_order_and_attrs.jsonl"
    data = tools.load_jsonl(path)

    robot_data = []
    human_data = []

    original_count = len(data)
    filtered_count = 0

    clone_pi_human_star_id = open("./data/pi_clone_star_ids.txt", "r").read()

    counter = Counter()
    for i in data:
        # 1. 跳过没有有效时间数据的记录
        if not i.get('msc_dict'):
            counter['没有订单消息'] += 1
            continue

        # 2. 忽略无订单消息的记录
        if ignore_no_messages and (not i.get('msc_dict') or len(i['msc_dict']) == 0):
            counter['没有订单消息'] += 1
            continue

        if not i['data']['isFirstOrder']:
            counter['非首单'] += 1
            continue

        # 3. 时间过滤
        order_start_time = min(j['ts_ms'] for j in i['msc_dict'] if j['is_easy']==False)
        order_end_time = max(j['ts_ms'] for j in i['msc_dict'] if j['is_easy']==False)

        if start_timestamp and order_start_time < start_timestamp:
            counter['订单时间不在筛选范围内'] += 1
            continue
        if end_timestamp and order_end_time > end_timestamp:
            counter['订单时间不在筛选范围内'] += 1
            continue
        if i['user_info']['platform'] != 'ios':
            counter['过滤非ios用户'] += 1
            continue

        # 计算订单时长（分钟）
        i['duration_minute'] = (order_end_time - order_start_time) / 60000

        # 4. 忽略短订单（小于1分钟）
        # if ignore_short_orders and i['duration_minute'] < 1:
        #     counter['短订单'] += 1
        #     continue
        if i['user_id'] not in user_id2purchase_router:
            counter['not found user_purchase_route'] += 1
            continue
        if user_id2purchase_router[i['user_id']] != 'dialogFreeThreeMinutes/starCard/chatBtn':
            counter['user_purchase_route != dialogFreeThreeMinutes/starCard/chatBtn'] += 1
            continue

        # 5. 过滤web用户
        if i['user_info']['platform'] == 'web':
            counter['过滤web用户'] += 1
            continue

        # discount
        if i['discount'].get('threeMinutesFree', 0) != 1:
            counter['threeMinutesFree != 1'] += 1
            continue

        filtered_count += 1

        # 判断订单内是否有充值
        purchase_in_order = False
        purchase_times = []  # 收集充值时间点（分钟）

        for j in i['purchase_record']:
            if exclude_refund and j['is_refund'] == 1:
                continue
            # 先尝试不同的时间字段名
            time_field = None
            for field in ['create_at', 'created_at', 'timestamp', 'time', 'ts', 'ts_ms']:
                if field in j:
                    time_field = field
                    break

            if time_field and j[time_field] > order_start_time and j[time_field] < order_end_time:
                purchase_in_order = True
                # 计算充值发生在第几分钟
                purchase_minute = (j[time_field] - order_start_time) / 60000
                purchase_times.append(purchase_minute)

        i['purchase_in_order'] = purchase_in_order
        i['purchase_times'] = purchase_times

        order_id = i['order_id']
        user_id, star_id, _ = order_id.split("_")
        i['star_id'] = star_id

        counter['未过滤'] += 1
        # is_robot = 10 表示是机器人订单
        if i.get('is_robot') == 10:
            robot_data.append(i)
        else:
            human_data.append(i)

    console.print(f"[cyan]原始数据：{original_count} 条记录[/cyan]")
    console.print(f"[cyan]过滤后数据：{filtered_count} 条记录[/cyan]")
    console.print(f"[cyan]机器人订单：{len(robot_data)} 个，真人订单：{len(human_data)} 个[/cyan]")
    tools.rich_print_counter(counter, title='数据过滤情况')

    # 1. 订单时长超过3分钟的占比
    robot_over_3min = sum(1 for d in robot_data if d['duration_minute'] > 3)
    human_over_3min = sum(1 for d in human_data if d['duration_minute'] > 3)

    robot_over_3min_rate = robot_over_3min / len(robot_data) * 100 if robot_data else 0
    human_over_3min_rate = human_over_3min / len(human_data) * 100 if human_data else 0

    console.print(f"\n[bold]1. 订单时长超过3分钟的占比：[/bold]")
    console.print(f"   机器人：{robot_over_3min}/{len(robot_data)} = {robot_over_3min_rate:.2f}%")
    console.print(f"   真人：  {human_over_3min}/{len(human_data)} = {human_over_3min_rate:.2f}%")

    # 1.1 订单时长超过4分钟的占比
    robot_over_4min = sum(1 for d in robot_data if d['duration_minute'] > 4)
    human_over_4min = sum(1 for d in human_data if d['duration_minute'] > 4)

    robot_over_4min_rate = robot_over_4min / len(robot_data) * 100 if robot_data else 0
    human_over_4min_rate = human_over_4min / len(human_data) * 100 if human_data else 0

    console.print(f"\n[bold]1.1 订单时长超过4分钟的占比：[/bold]")
    console.print(f"   机器人：{robot_over_4min}/{len(robot_data)} = {robot_over_4min_rate:.2f}%")
    console.print(f"   真人：  {human_over_4min}/{len(human_data)} = {human_over_4min_rate:.2f}%")

    # 1.2 真人机器人在3-4分钟区间内的平均说话数量
    def calculate_speaking_count_in_time_range(data, start_minute=3, end_minute=4):
        """计算指定时间区间内的说话数量"""
        speaking_counts = []
        base_count = 0

        for order in data:
            if order['duration_minute'] <= start_minute:
                continue  # 跳过总时长不足3分钟的订单

            base_count += 1
            order_start_time = min(j['ts_ms'] for j in order['msc_dict'] if j.get('is_easy')==False)
            start_time_ms = order_start_time + start_minute * 60 * 1000  # 3分钟时间点
            end_time_ms = order_start_time + end_minute * 60 * 1000     # 4分钟时间点

            # 计算3-4分钟区间内的说话数量
            speaking_count = 0
            for msg in order['msc_dict']:
                if msg.get('is_easy') == False and start_time_ms <= msg['ts_ms'] <= end_time_ms:
                    speaking_count += 1

            speaking_counts.append(speaking_count)

        return speaking_counts, base_count

    robot_speaking_3_4min, robot_base_count = calculate_speaking_count_in_time_range(robot_data, 3, 4)
    human_speaking_3_4min, human_base_count = calculate_speaking_count_in_time_range(human_data, 3, 4)

    robot_avg_speaking = np.mean(robot_speaking_3_4min) if robot_speaking_3_4min else 0
    human_avg_speaking = np.mean(human_speaking_3_4min) if human_speaking_3_4min else 0

    console.print(f"\n[bold]1.2 真人机器人在3-4分钟区间内的平均说话数量：[/bold]")
    console.print(f"   机器人：{robot_avg_speaking:.2f} 条/订单 (基于 {robot_base_count} 个有效订单)")
    console.print(f"   真人：  {human_avg_speaking:.2f} 条/订单 (基于 {human_base_count} 个有效订单)")

    if robot_speaking_3_4min:
        console.print(f"   机器人详细统计：最小 {min(robot_speaking_3_4min)} 条，最大 {max(robot_speaking_3_4min)} 条，中位数 {np.median(robot_speaking_3_4min):.1f} 条")
    if human_speaking_3_4min:
        console.print(f"   真人详细统计：  最小 {min(human_speaking_3_4min)} 条，最大 {max(human_speaking_3_4min)} 条，中位数 {np.median(human_speaking_3_4min):.1f} 条")

    # 1.3 3分钟后订单结束原因占比
    def calculate_end_reason_in_time_range(data, start_minute=3):
        """计算指定时间区间内的订单结束原因"""
        end_reasons = []
        base_count = 0
        for order in data:
            if order['duration_minute'] <= start_minute:
                continue  # 跳过总时长不足3分钟的订单
            end_reasons.append(order['data']['userEndReason'])
        return end_reasons, base_count
    robot_end_reasons, robot_base_count = calculate_end_reason_in_time_range(robot_data, 3)
    human_end_reasons, human_base_count = calculate_end_reason_in_time_range(human_data, 3)
    # cprint("1.3 3分钟后订单结束原因占比")
    # tools.rich_print_counter(Counter(robot_end_reasons), title="机器人3分钟后订单结束原因占比")
    # tools.rich_print_counter(Counter(human_end_reasons), title="真人3分钟后订单结束原因占比")

    def cal_user_do_depart_rate(data):
        """计算用户主动挂断的占比"""
        user_do_depart_count = 0
        base_count = 0
        for order in data:
            if order['duration_minute'] <= 3:
                continue
            if "定时任务" in order['data']['userEndReason']:
                continue
            if "tick" in order['data']['userEndReason']:
                continue
            if '离开' in order['data']['userEndReason']:
                user_do_depart_count += 1
            base_count += 1
        return user_do_depart_count, base_count

    robot_user_do_depart_rate, robot_base_count = cal_user_do_depart_rate(robot_data)
    human_user_do_depart_rate, human_base_count = cal_user_do_depart_rate(human_data)
    # cprint("1.4 3分钟后用户主动挂断的占比 (剔除掉 服务器定时结束订单)")
    # console.print(f"   机器人：{robot_user_do_depart_rate}/{robot_base_count} = {robot_user_do_depart_rate/robot_base_count*100:.2f}%")
    # console.print(f"   真人：  {human_user_do_depart_rate}/{human_base_count} = {human_user_do_depart_rate/human_base_count*100:.2f}%")

    # 2. 订单时长超过3分钟内的订单中，总时长超过4分钟的
    robot_over_3min_data = [d for d in robot_data if d['duration_minute'] > 3]
    human_over_3min_data = [d for d in human_data if d['duration_minute'] > 3]

    robot_over_4min_in_over_3min = sum(1 for d in robot_over_3min_data if d['duration_minute'] > 4)
    human_over_4min_in_over_3min = sum(1 for d in human_over_3min_data if d['duration_minute'] > 4)

    robot_over_4min_rate = robot_over_4min_in_over_3min / len(robot_over_3min_data) * 100 if robot_over_3min_data else 0
    human_over_4min_rate = human_over_4min_in_over_3min / len(human_over_3min_data) * 100 if human_over_3min_data else 0

    console.print(f"\n[bold]2. 在订单时长超过3分钟的订单中, 总时长超过4分钟的占比：[/bold]")
    cprint("   值越大，表示用户在暂停时间内停留越久，理解为停留率相对较高", style="yellow")
    console.print(f"   机器人：{robot_over_4min_in_over_3min}/{len(robot_over_3min_data)} = {robot_over_4min_rate:.2f}%")
    console.print(f"   真人：  {human_over_4min_in_over_3min}/{len(human_over_3min_data)} = {human_over_4min_rate:.2f}%")

    cprint("\n")

    # 3 前4分钟内转化率分析占比
    counter = Counter([i['purchase_timing'] for i in robot_data+human_data])

    cprint("3.1 用户充值行为相关占比 (开始时间: {}, 结束时间: {})".format(start_date, end_date))
    # _ = cal_user_first_purchase_timing(robot_data, lambda x: x['star_info']['starType'] == 1, "虚拟机器人")
    _ = cal_user_first_purchase_timing(robot_data, lambda x: x['star_info']['starType'] == 2, "批皮机器人")
    _ = cal_user_first_purchase_timing(human_data, lambda x: x['star_info']['starType'] == 0 and x['star_id'] not in clone_pi_human_star_id, "真人")
    _ = cal_user_first_purchase_timing(human_data, lambda x: x['star_info']['starType'] == 0 and x['star_id'] in clone_pi_human_star_id, "批皮真人")
    # _ = cal_user_first_purchase_timing(human_data, lambda x: x['star_info']['starType'] == 0, "真人合并")

    return


@script.command("pi_user_first_purchase_timing")
@click.option("--start_date", default=None, help="统计开始时间 (yyyy-mm-dd)")
@click.option("--end_date", default=None, help="统计结束时间 (yyyy-mm-dd)")
def pi_user_first_purchase_timming(start_date, end_date):
    """
    统计解读前直转用户的购买行为路径占比
    """
    # 加载 mixpanel 数据获取购买路径信息
    user_id2purchase_router = load_pi_mixpanel_data()
    cprint(f"len(user_id2purchase_router) = {len(user_id2purchase_router)}")

    # 解析时间参数
    start_timestamp = None
    end_timestamp = None

    if start_date:
        try:
            start_dt = dt.strptime(start_date, "%Y-%m-%d")
            start_timestamp = int(start_dt.timestamp() * 1000)
            console.print(f"[cyan]开始时间：{start_date} ({start_timestamp})[/cyan]")
        except ValueError:
            console.print(f"[red]开始时间格式错误：{start_date}，应为 yyyy-mm-dd[/red]")
            return

    if end_date:
        try:
            end_dt = dt.strptime(end_date, "%Y-%m-%d")
            end_dt = end_dt.replace(hour=23, minute=59, second=59)
            end_timestamp = int(end_dt.timestamp() * 1000)
            console.print(f"[cyan]结束时间：{end_date} ({end_timestamp})[/cyan]")
        except ValueError:
            console.print(f"[red]结束时间格式错误：{end_date}，应为 yyyy-mm-dd[/red]")
            return

    # 加载数据
    path = "/data/shi/repos/light-data/data/pi_first_order_and_attrs.jsonl"
    data = tools.load_jsonl(path)

    # 用于统计解读前直转用户的购买路径
    before_reading_direct_purchase_routes = Counter()
    total_before_reading_direct_count = 0

    # 遍历所有订单
    for order in data:
        # 基础过滤
        if not order.get('msc_dict'):
            continue

        if not order['data']['isFirstOrder']:
            continue

        order_start_time = min(j['ts_ms'] for j in order['msc_dict'] if j['is_easy'] is False)
        order_end_time = max(j['ts_ms'] for j in order['msc_dict'] if j['is_easy'] is False)

        if start_timestamp and order_start_time < start_timestamp:
            continue
        if end_timestamp and order_end_time > end_timestamp:
            continue

        # 过滤非 iOS 用户
        if order['user_info']['platform'] != 'ios':
            continue

        # 判断是否为解读前直转用户
        # 解读前直转的条件：order_price > 0 且 purchase_timing 为 '解读前首充' 或 '订单前充值'
        if order['order_price'] > 0 and order['purchase_timing'] not in ['解读后充值']:
            total_before_reading_direct_count += 1

            # 获取用户购买路径
            user_id = order['user_id']
            if user_id in user_id2purchase_router:
                purchase_route = user_id2purchase_router[user_id]
                before_reading_direct_purchase_routes[purchase_route] += 1
            else:
                before_reading_direct_purchase_routes['未知路径'] += 1

    # 打印统计结果
    console.print(f"\n[bold cyan]解读前直转用户统计 (开始时间: {start_date}, 结束时间: {end_date})[/bold cyan]")
    console.print(f"[cyan]解读前直转用户总数：{total_before_reading_direct_count}[/cyan]")

    if total_before_reading_direct_count > 0:
        console.print(f"\n[bold yellow]解读前直转用户的购买行为路径占比：[/bold yellow]")
        tools.rich_print_counter(before_reading_direct_purchase_routes, title="解读前直转用户购买路径分布")
    else:
        console.print(f"[red]没有找到符合条件的解读前直转用户[/red]")

    return

def cal_user_first_purchase_timing(data, filter_func, title):
    """用户首次充值的时机占比"""
    # 常量
    THREE_MIN_MS = 3 * 60 * 1000

    # 归类标签与计数
    first_purchase_timing_labels = []
    total_orders = 0

    purchased_within_order_count = 0       # 订单内充值
    purchased_anytime_count = 0            # 任意时刻有充值（总转化）
    purchased_before_order_start_count = 0 # 订单开始前充值
    direct_conversion_count = 0            # 首单直转（order_price > 0）
    purchased_after_order_end_count = 0    # 订单结束后充值（保留计数，便于排查）
    purchased_within_one_min_after_end_count = 0  # 订单结束后1分钟内充值
    purchase_and_before_reading = 0
    purchase_after_reading = 0

    error_buckets_by_type = collections.defaultdict(list)

    for order in data:
        # 1) 筛选
        try:
            if not filter_func(order):
                continue
        except Exception:
            continue

        # 3) 充值记录提取
        purchase_ts_list = [i['created_at'] for i in order['purchase_record']]
        # 过滤金主用户
        if purchase_ts_list and min(purchase_ts_list) - order['msc_dict'][0]['ts_ms'] < 0:
            continue

        # 2) 订单价格直转判定
        if order['order_price'] > 0:
            direct_conversion_count += 1
            is_direct_conversion = True
            price_prefix = " | order_price > 0"
        else:
            is_direct_conversion = False
            price_prefix = ""

        if order['order_price'] > 0 and order['purchase_timing'] in ['解读前首充', '订单前充值']:
            purchase_and_before_reading += 1
        if order['order_price'] > 0 and order['purchase_timing'] in ['解读后充值']:
            purchase_after_reading += 1 

        total_orders += 1
        if not purchase_ts_list:
            first_purchase_timing_labels.append("无充值" + price_prefix)
            continue
        else:
            purchased_anytime_count += 1

        # 4) 时间轴计算
        first_purchase_ts = min(purchase_ts_list)
        order_start_ts = order['msc_dict'][0]['ts_ms']
        delta_from_order_start_ms = first_purchase_ts - order_start_ts
        last_non_easy_msg_ts = max(j['ts_ms'] for j in order['msc_dict'] if j['is_easy'] == False)
        
        # 计算订单结束后1分钟内的边界
        one_min_after_end_ms = last_non_easy_msg_ts + 60 * 1000  # 订单结束后1分钟

        # 5) 归类与计数
        if delta_from_order_start_ms < 0:
            first_purchase_timing_labels.append("订单前充值" + price_prefix)
            purchased_before_order_start_count += 1
            continue
        elif first_purchase_ts > last_non_easy_msg_ts:
            purchased_after_order_end_count += 1
            if first_purchase_ts <= one_min_after_end_ms:
                purchased_within_one_min_after_end_count += 1
            if is_direct_conversion:
                error_buckets_by_type["order_price>0 but user purchased after order ended"].append(order['order_id'])
        else:
            purchased_within_order_count += 1
            if not is_direct_conversion:
                error_msg = 'order_price=0 but user purchased before order ended'
                after_purchase_user_msgs_list = [
                    i for i in order['msc_dict']
                    if i['from_user'] and i['ts_ms'] > first_purchase_ts and i['is_easy'] == False
                ]
                if after_purchase_user_msgs_list:
                    error_msg += ', after purchase, has user msgs: '
                else:
                    error_msg += ', after purchase, no user msgs'
                error_buckets_by_type[error_msg].append(order['order_id'] + " purchase_time: " + str(first_purchase_ts))

        # 首次充值时机标签
        if first_purchase_ts > last_non_easy_msg_ts:
            first_purchase_timing_labels.append("订单结束后" + price_prefix)
        elif delta_from_order_start_ms < THREE_MIN_MS:
            first_purchase_timing_labels.append("订单开始3min内" + price_prefix)
        else:
            first_purchase_timing_labels.append("订单开始3min后" + price_prefix)

    # tools.save2json(error_buckets_by_type, "./tmp/pi_convert_analysis_{}.json".format(title))

    # 6) 汇总输出（避免零除）
    purchase_in_order_rate = round(purchased_within_order_count / total_orders * 100, 2) if total_orders else 0  # 订单内充值
    purchased_in_life_rate = round(purchased_anytime_count / total_orders * 100, 2) if total_orders else 0         # 总转化
    purchased_for_first_order_rate = round(direct_conversion_count / total_orders * 100, 2) if total_orders else 0 # 首单直转
    # purchase_before_order_end_rate = round(purchased_before_order_start_count / total_orders * 100, 2) if total_orders else 0  # 订单前充值
    purchase_within_one_min_after_end_rate = round(purchased_within_one_min_after_end_count / total_orders * 100, 2) if total_orders else 0  # 订单结束后1分钟内充值
    purchase_and_before_reading_rate = round(purchase_and_before_reading / total_orders * 100, 2) if total_orders else 0  # 解读前充值
    purchase_after_reading_rate = round(purchase_after_reading / total_orders * 100, 2) if total_orders else 0  # 解读后充值

    # tools.rich_print_counter(Counter(first_purchase_timing_labels), title=title)
    cprint(
        "[{}] : 订单量: {}, 总转率: {}%，充值率: {}%, 直转率: {}%, 充值不消费: {}%, 解读前直转: {}%, 解读后直转: {}%".format(
            pad_text(title, 10),
            pad_text(str(total_orders), 5),
            pad_text(str(purchased_in_life_rate), 5),
            # pad_text(str(purchase_before_order_end_rate), 5),
            pad_text(str(purchase_in_order_rate), 5),
            pad_text(str(purchased_for_first_order_rate), 5),
            pad_text(str(round(purchase_in_order_rate - purchased_for_first_order_rate, 2)), 5),
           #  pad_text(str(purchase_within_one_min_after_end_rate), 5),
            pad_text(str(purchase_and_before_reading_rate), 5),
            pad_text(str(purchase_after_reading_rate), 5),
        )
    )
    return


def pad_text(text, target_width):
    def get_display_width(text):
        """计算文本的实际显示宽度（中文字符算2个宽度）"""
        width = 0
        for char in text:
            if ord(char) > 127:  # 非ASCII字符（包括中文）
                width += 2
            else:
                width += 1
        return width
    """根据显示宽度填充文本"""
    if isinstance(text, float) or isinstance(text, int):
        text = str(round(text, 2))
    current_width = get_display_width(text)
    if current_width < target_width:
        return ' ' * (target_width - current_width) + text
    return text


url_base = 'http://192.168.12.226:8701'

def req_conv_stage_api(msc_dict):
    url = url_base + '/api/v0/psy_clf/conversation_stage/clf/'
    return _req_psy_clf_api(msc_dict, url)

def req_detect_user_question_api(msc_dict):
    url = url_base + '/api/v0/psy_clf/user_question_detect/clf/'
    return _req_psy_clf_api(msc_dict, url)

def _req_psy_clf_api(msc_dict, url):
    req = dict(
        history=msc_dict,
        msg_idx=-1
    )
    try:
        res = requests.post(url, json=req)
        resp = res.json()
        return int(resp['predict_label'])
    except:
        logging.error(f"req psy_clf api {url} failed, response: {res.text}")
        return -1

@script.command("do_psy_clf_tasks")
def do_psy_clf_tasks():
    """
    跑一些clf特征, 比如: conversation-stage, user_question
    """
    data = tools.load_jsonl("/data/shi/repos/light-data/data/pi_first_order_and_attrs.jsonl")
    now_data = tools.load_jsonl("./data/pi_convert_analysys_condition.jsonl")
    tasks2done_order_id = collections.defaultdict(set)
    for i in now_data:
        tasks2done_order_id[i['condition']].add(i['order_id'])

    results = now_data
    for item in tqdm(data):
        order_msgs = [i for i in item['msc_dict'] if i['is_easy'] == False]
        if not order_msgs:
            continue
        duration_minute = (order_msgs[-1]['ts_ms'] - order_msgs[0]['ts_ms']) / 60000
        if duration_minute < 2.5:
            continue
        if item['order_id'] in tasks2done_order_id['before_3_min_conv_stage']:
            continue
        if item['order_id'] in tasks2done_order_id['before_3_min_user_question']:
            continue
        before_3_min_msgs = [i for i in order_msgs if i['ts_ms'] < order_msgs[0]['ts_ms'] + 3 * 60 * 1000]
        conv_stage = req_conv_stage_api(before_3_min_msgs)
        results.append(dict(
            order_id=item['order_id'],
            condition='before_3_min_conv_stage',
            conv_stage=conv_stage,
        ))
        all_user_msgs = [i for i in order_msgs if i['from_user']]
        msgs_is_questions = [req_detect_user_question_api([i]) for i in all_user_msgs]
        results.append(dict(
            order_id=item['order_id'],
            condition='before_3_min_user_question',
            msgs_is_questions=any(msgs_is_questions),
        ))

    tools.save2jsonl(results, "./data/pi_convert_analysys_condition.jsonl")

@script.command("build_pi_reply_user_question_tasks")
def build_pi_reply_user_question_tasks():
    data = tools.load_jsonl("/data/shi/repos/light-data/data/pi_first_order_and_attrs.jsonl")
    tasks = []
    counter = Counter()

    condition_data = tools.load_jsonl("./data/pi_convert_analysys_condition.jsonl")
    condition2order_id2value = collections.defaultdict(dict)
    for i in condition_data:
        if i['condition'] == 'before_3_min_conv_stage':
            val = i['conv_stage']
        elif i['condition'] == 'before_3_min_user_question':
            val = i['msgs_is_questions']
        else:
            raise ValueError(f"unknown condition: {i['condition']}")
        condition2order_id2value[i['condition']][i['order_id']] = val

    for item in data:
        order_msgs = [i for i in item['msc_dict'] if i['is_easy'] == False]
        if not order_msgs:
            continue
        duration_minute = (order_msgs[-1]['ts_ms'] - order_msgs[0]['ts_ms']) / 60000
        before_3_min_msgs = [i for i in order_msgs if i['ts_ms'] < order_msgs[0]['ts_ms'] + 3 * 60 * 1000]

        if duration_minute < 2.8:
            counter['duration: {} min < 2.8 min'] += 1
            continue
        if len([i for i in order_msgs if i['from_user']]) == 0:
            counter['no user msg'] += 1
            continue

        # TODO: check conv_stage and user_question
        conv_stage = condition2order_id2value['before_3_min_conv_stage'][item['order_id']]
        msgs_is_questions = condition2order_id2value['before_3_min_user_question'][item['order_id']]
        if conv_stage == 0:
            counter['conv_stage: 0'] += 1
            continue
        if not msgs_is_questions:
            counter['msgs_is_questions: False'] += 1
            continue

        msc_prompt = psychic_tool.build_xml_prompt_by_msc_dict(before_3_min_msgs)
        prompt = reply_user_question_user_prompt.format(msc_prompt=msc_prompt)
        tasks.append(dict(
            order_id=item['order_id'],
            prompt=prompt,
            tasks='before_3_min_reply_user_question'
        ))

    config = dict(
        type="completions",
        gen_type="dict",
        system_prompt="",
        model_keywords="doubao-seed-1-6-250615",
        require_keys=['reply_user_question_score', 'related_msg_idxs'],
        generate_config={
            "temperature": 0.7,
            "extra_body": {"caching": {"type": "enabled"}},
        }
    )
    tools.save2jsonl(tasks, "/data/shi/gen/pi_reply_user_question_tasks.jsonl")
    tools.save2json(config, "/data/shi/gen/pi_reply_user_question_tasks.json.config")

@script.command("stat_pi_reply_user_question_tasks")
def stat_pi_reply_user_question_tasks():
    data = tools.load_jsonl("/data/shi/gen/pi_reply_user_question_tasks.jsonl.done")
    counter = Counter()
    order_id2reply_user_score = {}
    for i in data:
        counter[i['res']['reply_user_question_score']] += 1
        if i['res']['reply_user_question_score'] == -1:
            continue
        order_id2reply_user_score[i['order_id']] = i['res']['reply_user_question_score']
    tools.rich_print_counter(counter)

def convert_msc_dict_to_role(msc_dict, system_msg):
    for i in msc_dict:
        i['role'] = "Advisor" if not i['from_user'] else "User"
    for i in system_msg:
        msc_dict.append(dict(role='System', text=i['text'], ts_ms=i['ts_ms']))
    msc_dict.sort(key=lambda x: x['ts_ms'])
    return msc_dict

@script.command("build_not_extend_order_by_llm_tasks")
def build_not_extend_order_by_llm_tasks():
    recharge_data = tools.load_json("./data/order_ids_with_time.json")
    order_data = tools.load_jsonl("/data/shi/repos/light-data/data/pi_first_order_and_attrs.jsonl")

    # type_name = '充值且消费'
    type_name = '充值不消费'
    order_id2purchase_ts_ms = {}
    for i in recharge_data:
        if i['group_type'] not in ['真人', '机器人']:
            continue
        if i['purchase_type'] != type_name:
            continue
        for j in i['relate_order']:
            order_id2purchase_ts_ms[j['order_id']] = j['purchase_ts_ms']

    target_order_ids = random.choices(list(order_id2purchase_ts_ms.keys()), k=200)
    prompts = []

    for idx, i in enumerate(order_data):
        if i['order_id'] not in target_order_ids:
            continue
        order_msg = [i for i in i['msc_dict'] if i['is_easy'] == False]
        purchase_ts_ms = order_id2purchase_ts_ms[i['order_id']]
        role_dict = convert_msc_dict_to_role(order_msg, [dict(text='User purchase credit', ts_ms=purchase_ts_ms)])
        msc_prompt = psychic_tool.build_msc_by_role(role_dict)
        prompts.append("--- order idx: {} ---".format(idx))
        prompts.append(msc_prompt)
        prompts.append("--- order idx: {} ---".format(idx))

    with open("./tmp/pi_debug_prompt_{}.txt".format(type_name), "w") as f:
        f.write("\n".join(prompts))
        cprint("write prompt to", "./tmp/pi_debug_prompt_{}.txt".format(type_name))

    tools.save2jsonl(target_order_ids, "./data/target_order_ids.jsonl")

@script.command("analyze_recharge_amount_by_type")
def analyze_recharge_amount_by_type():
    """
    寻找出用户在订单内充值, 但是没有续费订单的原因
    按用户类型（虚拟机器人、机器人、真人、批皮真人）分别统计充值金额分档
    """
    data = tools.load_jsonl("/data/shi/repos/light-data/data/pi_first_order_and_attrs.jsonl")
    
    # 加载批皮真人star_id列表
    clone_pi_human_star_id = open("./data/pi_clone_star_ids.txt", "r").read()
    
    filtered_data = []
    counter = Counter()
    
    # 按用户类型和充值消费状态统计充值金额
    user_type_stats = {
        '虚拟机器人': {'充值且消费': Counter(), '充值不消费': Counter()},
        '机器人': {'充值且消费': Counter(), '充值不消费': Counter()},
        '真人': {'充值且消费': Counter(), '充值不消费': Counter()},
        '批皮真人': {'充值且消费': Counter(), '充值不消费': Counter()},
    }
    
    def get_price_bucket(price):
        """将价格按优化规则分档"""
        try:
            price = float(price)
            if price <= 0:
                return "0"
            elif price <= 5:
                # 0-5元细分为单个整数
                return str(int(price))
            else:
                # 5元以上按5元间隔分档
                bucket = int(price // 5) * 5
                return f"{bucket}-{bucket+5}"
        except (ValueError, TypeError):
            return "0"
    
    def get_user_type(item):
        """判断用户类型"""
        try:
            if item.get('is_robot') == 10:
                # 机器人订单
                star_info = item.get('star_info', {})
                star_type = star_info.get('starType')
                if star_type == 1:
                    return '虚拟机器人'
                elif star_type == 2:
                    return '机器人'
                else:
                    return '机器人'
            else:
                # 真人订单
                order_id = item.get('order_id', '')
                try:
                    _, star_id, _ = order_id.split("_")
                    if star_id in clone_pi_human_star_id:
                        return '批皮真人'
                    else:
                        return '真人'
                except:
                    return '真人'
        except Exception:
            return '未知类型'
    
    for item in data:
        # 1. 基础数据检查
        if not item.get('msc_dict'):
            counter['没有订单消息'] += 1
            continue
            
        if not item.get('purchase_record'):
            counter['没有充值记录'] += 1
            continue
            
        # 2. 获取订单时间范围
        order_msgs = [m for m in item['msc_dict'] if m.get('is_easy') == False]
        if not order_msgs:
            counter['没有有效订单消息'] += 1
            continue
            
        order_start_time = min(m['ts_ms'] for m in order_msgs)
        order_end_time = max(m['ts_ms'] for m in order_msgs)
        
        # 3. 检查订单内是否有充值
        has_recharge_in_order = False
        recharge_events_in_order = []
        
        for recharge in item['purchase_record']:
            if recharge.get('is_refund') == 1:
                continue
                
            # 获取充值时间
            recharge_time = None
            for field in ['create_at', 'created_at', 'timestamp', 'time', 'ts', 'ts_ms']:
                if field in recharge:
                    recharge_time = recharge[field]
                    break
            
            if recharge_time and order_start_time <= recharge_time <= order_end_time:
                has_recharge_in_order = True
                recharge_events_in_order.append(recharge)
        
        if not has_recharge_in_order:
            counter['订单内无充值'] += 1
            continue
            
        # 4. 检查是否有续费订单
        has_extend_order = False
        if item.get('orders'):
            for order in item['orders']:
                if order.get('type') == 'extend':
                    has_extend_order = True
                    break
        
        if has_extend_order:
            counter['有续费订单'] += 1
            continue
            
        # 5. 判断用户类型和充值消费状态
        user_type = get_user_type(item)
        is_direct_conversion = item['order_price'] > 0
        recharge_type = '充值且消费' if is_direct_conversion else '充值不消费'
        
        # 6. 统计充值金额分档
        for recharge in recharge_events_in_order:
            price = recharge.get('data', {}).get('productInfo', {}).get('iap', {}).get('price', 0)
            bucket = get_price_bucket(price)
            user_type_stats[user_type][recharge_type][bucket] += 1
        
        # 7. 符合条件的记录
        filtered_item = {
            'order_id': item.get('order_id'),
            'user_id': item.get('user_id'),
            'star_id': item.get('star_id'),
            'user_type': user_type,
            'recharge_type': recharge_type,
            'recharge_events': recharge_events_in_order,
            'order_start_time': order_start_time,
            'order_end_time': order_end_time,
            'duration_minute': (order_end_time - order_start_time) / 60000,
            'original_data': item
        }
        
        filtered_data.append(filtered_item)
        counter['符合条件'] += 1
    
    # 保存结果
    tools.save2jsonl(filtered_data, "./data/users_recharged_but_no_extend_order.jsonl")
    
    # 按新格式导出order_id和时间信息
    order_export = []
    
    # 为每个用户类型创建导出记录
    for user_type in user_type_stats:
        if user_type not in user_type_stats:
            continue
            
        # 充值且消费
        paid_orders = []
        for item in filtered_data:
            if item.get('user_type') == user_type and item['original_data']['order_price'] > 0:
                # 获取订单内首次充值时间
                purchase_ts = None
                for recharge in item['recharge_events']:
                    recharge_time = None
                    for field in ['create_at', 'created_at', 'timestamp', 'time', 'ts', 'ts_ms']:
                        if field in recharge:
                            recharge_time = recharge[field]
                            break
                    if recharge_time:
                        purchase_ts = recharge_time
                        break
                
                paid_orders.append({
                    "order_id": item['order_id'],
                    "purchase_ts_ms": purchase_ts or 0
                })
        
        if paid_orders:
            order_export.append({
                "group_type": user_type,
                "purchase_type": "充值且消费",
                "relate_order": paid_orders
            })
        
        # 充值不消费
        unpaid_orders = []
        for item in filtered_data:
            if item.get('user_type') == user_type and item['original_data']['order_price'] == 0:
                # 获取订单内首次充值时间
                purchase_ts = None
                for recharge in item['recharge_events']:
                    recharge_time = None
                    for field in ['create_at', 'created_at', 'timestamp', 'time', 'ts', 'ts_ms']:
                        if field in recharge:
                            recharge_time = recharge[field]
                            break
                    if recharge_time:
                        purchase_ts = recharge_time
                        break
                
                unpaid_orders.append({
                    "order_id": item['order_id'],
                    "purchase_ts_ms": purchase_ts or 0
                })
        
        if unpaid_orders:
            order_export.append({
                "group_type": user_type,
                "purchase_type": "充值不消费",
                "relate_order": unpaid_orders
            })
    
    # 保存导出数据
    tools.save2json(order_export, "./data/order_ids_with_time.json")
    
    # 输出统计信息
    tools.rich_print_counter(counter, title="筛选结果统计")
    
    # 输出各用户类型的充值金额分档统计
    for user_type in user_type_stats:
        if user_type not in user_type_stats:
            continue
            
        stats = user_type_stats[user_type]
        paid_counts = stats['充值且消费']
        unpaid_counts = stats['充值不消费']
        
        # 获取该用户类型的所有金额档位
        all_buckets = set(paid_counts.keys()) | set(unpaid_counts.keys())
        
        def sort_key(bucket):
            try:
                if '-' in bucket:
                    return int(bucket.split('-')[0])
                else:
                    return int(bucket)
            except:
                return 0
        
        all_buckets = sorted(all_buckets, key=sort_key)
        
        # 计算该用户类型的总计
        total_paid = sum(paid_counts.values())
        total_unpaid = sum(unpaid_counts.values())
        total_all = total_paid + total_unpaid
        
        if total_all == 0:
            continue
            
        print(f"\n[bold]{user_type}[/bold]")
        print(f"总计: 充值且消费 {total_paid} 次, 充值不消费 {total_unpaid} 次, 总计 {total_all} 次")
        print(f"[bold]金额档位 | 充值且消费 | 充值不消费 | 占比差异[/bold]")
        print("-" * 50)
        
        for bucket in all_buckets:
            paid_count = paid_counts[bucket]
            unpaid_count = unpaid_counts[bucket]
            
            paid_rate = paid_count / total_all * 100 if total_all > 0 else 0
            unpaid_rate = unpaid_count / total_all * 100 if total_all > 0 else 0
            
            print(f"{bucket:>6} | {paid_count:>8} ({paid_rate:>5.1f}%) | {unpaid_count:>8} ({unpaid_rate:>5.1f}%) | {abs(paid_rate - unpaid_rate):>6.1f}%")
    
    # 保存详细统计结果
    tools.save2json({
        '充值金额分档统计': {k: dict(v) for k, v in user_type_stats.items()},
        '总计': {user_type: {
            '充值且消费': sum(user_type_stats[user_type]['充值且消费'].values()),
            '充值不消费': sum(user_type_stats[user_type]['充值不消费'].values()),
            '总计': sum(user_type_stats[user_type]['充值且消费'].values()) + 
                   sum(user_type_stats[user_type]['充值不消费'].values())
        } for user_type in user_type_stats}
    }, "./data/recharge_amount_analysis_by_type.json")
    
    # 输出导出结果摘要
    print(f"\n[green]已导出order_id数据到: ./data/order_ids_with_time.json[/green]")
    print(f"共导出 {len(order_export)} 个分组")
    
    for group in order_export:
        print(f"{group['group_type']} - {group['purchase_type']}: {len(group['relate_order'])} 个订单")

@script.command("analyze_reply_score_correlation")
def analyze_reply_score_correlation():
    """
    分析回应用户问题分数与转化率的相关性
    1. 分析回应用户问题的分数和直接转化率的关系
    2. 分析回应用户问题分数和充值但不消费的关系
    分数是枚举值：0, 1, 2
    """
    # 加载回应用户问题分数数据
    reply_data = tools.load_jsonl("/data/shi/gen/pi_reply_user_question_tasks.jsonl.done")
    order_id2reply_score = {}
    for item in reply_data:
        if item['res']['reply_user_question_score'] != -1:
            order_id2reply_score[item['order_id']] = item['res']['reply_user_question_score']
    
    # 加载订单数据
    path = "/data/shi/repos/light-data/data/pi_first_order_and_attrs.jsonl"
    all_data = tools.load_jsonl(path)
    
    # 过滤和处理数据
    virtual_robot_data = []      # 虚拟机器人 starType == 1
    robot_data = []              # 机器人 starType == 2
    non_clone_human_data = []    # 非批皮真人 starType == 0 and star_id not in clone list
    clone_human_data = []        # 批皮真人 starType == 0 and star_id in clone list
    
    clone_pi_human_star_id = open("./data/pi_clone_star_ids.txt", "r").read()
    
    counter = Counter()
    for item in all_data:
        # 基础过滤条件
        if not item.get('msc_dict') or len(item['msc_dict']) == 0:
            counter['msc_dict is empty'] += 1
            continue
        if not item['data']['isFirstOrder']:
            counter['isFirstOrder is False'] += 1
            continue
        if item['user_info']['platform'] == 'web':
            counter['platform is web'] += 1
            continue
        if item['discount'].get('threeMinutesFree', 0) != 1:
            counter['threeMinutesFree is not 1'] += 1
            continue
        if item['order_id'] not in order_id2reply_score:
            counter['order_id not in order_id2reply_score'] += 1
            continue
            
        # 从order_id中提取star_id
        order_id = item['order_id']
        try:
            _, star_id, _ = order_id.split("_")
        except:
            continue
            
        if 'starType' not in item['star_info']:
            counter['starType not in star_info'] += 1
            continue
        # 根据starType和star_id进行分类
        if item.get('is_robot') == 10:  # 机器人订单
            if item['star_info']['starType'] == 1:
                virtual_robot_data.append(item)
            elif item['star_info']['starType'] == 2:
                robot_data.append(item)
        else:  # 真人订单
            # if item['star_info']['starType'] == 0:
            if star_id in clone_pi_human_star_id:
                clone_human_data.append(item)
            else:
                non_clone_human_data.append(item)
    
    def analyze_by_score_enum(data, title):
        """按枚举分数值分析转化率"""
        score_values = [0, 1, 2]
        results = {}
        
        # 先统计各分数的总订单数
        score_counts = {score: 0 for score in score_values}
        for order in data:
            if order['order_id'] not in order_id2reply_score:
                counter['order_id not in order_id2reply_score'] += 1
                continue
                
            score = order_id2reply_score[order['order_id']]
            if score in score_counts:
                score_counts[score] += 1
        
        total_valid_orders = sum(score_counts.values())
        
        for score_value in score_values:
            range_orders = []
            direct_conversion_orders = []
            recharge_only_orders = []
            
            for order in data:
                if order['order_id'] not in order_id2reply_score:
                    continue
                    
                score = order_id2reply_score[order['order_id']]
                if score == score_value:
                    range_orders.append(order)
                    
                    # 检查直接转化率（order_price > 0）
                    if order['order_price'] > 0:
                        direct_conversion_orders.append(order)
                    
                    # 检查充值但不消费（有充值记录但order_price == 0）
                    order_msgs = [m for m in order.get('msc_dict', []) if m.get('is_easy') == False]
                    if not order_msgs:
                        continue
                    
                    order_start_time = min(m['ts_ms'] for m in order_msgs)
                    order_end_time = max(m['ts_ms'] for m in order_msgs)

                    has_recharge_in_order = False
                    for p in order.get('purchase_record', []):
                        if p.get('is_refund') == 1:
                            continue
                        
                        p_time = None
                        for field in ['create_at', 'created_at', 'timestamp', 'time', 'ts', 'ts_ms']:
                            if field in p:
                                p_time = p[field]
                                break
                                
                        if p_time and order_start_time <= p_time <= order_end_time:
                            has_recharge_in_order = True
                            break

                    if has_recharge_in_order and order['order_price'] == 0:
                        recharge_only_orders.append(order)
            
            total_orders = len(range_orders)
            score_proportion = (score_counts[score_value] / total_valid_orders * 100) if total_valid_orders > 0 else 0
            direct_conversion_rate = len(direct_conversion_orders) / total_orders * 100 if total_orders > 0 else 0
            recharge_only_rate = len(recharge_only_orders) / total_orders * 100 if total_orders > 0 else 0
            
            results[score_value] = {
                'total_orders': total_orders,
                'score_proportion': score_proportion,
                'direct_conversion_rate': direct_conversion_rate,
                'recharge_only_rate': recharge_only_rate,
                'direct_conversion_count': len(direct_conversion_orders),
                'recharge_only_count': len(recharge_only_orders)
            }
        
        return results
    tools.rich_print_counter(counter)
    
    # 分析各个类别
    categories = [
        (virtual_robot_data, "虚拟机器人"),
        (robot_data, "机器人"),
        (non_clone_human_data, "非批皮真人"),
        (clone_human_data, "批皮真人")
    ]
    
    console.print(f"\n[bold]回应用户问题分数与转化率相关性分析[/bold]")
    
    all_results = {}
    
    for data, title in categories:
        if len(data) > 0:
            console.print(f"\n[bold]{title} - 订单总数: {len(data)}[/bold]")
            
            results = analyze_by_score_enum(data, title)
            all_results[title] = results
            
            for score_value in [0, 1, 2]:
                if score_value in results:
                    data = results[score_value]
                    console.print(f"  分数{score_value}: "
                                 f"订单数={data['total_orders']}, "
                                 f"分数占比={data['score_proportion']:.2f}%, "
                                 f"直转率={data['direct_conversion_rate']:.2f}%, "
                                 f"充值不消费率={data['recharge_only_rate']:.2f}%")
        else:
            console.print(f"\n[bold]{title} - 无数据[/bold]")
    
    # 保存详细数据用于进一步分析
    tools.save2json(all_results, "./data/reply_score_correlation_analysis_detailed.json")
    console.print(f"\n[green]详细分析结果已保存到 ./data/reply_score_correlation_analysis_detailed.json[/green]")

@script.command("convert_ruq_data_for_query")
def convert_ruq_data():
    # 加载回应用户问题分数数据
    reply_data = tools.load_jsonl("/data/shi/gen/pi_reply_user_question_tasks.jsonl.done")
    final_data = []
    for i in reply_data:
        if i['res']['reply_user_question_score'] == -1:
            continue

        final_data.append(dict(
            order_id=i['order_id'],
            ruq_score=i['res']['reply_user_question_score'],
            ruq_msg_idxs=i['res']['related_msg_idxs'],
            ruq_think=i['think'],
        ))
    tools.save2jsonl(final_data, "./data/pi_reply_user_question.for_query.jsonl")


def get_order_attrs(item):
    """为订单打上各种标签"""
    attrs = {}

    # --- 0. 预处理: 提取订单和充值时间 ---
    order_msgs = [m for m in item.get('msc_dict', []) if m.get('is_easy') is False]
    if not order_msgs:
        return {}  # 没有有效消息，无法计算属性

    order_start_time = min(m['ts_ms'] for m in order_msgs)
    order_end_time = max(m['ts_ms'] for m in order_msgs)

    purchase_ts_list = []
    for p in item.get('purchase_record', []):
        if p.get('is_refund') == 1:
            continue
        p_time = p['created_at']
        if p_time:
            purchase_ts_list.append(p_time)

    # --- 1. advisor_group: [虚拟机器人，机器人，真人，批皮真人] ---
    try:
        with open("./data/pi_clone_star_ids.txt", "r") as f:
            clone_pi_human_star_id = f.read()
        if item.get('is_robot') == 10:
            star_info = item.get('star_info', {})
            star_type = star_info.get('starType')
            if star_type == 1:
                attrs['advisor_group'] = '虚拟机器人'
            elif star_type == 2:
                attrs['advisor_group'] = '批皮机器人'
            else:
                attrs['advisor_group'] = '虚拟机器人'  # 默认为机器人
        else:
            try:
                order_id = item.get('order_id', '')
                _, star_id, _ = order_id.split("_")
                if star_id in clone_pi_human_star_id:
                    attrs['advisor_group'] = '批皮组真人'
                else:
                    attrs['advisor_group'] = '真人'
            except (ValueError, IndexError):
                attrs['advisor_group'] = '真人'  # order_id格式不符时默认为真人
    except Exception:
        attrs['advisor_group'] = '未知类型'

    # --- 2. 是否金主: [True, False] ---
    # 定义：在当前订单开始前，用户已经有过充值记录
    is_gold_user = False
    if purchase_ts_list:
        if min(purchase_ts_list) < order_start_time:
            is_gold_user = True
    attrs['gold_user'] = '金主' if is_gold_user else '非金主'

    # --- 3. 首单内充值: [True, False] ---
    # 定义：在当前首单的开始和结束时间之间，有充值记录 (非金主用户)
    recharge_in_order = False
    if not is_gold_user:
        for ts in purchase_ts_list:
            if order_start_time <= ts <= order_end_time:
                recharge_in_order = True
                break
    attrs['recharge_in_order'] = '订单内充值' if recharge_in_order else '订单内无充值'

    # --- 4. 首单直转: [True, False] ---
    # 定义：订单价格大于0，意味着用户在订单内直接消费了
    direct_conversion = item.get('order_price', 0) > 0
    attrs['direct_conversion'] = '直转' if direct_conversion else '非直转'

    # --- 5. 充值与消费的情况： [充值不消费，充值消费, 无充值] ---
    # 定义：分析订单内的充值和消费情况
    if recharge_in_order:
        if direct_conversion:
            recharge_spend_status = '充值且消费'
        else:
            recharge_spend_status = '充值不消费'
    else:
        recharge_spend_status = '无充值消费'
    attrs['recharge_spend_status'] = recharge_spend_status

    return attrs


subitem2prompt_template = {
    "reading_detail": prompt_template.metrice_2_reading_detail,
    "reading_detail_v2": prompt_template.metrice_2_reading_detail_v2,
    "rush_order": prompt_template.metrics_3_rush_order,
    "before_reading": prompt_template.metrics_4_before_reading,
    "reply_user_question_v2": prompt_template.metrics_5_reply_user_question,
    "reply_user_question_v3": prompt_template.ruq_v3,
}

@script.command("export_ruq_v2_tasks_from_base_data")
def export_ruq_v2_from_base_data():
    """从base数据中找pi优秀真人订单数据捞2分语料"""
    # file_path = "/data3/public/data/sft_data.sum.v8.1.jsonl.with_sum"
    # data = tools.yield_jsonl(file_path)
    data = tools.yield_jsonl("/data3/public/data/v6_v8_src/base_train.sum.v8.jsonl")
    high_level_star_id = tools.load_json("./data/pi_high_level_star_ids.json")

    counter = Counter()
    tasks = []
    for item in tqdm(data):
        all_order_ids = set(i['order_id'] for i in item['conversation'] if i['order_id'])
        if len(all_order_ids) <= 2:
            counter['len(all_order_ids) <= 2'] += 1
            continue
        star_id = item['info']['star_id']

        if star_id not in high_level_star_id:
            counter['star_id not in high_level_star_id'] += 1
            continue
        before_3_min_msgs = [
            i
            for i in item["conversation"]
            if i["ts_ms"] < item["conversation"][0]["ts_ms"] + 3 * 60 * 1000
        ]
        msc_prompt = psychic_tool.build_xml_prompt_by_msc_dict(before_3_min_msgs)
        prompt = prompt_template.metrics_5_reply_user_question.format(msc_prompt=msc_prompt)
        task_item = dict(
            order_id=list(all_order_ids)[0],
            prompt=prompt,
            task_item='reply_user_question_v2',
            advisor_group='真人',
            **item['info'],
        )
        tasks.append(task_item)
    tools.rich_print_counter(counter)
    tools.save2jsonl(tasks, "/data/shi/gen/pi_convert/reply_user_question_v2.from_base_data.jsonl")

@script.command("export_metrics_evaluate_tasks")
@click.option("--task_item_name", required=True, help="任务项", type=click.Choice(subitem2prompt_template.keys()))
def export_metrics_evaluate_tasks(task_item_name):
    # recharge_data = tools.load_json("./data/order_ids_with_time.json")
    order_data = tools.load_jsonl("/data/shi/repos/light-data/data/pi_first_order_and_attrs.jsonl")

    now_ts_ms = int(time.time() * 1000)
    one_month_ms = 30 * 24 * 60 * 60 * 1000  * 12
    random.seed(74751)

    name2prompt = subitem2prompt_template

    if task_item_name not in name2prompt:
        raise ValueError(f"unknown task_item: {task_item_name}")

    tasks = []
    
    all_attrs = []
    
    for i in order_data:
        order_id = i['order_id']
        _, _, ts_ms = order_id.split("_")
        ts_ms = int(ts_ms)

        if now_ts_ms - ts_ms > one_month_ms:
            continue

        before_3_min_msgs = [i for i in i['msc_dict'] if i['ts_ms'] < ts_ms + 3 * 60 * 1000]
        if len(before_3_min_msgs) == 0:
            continue

        order_attrs = get_order_attrs(i)

        if order_attrs['advisor_group'] in ['虚拟机器人', '批皮组真人']:
            continue

        if order_attrs['recharge_in_order'] == '订单内无充值' and random.random() > 0.3:
            continue

        msc_prompt = psychic_tool.build_xml_prompt_by_msc_dict(before_3_min_msgs)

        all_attrs.append(order_attrs)
        for name, metrice_prompt in name2prompt.items():
            if name != task_item_name:
                continue
            prompt = metrice_prompt.format(msc_prompt=msc_prompt)
            task_item = dict(
                order_id=order_id,
                prompt=prompt,
                task_item=name,
                **order_attrs # 传递订单属性
            )
            tasks.append(task_item)

    # 在保存任务前查看各属性的分布
    if all_attrs and False:
        console.print("\n[bold]订单属性分布统计:[/bold]")
        
        for attr_key in ['advisor_group', 'gold_user', 'recharge_in_order', 'direct_conversion', 'recharge_spend_status']:
            attr_counter = Counter()
            for attrs in all_attrs:
                if attr_key in attrs:
                    attr_counter[attrs[attr_key]] += 1
            
            if attr_counter:
                tools.rich_print_counter(attr_counter, title=f"{attr_key} 分布")

    gen_base = "/data/shi/gen/pi_convert/"
    save_path = os.path.join(gen_base, f"metrics_evaluate_tasks.{task_item_name}.jsonl")
    
    console.print(f"\n[green]准备保存 {len(tasks)} 个任务到 {save_path}[/green]")
    input("check?")
    tools.save2jsonl(tasks, save_path)
    
    if task_item_name == "reply_user_question_v2":
        gen_config = dict(
            gen_type='list_of_dict',
            require_keys=['reply_user_question_score', 'related_user_question_msg_idxs', 'related_advisor_response_idxs'],
            model_keywords="doubao-seed-1-6-250615",
            system_prompt=prompt_template.system_template,
            generate_config={
                "temperature": 0.7,
                "max_tokens": 2048,
            }
        )
    elif task_item_name == "reply_user_question_v3":
        gen_config = dict(
            gen_type="list_of_dict",
            require_keys=['scene', 'related_msg_idxs', 'response_score'],
            model_keywords="doubao-seed-1-6-250615",
            system_prompt="",
            generate_config={
                "temperature": 1.1,
                "max_tokens": 2048,
                "top_p":0.95
            }
        )
    else:
        gen_config = dict(
            gen_type="dict",
            require_keys=['rating', 'sample_reason'],
            model_keywords="doubao-seed-1-6-250615",
            system_prompt=prompt_template.system_template,
            generate_config={
                "temperature": 0.7,
                "max_tokens": 2048,
            }
        )
    tools.save2json(gen_config, os.path.join(gen_base, f"metrics_evaluate_tasks.{task_item_name}.json.config"))


def _calculate_and_print_stats(processed_data, group_keys, value_key):
    """
    通用函数，根据指定的键对数据进行分组，并计算目标值的统计信息。
    使用 rich.table 来展示结果，提供更灵活的表格布局。
    """
    from rich.table import Table
    from rich.console import Console
    
    console = Console()
    grouped_data = collections.defaultdict(list)
    for item in processed_data:
        key = tuple(item[k] for k in group_keys)
        grouped_data[key].append(item[value_key])

    # 为了保证输出顺序的一致性，对分组后的数据进行排序
    sorted_grouped_data = sorted(grouped_data.items(), key=lambda x: str(x[0]))

    # 创建表格
    table = Table(show_header=True, header_style="bold magenta")
    
    # 添加分组列
    group_header = " ".join(group_keys)
    table.add_column(group_header, style="cyan", no_wrap=True)
    
    # 添加样本总数列
    table.add_column("样本总数", style="green", justify="right")
    
    # 动态收集所有可能的值作为列
    all_values = set()
    for values in grouped_data.values():
        all_values.update(values)
    
    # 按值排序并添加为列
    sorted_values = sorted(all_values, key=lambda x: str(x))
    for value in sorted_values:
        table.add_column(f"{value}", style="yellow", justify="center")

    # 填充表格数据
    for group_key_tuple, values in sorted_grouped_data:
        # 将分组键元组转换为可读的字符串
        group_name = " ".join(map(str, group_key_tuple))
        
        # 计算统计信息
        value_counts = collections.Counter(values)
        total_count = len(values)
        
        # 准备行数据
        row_data = [group_name, str(total_count)]
        
        # 为每个可能的值添加统计信息
        for value in sorted_values:
            count = value_counts.get(value, 0)
            rate = round(count / total_count * 100, 2) if total_count > 0 else 0
            cell_content = f"{rate}% ({count})"
            row_data.append(cell_content)
        
        table.add_row(*row_data)
    
    # 打印表格
    console.print(table)


def _analyze_conversion_by_advisor_group_and_rating(processed_data, task_item_name):
    """
    按 advisor_group 分组，分析不同 rating 下的直转率。
    """
    from rich.console import Console

    console = Console()
    
    # 1. 按 advisor_group 对数据进行分组
    data_by_advisor_group = collections.defaultdict(list)
    for item in processed_data:
        if 'advisor_group' in item:
            data_by_advisor_group[item['advisor_group']].append(item)

    cprint(f"\n--- 分析维度: (顾问分组) -> {task_item_name} rating 与直转率关系 ---", style="bold green")

    # 2. 对每个 advisor_group 进行分析和打印
    for advisor_group, group_data in sorted(data_by_advisor_group.items()):
        
        console.print(f"[bold magenta]顾问分组: {advisor_group} (共 {len(group_data)} 个样本)[/bold magenta]")

        # 按 rating 统计
        rating_stats = collections.defaultdict(lambda: {'total': 0, 'direct_conversion': 0})
        total_rated_samples = 0
        for item in group_data:
            rating = item.get('rating')
            if rating is not None:
                total_rated_samples += 1
                rating_stats[rating]['total'] += 1
                if item.get('direct_conversion') == '直转':
                    rating_stats[rating]['direct_conversion'] += 1
        
        # 打印统计结果
        for rating, stats in sorted(rating_stats.items(), key=lambda x: str(x[0])):
            total = stats['total']
            direct_conversions = stats['direct_conversion']
            conversion_rate = (direct_conversions / total * 100) if total > 0 else 0
            score_proportion = (total / total_rated_samples * 100) if total_rated_samples > 0 else 0
            
            console.print(
                f"  [cyan]Rating {str(rating)}[/cyan]: "
                f"订单数=[green]{pad_text(total, 4)}[/green], "
                f"分数占比=[purple]{pad_text(str(round(score_proportion, 2)) + "%", 6)}[/purple], "
                f"直转数=[yellow]{pad_text(direct_conversions, 3)}[/yellow], "
                f"直转率=[bold blue]{pad_text(str(round(conversion_rate, 2)) + "%", 6)}[/bold blue]"
            )

def enum_for_ruq_v3(ruq_scores, mode='A'):
    """
    mode: 首个问题，前两个问题，其他情况
    """
    if not ruq_scores:
        return None
    for i in ruq_scores:
        if i['scene'] == mode:
            return i['response_score']
    return None

def enum_for_reply_user_mutil_question(ruq_scores, mode='首个问题'):
    """
    mode: 首个问题，前两个问题，其他情况
    """
    ruq_scores = [str(i) for i in ruq_scores]
    if 'None' in ruq_scores:
        return None
    if ruq_scores == []:
        return None
    if mode == '最后一个问题' or mode == 'last_question':
        if not ruq_scores:
            return None
        return ruq_scores[-1]
    if mode == '首个问题' or mode == 'first_question':
        return ruq_scores[0]
    if mode == "只有一个问题" or mode == 'one_question':
        if len(ruq_scores) == 1:
            return ruq_scores[0]
        return None
    elif mode == '前两个问题' or mode == 'two_questions':
        if len(ruq_scores) <2:
            return None
        return "-".join(ruq_scores[:2])
    else:
        if len(ruq_scores) < 3:
            return None
        return ">=3个问题 众数为{}".format(tools.get_list_most_item(ruq_scores))
    # elif len(ruq_scores) == 1:
    #     return ruq_scores[0]
    # else:
    #     return None
    # elif len(ruq_scores) == 2:
    #     return "-".join(ruq_scores)
    # else:

@script.command("stat_metrics_evaluate_tasks")
@click.option("--task_item_name", required=True, help="任务项", type=click.Choice(subitem2prompt_template.keys()))
@click.option("--mode", default="首个问题")
def stat_metrics_evaluate_tasks(task_item_name, mode):
    path = tools.path_choose("/data/shi/gen/pi_convert/", "done")
    data = tools.load_jsonl(path)

    # --- 数据预处理 ---
    processed_data = []
    for_query_data = []
    for item in data:
        if item["task_item"] != task_item_name:
            continue
        # 保留 for_query_data 的逻辑
        value = {}
        if task_item_name != "reply_user_question_v2" and task_item_name != "reply_user_question_v3":
            value[f"{item['task_item']}_score"] = item["res"]["rating"]
            value[f"{item['task_item']}_reason"] = item["res"]["sample_reason"]
            value[f"{item['task_item']}_think"] = item["think"]
            for_query_data.append(dict(
                order_id=item["order_id"],
                **value
            ))
        if item['advisor_group'] in ['虚拟机器人', '批皮组真人']:
            continue

        if task_item_name == 'reading_detail' and item['res']['rating'] == 3:
            continue
        # if item['res']['rating'] not in [-1, 0, 1, 2]:
        #     continue

        if task_item_name == "reply_user_question_v2":
            item['rating'] = enum_for_reply_user_mutil_question([i['reply_user_question_score'] for i in item['res']], mode)
        elif task_item_name == "reply_user_question_v3":
            item['rating'] = enum_for_ruq_v3(item['res'], mode)
        else:
            item['rating'] = item['res']['rating']

        if item['rating'] is None:
            continue
        item['purchased'] = "无充值" if "无充值" in item['recharge_spend_status'] else "有充值"
        processed_data.append(item)

    if task_item_name == 'reply_user_question_v2':
        task_item_name += ' {}'.format(mode)
    # --- 调用通用函数进行多维度统计分析 ---
    # cprint("\n--- 分析维度: (顾问, 充值消费行为) -> rating 分布 ---", style="bold green")
    # _calculate_and_print_stats(processed_data, ['advisor_group', 'recharge_spend_status'], 'rating')
    
    _analyze_conversion_by_advisor_group_and_rating(processed_data, task_item_name)

    # cprint("\n--- 分析维度: (顾问, 直转) -> ({}) rating 分布 ---".format(task_item_name), style="bold green")
    # _calculate_and_print_stats(processed_data, ['direct_conversion', 'advisor_group'], 'rating')

    cprint("\n--- 分析维度: (消费行为) -> ({}) rating 分布 ---".format(task_item_name), style="bold green")
    _calculate_and_print_stats(processed_data, ['recharge_spend_status'], 'rating')

    cprint("\n--- 分析维度: (充值) -> ({}) rating 分布 ---".format(task_item_name), style="bold green")
    _calculate_and_print_stats(processed_data, ['purchased'], 'rating')
    
    # cprint("\n--- 分析维度: (用户类型) -> ({}) rating 分布 ---".format(task_item_name), style="bold green")
    # _calculate_and_print_stats(processed_data, ['advisor_group'], 'rating')

    cprint("\n--- 分析维度: (直转) -> ({}) rating 分布 ---".format(task_item_name), style="bold green")
    _calculate_and_print_stats(processed_data, ['direct_conversion'], 'rating')

@script.command("export_ruq_v2_for_query")
def export_ruq_v2_for_query():
    data = tools.load_jsonl("/data/shi/gen/pi_convert/metrics_evaluate_tasks.reply_user_question_v2.into_reading_msg_idx_fixed.done.jsonl")
    for_query_data = []
    enum_conditions = ['first_question', 'two_questions', 'last_question', 'one_question', 'multiple_questions']
    
    # 新增：按机器人和真人回应方式分组的数据
    robot_direct_responses = []
    human_direct_responses = []
    robot_indirect_responses = []
    human_indirect_responses = []
    
    # 加载订单数据用于构建prompt
    order_data = tools.load_jsonl("/data/shi/repos/light-data/data/pi_first_order_and_attrs.jsonl")
    order_id2order = {item['order_id']: item for item in order_data}
    
    for item in data:
        for_query_data.append(dict(
            order_id=item['order_id'],
            ruq_v2='true',
            ruq_v2_raw=item['res'],
            ruq_v2_think=item['think']
        ))
        
        # 新增：分析回应方式并分类
        order_id = item['order_id']
        if order_id in order_id2order:
            order_info = order_id2order[order_id]
            order_attrs = get_order_attrs(order_info)
            
            # 获取回应分数和相关信息
            valid_scores = [r.get('reply_user_question_score', -1) for r in item['res'] if r.get('reply_user_question_score', -1) != -1]
            if valid_scores:
                # 使用首个问题的分数作为主要分类依据
                main_score = valid_scores[0]
                
                # 获取相关的消息索引
                # related_msg_idxs = []
                related_msg_idx2score = {}
                for res_item in item['res']:
                    if res_item.get('reply_user_question_score', -1) != -1:
                        # if 'related_user_question_msg_idxs' in res_item:
                        #     if isinstance(res_item['related_user_question_msg_idxs'], list):
                        #         import pdb;pdb.set_trace()
                        #         related_msg_idxs.extend(res_item['related_user_question_msg_idxs'])
                        #     elif isinstance(res_item['related_user_question_msg_idxs'], int):
                        #         related_msg_idxs.append(res_item['related_user_question_msg_idxs'])
                        if 'related_advisor_response_msg_idxs' in res_item:
                            if isinstance(res_item['related_advisor_response_msg_idxs'], list):
                                related_msg_idx2score.update({i: res_item['reply_user_question_score'] for i in res_item['related_advisor_response_msg_idxs']})
                            elif isinstance(res_item['related_advisor_response_msg_idxs'], int):
                                related_msg_idx2score[res_item['related_advisor_response_msg_idxs']] = res_item['reply_user_question_score']
                        if 'related_advisor_response_idxs' in res_item:
                            if isinstance(res_item['related_advisor_response_idxs'], list):
                                related_msg_idx2score.update({i: res_item['reply_user_question_score'] for i in res_item['related_advisor_response_idxs']})
                            elif isinstance(res_item['related_advisor_response_idxs'], int):
                                related_msg_idx2score[res_item['related_advisor_response_idxs']] = res_item['reply_user_question_score']
                # 构建包含msg_idx标记的prompt
                msc_dict = order_info.get('msc_dict', [])
                prompt_with_markers = _build_prompt_with_msg_markers(msc_dict, related_msg_idx2score)
                if not prompt_with_markers:
                    continue
                
                # 分类数据
                response_data = {
                    'order_id': order_id,
                    'score': main_score,
                    'prompt_with_markers': prompt_with_markers,
                    'advisor_group': order_attrs.get('advisor_group', '未知类型'),
                    'all_scores': valid_scores,
                    'raw_res': item['res'],
                    'think': item.get('think', '')
                }
                
                # 根据分数和顾问类型分类
                if main_score == 2:  # 直接回应
                    if order_attrs.get('advisor_group') in ['虚拟机器人', '批皮机器人']:
                        robot_direct_responses.append(response_data)
                    elif order_attrs.get('advisor_group') in ['真人', '批皮组真人']:
                        human_direct_responses.append(response_data)
                elif main_score == 1:  # 间接回应
                    if order_attrs.get('advisor_group') in ['虚拟机器人', '批皮机器人']:
                        robot_indirect_responses.append(response_data)
                    elif order_attrs.get('advisor_group') in ['真人', '批皮组真人']:
                        human_indirect_responses.append(response_data)
        
        for cond in enum_conditions:
            base = dict(
                order_id=item['order_id'],
            )
            key = f"ruq_v2_{cond}"
            val = enum_for_reply_user_mutil_question([i['reply_user_question_score'] for i in item['res']], cond)
            if val is None:
                continue
            base[key] = val
            base['ruq_v2_raw'] = item['res']
            for_query_data.append(base)

    # 导出分类数据到txt文件
    _export_categorized_responses_to_txt(
        robot_direct_responses, human_direct_responses,
        robot_indirect_responses, human_indirect_responses
    )

    for cond in enum_conditions:
        print("查询条件: ruq_v2_{}".format(cond))
    tools.save2jsonl(for_query_data, "./data/pi_ruq_v2_for_query.jsonl")


def _build_prompt_with_msg_markers(msc_dict, related_msg_idx2score):
    """
    构建包含msg_idx标记的prompt
    在相关的消息前后添加标记
    """
    if not msc_dict:
        return ""
    
    marked_messages = []
    before_3_min_msgs = [i for i in msc_dict if i['ts_ms'] < msc_dict[0]['ts_ms'] + 3 * 60 * 1000]
    contain_marked_msg = False
    for i, msg in enumerate(before_3_min_msgs):
        msg_text = msg.get('text', '')
        # msg_idx = msg.get('msg_idx', i)
        msg_idx = i
        
        # 如果是相关消息，添加标记
        if msg_idx in related_msg_idx2score:
            score = related_msg_idx2score[msg_idx]
            msg_text = f"[MSG_IDX:{msg_idx}] {msg_text} [/MSG_IDX:{msg_idx}] [score={score}]"
            contain_marked_msg = True
            # marked_messages.append(msg_text)
        # else:
        #     marked_messages.append(msg_text)
        msg_text = msg_text.replace("\n", " ")
        role = "Advisor:" if not msg.get('from_user') else "User:"
        marked_messages.append(f"{role} {msg_text}")

    if not contain_marked_msg:
        return None
    return "\n".join(marked_messages)


def _export_categorized_responses_to_txt(robot_direct, human_direct, robot_indirect, human_indirect):
    """
    将分类的回应数据导出到txt文件
    """
    categories = [
        ('机器人正面回应用户问题', robot_direct, './test_case/robot_direct_responses.txt'),
        ('真人正面回应用户问题', human_direct, './test_case/human_direct_responses.txt'),
        ('机器人间接回应用户问题', robot_indirect, './test_case/robot_indirect_responses.txt'),
        ('真人间接回应用户问题', human_indirect, './test_case/human_indirect_responses.txt')
    ]
    
    for category_name, data_list, file_path in categories:
        with open(file_path, 'w', encoding='utf-8') as f:
            # f.write(f"=== {category_name} ===\n")
            # f.write(f"总计: {len(data_list)} 个样本\n\n")
            
            data_list = random.sample(data_list, 300)
            for i, item in enumerate(data_list):
                f.write(f"--- 样本 {i+1} ---\n")
                f.write(f"订单ID: {item['order_id']}\n")
                f.write(f"顾问类型: {item['advisor_group']}\n")
                f.write(f"回应分数: {item['score']} (2=直接回应, 1=间接回应, 0=未回应)\n")
                f.write(f"所有问题分数: {item['all_scores']}\n")
                
                
                f.write(f"对话内容 (带消息标记):\n")
                f.write(f"{item['prompt_with_markers']}\n")
                f.write("\n" + "="*50 + "\n\n")
        
        cprint(f"已导出 {category_name} 数据到 {file_path}，共 {len(data_list)} 个样本", style="green")

@script.command("fix_ruq_v2_llm_data")
def fix_ruq_v2_llm_data():
    """
    手动移除一下回应用户问题大模型识别到的在走流程阶段的回复
    """
    path = "/data/shi/gen/pi_convert/metrics_evaluate_tasks.reply_user_question_v2.jsonl.done"
    data = tools.load_jsonl(path)
    into_reading_data = tools.load_jsonl("./data/pi_ruq_v2_into_reading_msg_idx.jsonl")
    order_id2into_reading_idx = {i['order_id']: i['into_reading_idx'] for i in into_reading_data}
    counter = Counter()
    fixed_data = []
    for item in data:
        if item['order_id'] not in order_id2into_reading_idx:
            counter['not found into_reading_idx'] += 1
            continue
        into_reading_idx = order_id2into_reading_idx[item['order_id']]
        fixed_res = []
        for i in item['res']:
            key = 'related_advisor_response_msg_idxs' if 'related_advisor_response_msg_idxs' in i else 'related_advisor_response_idxs'
            if key not in i:
                continue
            if len(i[key]) == 0:
                continue
            if max(i[key]) >= into_reading_idx:
                fixed_res.append(i)

        counter[f'removed {len(item['res']) - len(fixed_res)}'] += 1
        item['old_res'] = item['res']
        item['res'] = fixed_res
        fixed_data.append(item)
    tools.save2jsonl(fixed_data, "/data/shi/gen/pi_convert/metrics_evaluate_tasks.reply_user_question_v2.into_reading_msg_idx_fixed.jsonl")
    tools.rich_print_counter(counter)

@script.command("extract_conv_stage_msg_idx")
def extract_conv_stage_msg_idx():
    """
    获取pi_reply_user_question_v2订单相关的, 进入到conversation_stage=1的msg_idx踩点
    并保存为一个jsonl文件, 存放在./data/下
    """
    # 加载pi_reply_user_question_v2数据
    ruq_data = tools.load_jsonl("/data/shi/gen/pi_convert/metrics_evaluate_tasks.reply_user_question_v2.jsonl.done")
    ruq_order_ids = {item['order_id'] for item in ruq_data}
    
    # 加载订单数据
    order_data = tools.load_jsonl("/data/shi/repos/light-data/data/pi_first_order_and_attrs.jsonl")
    
    results = []
    
    for order in tqdm(order_data, desc="处理订单"):
        order_id = order['order_id']
        if order_id not in ruq_order_ids:
            continue
        msc_dict = order['msc_dict']
        before_3_min_msgs = [i for i in msc_dict if i['ts_ms'] < msc_dict[0]['ts_ms'] + 3 * 60 * 1000]
        into_reading_idx = -1
        for idx in range(len(before_3_min_msgs), 0, -1):
            temp_msc_dict = before_3_min_msgs[:idx+1]
            conv_stage = req_conv_stage_api(temp_msc_dict)
            if conv_stage != 1:
                into_reading_idx = idx + 1
                break
        results.append(dict(order_id=order_id, into_reading_idx=into_reading_idx))

    # 保存结果
    output_path = "./data/pi_ruq_v2_into_reading_msg_idx.jsonl"
    tools.save2jsonl(results, output_path)
    
    cprint(f"已保存into_reading_idx的msg_idx数据到 {output_path}", style="green")
    cprint(f"总计处理: {len(results)} 个订单", style="cyan")


@script.command("fix_reply_user_question_data")
def fix_reply_user_question_data():
    """
    修正回应用户问题的数据
    把大模型认为回应用户问题的踩点在conversation_stage=1之前的踩点都移除掉
    并保存为一个新的数据
    """
    # 加载原始数据
    original_data = tools.load_jsonl("/data/shi/gen/pi_convert/metrics_evaluate_tasks.reply_user_question_v2.jsonl.done")
    
    # 加载conversation stage=1的msg_idx数据
    conv_stage_data = tools.load_jsonl("./data/pi_ruq_v2_conv_stage_msg_idx.jsonl")
    order_id2conv_stage_msg_idx = {item['order_id']: item['msg_idx'] for item in conv_stage_data}
    
    # 加载订单数据用于验证
    order_data = tools.load_jsonl("/data/shi/repos/light-data/data/pi_first_order_and_attrs.jsonl")
    order_id2order = {item['order_id']: item for item in order_data}
    
    fixed_data = []
    counter = Counter()
    
    for item in tqdm(original_data, desc="修正数据"):
        order_id = item['order_id']
        
        if order_id not in order_id2conv_stage_msg_idx:
            counter['无conv_stage数据'] += 1
            # 保留原始数据
            fixed_data.append(item)
            continue
            
        conv_stage_msg_idx = order_id2conv_stage_msg_idx[order_id]
        
        # 修正每个回应结果
        fixed_res = []
        for res_item in item['res']:
            if res_item.get('reply_user_question_score', -1) == -1:
                fixed_res.append(res_item)
                continue
                
            # 获取相关的消息索引
            user_question_idxs = res_item.get('related_user_question_msg_idxs', [])
            advisor_response_idxs = res_item.get('related_advisor_response_msg_idxs', [])
            
            # 确保是列表格式
            if isinstance(user_question_idxs, int):
                user_question_idxs = [user_question_idxs]
            if isinstance(advisor_response_idxs, int):
                advisor_response_idxs = [advisor_response_idxs]
            
            # 过滤掉conversation_stage=1之前的踩点
            filtered_user_idxs = [idx for idx in user_question_idxs if idx >= conv_stage_msg_idx]
            filtered_advisor_idxs = [idx for idx in advisor_response_idxs if idx >= conv_stage_msg_idx]
            
            # 创建修正后的结果
            fixed_res_item = res_item.copy()
            fixed_res_item['related_user_question_msg_idxs'] = filtered_user_idxs
            fixed_res_item['related_advisor_response_msg_idxs'] = filtered_advisor_idxs
            
            # 记录修正情况
            if len(filtered_user_idxs) < len(user_question_idxs) or len(filtered_advisor_idxs) < len(advisor_response_idxs):
                counter['修正了踩点'] += 1
                fixed_res_item['fixed_note'] = f"移除了conversation_stage=1之前的踩点 (conv_stage_msg_idx: {conv_stage_msg_idx})"
                fixed_res_item['original_user_question_idxs'] = user_question_idxs
                fixed_res_item['original_advisor_response_idxs'] = advisor_response_idxs
            else:
                counter['无需修正'] += 1
                
            fixed_res.append(fixed_res_item)
        
        # 创建修正后的数据项
        fixed_item = item.copy()
        fixed_item['res'] = fixed_res
        fixed_item['fixed'] = True
        fixed_item['conv_stage_msg_idx'] = conv_stage_msg_idx
        fixed_data.append(fixed_item)
    
    # 保存修正后的数据
    output_path = "./data/pi_reply_user_question_v2_fixed.jsonl"
    tools.save2jsonl(fixed_data, output_path)
    
    cprint(f"已保存修正后的数据到 {output_path}", style="green")
    cprint(f"总计处理: {len(fixed_data)} 个订单", style="cyan")
    tools.rich_print_counter(counter, title="修正统计")
    
    # 保存修正统计信息
    stats_path = "./data/pi_reply_user_question_v2_fix_stats.json"
    stats = {
        'total_orders': len(fixed_data),
        'fixed_count': counter['修正了踩点'],
        'no_fix_needed': counter['无需修正'],
        'no_conv_stage_data': counter['无conv_stage数据']
    }
    tools.save2json(stats, stats_path)
    cprint(f"修正统计已保存到 {stats_path}", style="blue")


@script.command("export_long_sentence_rewrite_tasks_to_algforge")
def export_long_sentence_rewrite_tasks():
    """
    导出长句重写任务到algforge
    """
    robot_ctx = "../light-data/tmp/robot_ctx_and_output.jsonl.with_reward"
    tasks = []
    template = [
    "## conversation",
    "{msc_dict}",
    "## need to rewrite sentence",
    "{sentence}",
    ]
    template = "\n".join(template)
    for item in tools.yield_jsonl(robot_ctx):
        if len(item['msc_dict']) <= 7:
            continue
        reward_best_output = item['output'][int(item['reward_resps'][0]['ranked_idx'][0])]
        if len(reward_best_output.split()) < 15:
            continue

        msc_dict = item['msc_dict']
        conv_prompt = psychic_tool.build_msc_prompt_by_msc_dict(msc_dict)
        prompt = template.format(msc_dict=conv_prompt, sentence=reward_best_output)
        stand_msc = [[i['from_user'], i['text'], i['ts_ms']] for i in msc_dict]
        tasks.append(dict(order_id=item['order_id'], msc_prompt=prompt, msc_dict=msc_dict, msc=stand_msc))

        if len(tasks) > 200:
            break

    tools.save2jsonl(tasks, "../algforge/data_source/long_sentence_rewrite_tasks.jsonl")


@script.command("analyze_timezone_conversion")
@click.option("--exclude_refund", default=True, help="排除退款记录")
@click.option("--ignore_no_messages", default=True, help="忽略无订单消息的记录")
@click.option("--ignore_short_orders", default=True, help="忽略短订单（订单时长小于1分钟）")
@click.option("--start_date", default=None, help="统计开始时间 (yyyy-mm-dd)")
@click.option("--end_date", default=None, help="统计结束时间 (yyyy-mm-dd)")
@click.option("--min_sample_size", default=5000, help="国家最小样本量，低于此值的国家将被排除")
@click.option("--filter_user_purchase_route", default=None, help="过滤指定的用户购买路由")
def analyze_timezone_conversion(exclude_refund, ignore_no_messages, ignore_short_orders, start_date, end_date, min_sample_size, filter_user_purchase_route):
    """
    分析直转用户是否与他们国家的时区有关系
    重新设计的分析逻辑：
    1. 排除样本量不足100的国家
    2. 分析剩余国家的用户类型分布（批皮机器人/真人/批皮真人）
    3. 按国家统计用户活跃时间段（8小时为一个时间段）
    """
    import pytz
    from collections import defaultdict
    
    COUNTRY_TIMEZONE_MAP = {
        'US': 'America/New_York',  # 美国东部时间
        'CA': 'America/Toronto',   # 加拿大东部时间
        'GB': 'Europe/London',     # 英国
        'DE': 'Europe/Berlin',     # 德国
        'FR': 'Europe/Paris',      # 法国
        'JP': 'Asia/Tokyo',        # 日本
        'CN': 'Asia/Shanghai',     # 中国
        'AU': 'Australia/Sydney',  # 澳大利亚
        'IN': 'Asia/Kolkata',      # 印度
        'BR': 'America/Sao_Paulo', # 巴西
        'MX': 'America/Mexico_City', # 墨西哥
        'RU': 'Europe/Moscow',     # 俄罗斯
        'KR': 'Asia/Seoul',        # 韩国
        'IT': 'Europe/Rome',       # 意大利
        'ES': 'Europe/Madrid',     # 西班牙
        'NL': 'Europe/Amsterdam',  # 荷兰
        'SE': 'Europe/Stockholm',  # 瑞典
        'CH': 'Europe/Zurich',     # 瑞士
        'PL': 'Europe/Warsaw',     # 波兰
        'TR': 'Europe/Istanbul',   # 土耳其
    }
    
    # 定义时间段
    TIME_PERIODS = {
        'period_1': (3, 8),    # 03:00-08:59
        'period_2': (9, 19),   # 09:00-19:59  
        'period_3': (20, 2),   # 20:00-02:59 (跨夜)
    }
    
    cprint("开始分析时区与用户类型分布的关系...")
    
    # 加载Mixpanel用户购买路由数据
    user_id2purchase_router = {}
    if filter_user_purchase_route:
        user_id2purchase_router = load_pi_mixpanel_data()
        cprint(f"加载了 {len(user_id2purchase_router)} 个用户的购买路由数据")
        cprint(f"将过滤购买路由为: {filter_user_purchase_route}")
    else:
        cprint("未设置购买路由过滤条件，将分析所有用户")
    
    # 加载批皮真人ID列表
    try:
        with open("./data/pi_clone_star_ids.txt", "r") as f:
            clone_pi_human_star_id = f.read()
    except FileNotFoundError:
        console.print("[red]警告：未找到 ./data/pi_clone_star_ids.txt 文件，无法区分批皮真人[/red]")
        clone_pi_human_star_id = ""
    
    # 加载数据
    path = "/data/shi/repos/light-data/data/pi_first_order_and_attrs.jsonl"
    data = tools.load_jsonl(path)
    cprint(f"共加载 {len(data)} 条记录")
    
    # 解析时间参数
    start_timestamp = None
    end_timestamp = None
    
    if start_date:
        try:
            start_dt = dt.strptime(start_date, "%Y-%m-%d")
            start_timestamp = int(start_dt.timestamp() * 1000)
            console.print(f"[cyan]开始时间：{start_date} ({start_timestamp})[/cyan]")
        except ValueError:
            console.print(f"[red]开始时间格式错误：{start_date}，应为 yyyy-mm-dd[/red]")
            return
    
    if end_date:
        try:
            end_dt = dt.strptime(end_date, "%Y-%m-%d")
            end_timestamp = int(end_dt.timestamp() * 1000)
            console.print(f"[cyan]结束时间：{end_date} ({end_timestamp})[/cyan]")
        except ValueError:
            console.print(f"[red]结束时间格式错误：{end_date}，应为 yyyy-mm-dd[/red]")
            return
    
    # 用户类型分类函数
    def classify_user_type(item):
        is_robot = item.get('is_robot', 0)
        star_info = item.get('star_info', {})
        star_type = star_info.get('starType', 0)
        star_id = star_info.get('userId', '')
        
        if is_robot == 10 and star_type == 2:
            return '批皮机器人'
        elif is_robot == 0 and star_type == 0:
            if star_id in clone_pi_human_star_id:
                return '批皮真人'
            else:
                return '真人'
        else:
            return '其他'
    
    # 时间段分类函数
    def get_time_period(hour):
        for period_name, (start_hour, end_hour) in TIME_PERIODS.items():
            # 处理跨夜的时间段（如 20:00-02:59）
            if start_hour > end_hour:
                if hour >= start_hour or hour <= end_hour:
                    return period_name
            # 处理普通时间段
            elif start_hour <= hour <= end_hour:
                return period_name
        return 'unknown'
    
    # 数据统计
    country_stats = defaultdict(lambda: {
        'total': 0, 
        'converted': 0,
        'user_types': defaultdict(int),
        'time_periods': defaultdict(int),
        'timezone_activity': defaultdict(lambda: defaultdict(int))
    })
    
    for item in data:
        # 基本过滤
        if ignore_no_messages and (not item.get('msc_dict') or len(item['msc_dict']) == 0):
            continue
            
        if item.get('msc_dict') and len(item['msc_dict']) > 0:
            duration_minute = (item['msc_dict'][-1]['ts_ms'] - item['msc_dict'][0]['ts_ms']) / 60000
            if ignore_short_orders and duration_minute < 1:
                continue
        
        # 时间范围过滤
        if item.get('msc_dict') and len(item['msc_dict']) > 0:
            order_start_time = item['msc_dict'][0]['ts_ms']
            if start_timestamp and order_start_time < start_timestamp:
                continue
            if end_timestamp and order_start_time > end_timestamp:
                continue
        
        # 用户购买路由过滤
        if filter_user_purchase_route:
            user_id = item.get('user_id', '')
            if user_id not in user_id2purchase_router:
                continue
            if user_id2purchase_router[user_id] != filter_user_purchase_route:
                continue
        
        # 获取用户国家
        user_data = item.get('user_data', {})
        country = user_data.get('country', 'Unknown')
        
        # 用户类型分类
        user_type = classify_user_type(item)
        
        # 判断是否为直转用户
        is_converted = False
        for purchase in item.get('purchase_record', []):
            if exclude_refund and purchase.get('is_refund') == 1:
                continue
            
            # 检查购买是否在对话期间
            if item.get('msc_dict') and len(item['msc_dict']) > 0:
                order_start = item['msc_dict'][0]['ts_ms']
                order_end = item['msc_dict'][-1]['ts_ms']
                purchase_time = purchase.get('created_at', 0)
                
                if order_start <= purchase_time <= order_end:
                    is_converted = True
                    break
        
        # 统计国家级别数据
        country_stats[country]['total'] += 1
        if is_converted:
            country_stats[country]['converted'] += 1
        
        # 统计用户类型
        country_stats[country]['user_types'][user_type] += 1
        
        # 时区时间段分析
        if country in COUNTRY_TIMEZONE_MAP and item.get('msc_dict'):
            timezone_name = COUNTRY_TIMEZONE_MAP[country]
            try:
                tz = pytz.timezone(timezone_name)
                for msg in item['msc_dict']:
                    if msg.get('from_user', True):  # 只统计用户发送的消息
                        utc_time = datetime.fromtimestamp(msg['ts_ms'] / 1000, pytz.UTC)
                        local_time = utc_time.astimezone(tz)
                        hour = local_time.hour
                        period = get_time_period(hour)
                        
                        country_stats[country]['time_periods'][period] += 1
                        country_stats[country]['timezone_activity'][user_type][period] += 1
            except Exception as e:
                cprint(f"时区转换错误 {timezone_name}: {e}", style="red")
    
    # 过滤样本量不足的国家
    filtered_countries = {
        country: stats for country, stats in country_stats.items() 
        if stats['total'] >= min_sample_size
    }
    
    cprint(f"\n=== 样本量过滤结果 ===", style="bold cyan")
    cprint(f"总共 {len(country_stats)} 个国家/地区")
    cprint(f"样本量 >= {min_sample_size} 的国家：{len(filtered_countries)} 个")
    cprint(f"被排除的国家：{len(country_stats) - len(filtered_countries)} 个")
    
    if not filtered_countries:
        cprint(f"[red]没有国家满足最小样本量要求 ({min_sample_size})，请降低 --min_sample_size 参数[/red]")
        return
    
    # 输出符合条件的国家统计
    cprint("\n=== 符合条件的国家统计 ===", style="bold cyan")
    sorted_countries = sorted(filtered_countries.items(), key=lambda x: x[1]['total'], reverse=True)
    
    for country, stats in sorted_countries:
        conversion_rate = stats['converted'] / stats['total'] * 100 if stats['total'] > 0 else 0
        cprint(f"\n{country}: 总量={stats['total']}, 直转={stats['converted']} ({conversion_rate:.1f}%)")
        
        # 用户类型分布
        total_users = sum(stats['user_types'].values())
        cprint("  用户类型分布:")
        for user_type, count in stats['user_types'].items():
            percentage = count / total_users * 100 if total_users > 0 else 0
            cprint(f"    {user_type}: {count} ({percentage:.1f}%)")
        
        # 时间段活跃度分布
        total_activity = sum(stats['time_periods'].values())
        if total_activity > 0:
            cprint("  时间段活跃度:")
            for period, count in stats['time_periods'].items():
                percentage = count / total_activity * 100
                start_hour, end_hour = TIME_PERIODS.get(period, (0, 0))
                # 处理跨夜时间段的显示
                if start_hour > end_hour:
                    period_range = f"{start_hour:02d}:00-{end_hour:02d}:59(次日)"
                else:
                    period_range = f"{start_hour:02d}:00-{end_hour:02d}:59"
                cprint(f"    {period} ({period_range}): {count} 条消息 ({percentage:.1f}%)")
    
    # 用户类型分布均匀性分析
    cprint("\n=== 用户类型分布均匀性分析 ===", style="bold cyan")
    
    all_user_types = set()
    for stats in filtered_countries.values():
        all_user_types.update(stats['user_types'].keys())
    
    user_type_by_country = {}
    for user_type in all_user_types:
        user_type_by_country[user_type] = []
        for country, stats in filtered_countries.items():
            count = stats['user_types'].get(user_type, 0)
            percentage = count / stats['total'] * 100 if stats['total'] > 0 else 0
            user_type_by_country[user_type].append((country, count, percentage))
    
    for user_type, countries_data in user_type_by_country.items():
        # 按用户数量排序（而不是百分比）
        countries_data.sort(key=lambda x: x[1], reverse=True)  
        total_count = sum(data[1] for data in countries_data)
        cprint(f"\n{user_type} 分布:")
        cprint(f"  总计: {total_count} 个用户")
        
        # 重新计算百分比（在该用户类型总数中的占比）
        for country, count, _ in countries_data[:5]:
            type_percentage = count / total_count * 100 if total_count > 0 else 0
            cprint(f"  {country}: {count} ({type_percentage:.1f}%)")
        
        # 添加时间段活跃度分布
        cprint(f"  时间段活跃度分布:")
        time_period_totals = {'period_1': 0, 'period_2': 0, 'period_3': 0}
        
        # 汇总该用户类型在所有国家的时间段活跃度
        for country, stats in filtered_countries.items():
            if user_type in stats['timezone_activity']:
                for period, count in stats['timezone_activity'][user_type].items():
                    time_period_totals[period] += count
        
        total_period_activity = sum(time_period_totals.values())
        if total_period_activity > 0:
            for period, count in time_period_totals.items():
                percentage = count / total_period_activity * 100
                start_hour, end_hour = TIME_PERIODS.get(period, (0, 0))
                if start_hour > end_hour:
                    period_range = f"{start_hour:02d}:00-{end_hour:02d}:59(次日)"
                else:
                    period_range = f"{start_hour:02d}:00-{end_hour:02d}:59"
                cprint(f"    {period} ({period_range}): {count} 条消息 ({percentage:.1f}%)")
        else:
            cprint(f"    无时间段数据")
    
    # 保存详细结果
    analysis_result = {
        'filtered_countries': {
            country: {
                'total': stats['total'],
                'converted': stats['converted'],
                'conversion_rate': stats['converted'] / stats['total'] * 100 if stats['total'] > 0 else 0,
                'user_types': dict(stats['user_types']),
                'time_periods': dict(stats['time_periods']),
                'timezone_activity': {ut: dict(periods) for ut, periods in stats['timezone_activity'].items()}
            } for country, stats in filtered_countries.items()
        },
        'analysis_params': {
            'exclude_refund': exclude_refund,
            'ignore_no_messages': ignore_no_messages,
            'ignore_short_orders': ignore_short_orders,
            'start_date': start_date,
            'end_date': end_date,
            'min_sample_size': min_sample_size,
            'filter_user_purchase_route': filter_user_purchase_route
        },
        'time_periods_definition': TIME_PERIODS,
        'user_type_summary': user_type_by_country
    }
    
    output_path = "./tmp/timezone_user_type_analysis.json"
    tools.save2json(analysis_result, output_path)
    cprint(f"\n详细分析结果已保存到: {output_path}", style="green bold")



def filter_base_data(exclude_refund=True, ignore_no_messages=True, ignore_short_orders=True, 
                    start_date=None, end_date=None, filter_user_purchase_route=None, platform=''):
    """
    1. 前置过滤：数据加载和基础过滤
    """
    import pytz
    
    cprint("开始数据过滤...")
    
    # 加载Mixpanel用户购买路由数据
    user_id2purchase_router = {}
    if filter_user_purchase_route:
        user_id2purchase_router = load_pi_mixpanel_data()
        cprint(f"加载了 {len(user_id2purchase_router)} 个用户的购买路由数据")
    
    # 加载批皮真人ID列表
    try:
        with open("./data/pi_clone_star_ids.txt", "r") as f:
            clone_pi_human_star_id = f.read()
    except FileNotFoundError:
        clone_pi_human_star_id = ""
    
    # 加载数据
    path = "/data/shi/repos/light-data/data/pi_first_order_and_attrs.jsonl"
    data = tools.load_jsonl(path)
    cprint(f"共加载 {len(data)} 条记录")
    
    # 解析时间参数
    start_timestamp = end_timestamp = None
    if start_date:
        try:
            start_dt = dt.strptime(start_date, "%Y-%m-%d")
            start_timestamp = int(start_dt.timestamp() * 1000)
        except ValueError:
            console.print(f"[red]时间格式错误：{start_date}[/red]")
            return []
    
    if end_date:
        try:
            end_dt = dt.strptime(end_date, "%Y-%m-%d")
            end_timestamp = int(end_dt.timestamp() * 1000)
        except ValueError:
            console.print(f"[red]时间格式错误：{end_date}[/red]")
            return []
    
    # 用户类型分类函数
    def classify_user_type(item):
        is_robot = item.get('is_robot', 0)
        star_info = item.get('star_info', {})
        star_type = star_info.get('starType', 0)
        star_id = star_info.get('userId', '')
        
        if is_robot == 10 and star_type == 2:
            return '批皮机器人'
        elif is_robot == 0 and star_type == 0:
            if star_id in clone_pi_human_star_id:
                return '批皮真人'
            else:
                return '真人'
        else:
            return '其他'
    
    # 过滤和增强数据
    filtered_data = []
    for item in data:
        # 基本过滤
        if ignore_no_messages and (not item.get('msc_dict') or len(item['msc_dict']) == 0):
            continue
            
        if item.get('msc_dict') and len(item['msc_dict']) > 0:
            duration_minute = (item['msc_dict'][-1]['ts_ms'] - item['msc_dict'][0]['ts_ms']) / 60000
            if ignore_short_orders and duration_minute < 1:
                continue
        
        # 时间范围过滤
        if item.get('msc_dict') and len(item['msc_dict']) > 0:
            order_start_time = item['msc_dict'][0]['ts_ms']
            if start_timestamp and order_start_time < start_timestamp:
                continue
            if end_timestamp and order_start_time > end_timestamp:
                continue
        
        # 用户购买路由过滤
        if filter_user_purchase_route:
            user_id = item.get('user_id', '')
            if user_id not in user_id2purchase_router:
                continue
            if user_id2purchase_router[user_id] != filter_user_purchase_route:
                continue
        
        # 增强数据
        item['user_type'] = classify_user_type(item)
        item['country'] = item.get('user_data', {}).get('country', 'Unknown')
        
        # 判断是否直转
        is_converted = False
        for purchase in item.get('purchase_record', []):
            if exclude_refund and purchase.get('is_refund') == 1:
                continue
            if item.get('msc_dict') and len(item['msc_dict']) > 0:
                order_start = item['msc_dict'][0]['ts_ms']
                order_end = item['msc_dict'][-1]['ts_ms']
                purchase_time = purchase.get('created_at', 0)
                if order_start <= purchase_time <= order_end:
                    is_converted = True
                    break
        item['is_converted'] = is_converted
        
        if platform and item['user_info']['platform'] != platform:
            continue
        filtered_data.append(item)

    cprint(f"过滤后数据量：{len(filtered_data)} 条")
    return filtered_data


def analyze_group_statistics(filtered_data, groups, min_sample_size=100, prev_stats=None, ignore_min_sample=False):
    """
    递归分析分组统计数据

    Args:
        filtered_data: 待分析的数据列表
        groups: 分组定义列表 [(group_func, group_name), ...]
        min_sample_size: 最小样本量要求
        prev_stats: 上一层级的统计信息

    Returns:
        tuple: (titles, stats)
            - titles: 分组名称列表
            - stats: 统计结果列表,每个元素是一个统计信息列表
    """
    if prev_stats is None:
        prev_stats = []

    all_titles = []
    all_stats = []

    if not groups:
        return all_titles, all_stats

    remaining_groups = groups[:]
    group_func, group_name = remaining_groups.pop(0)

    # 检查当前分组是否为 int 类型
    is_int_type = '| int' in group_name

    if not is_int_type:
        all_titles.append(group_name)

    # 按分组函数对数据进行分组
    x_group2items = collections.defaultdict(list)
    for item in filtered_data:
        x_group2items[group_func(item)].append(item)

    # 过滤小样本组
    fix_group2items = collections.defaultdict(list)
    for k, v_list in x_group2items.items():
        if str(k) == 'None':
            continue
        if ignore_min_sample:
            fix_group2items[k].extend(v_list)
            continue

        if len(v_list) >= min_sample_size and len(v_list) / len(filtered_data) >= 0.01:
            fix_group2items[k].extend(v_list)
        else:
            fix_group2items['其他'].extend(v_list)

    # 按数量降序排序分组（占比从高到低）
    sorted_groups = sorted(fix_group2items.items(), key=lambda x: len(x[1]), reverse=True)

    # 处理每个分组
    for k, v_list in sorted_groups:
        if str(k) == 'None':
            continue

        # 普通分组,使用占比统计
        current_stats = prev_stats + [f"{k}: [{len(v_list)}], {len(v_list)/len(filtered_data)*100:.1f}%"]

        if remaining_groups:
            # 检查下一个分组是否为 int 类型
            next_group_func, next_group_name = remaining_groups[0]
            if '| int' in next_group_name:
                # 下一层是 int 类型,计算平均值并添加到当前统计,不再递归该层
                try:
                    avg_value = sum(next_group_func(item) for item in v_list) / len(v_list)
                    stat_text = f"{next_group_name.split('|')[0].strip()}平均值={avg_value:.2f}"
                    current_stats[-1] = current_stats[-1] + f", {stat_text}"
                except (TypeError, ZeroDivisionError):
                    pass  # 计算失败则不添加

                # 跳过 int 类型分组,继续处理后续分组
                if len(remaining_groups) > 1:
                    sub_titles, sub_stats = analyze_group_statistics(
                        v_list, remaining_groups[1:], min_sample_size, current_stats, ignore_min_sample
                    )
                    for title in sub_titles:
                        if title not in all_titles:
                            all_titles.append(title)
                    all_stats.extend(sub_stats)
                else:
                    all_stats.append(current_stats)
            else:
                sub_titles, sub_stats = analyze_group_statistics(
                    v_list, remaining_groups[:], min_sample_size, current_stats, ignore_min_sample
                )
                for title in sub_titles:
                    if title not in all_titles:
                        all_titles.append(title)
                all_stats.extend(sub_stats)
        else:
            # 叶子节点,直接添加统计结果
            all_stats.append(current_stats)

    return all_titles, all_stats
    


def _analyze_flexible_core(filtered_data, start_date, end_date, platform, min_sample_size):
    """
    核心分析逻辑，返回分析结果

    Args:
        filtered_data: 过滤后的数据
        start_date: 开始日期字符串
        end_date: 结束日期字符串
        platform: 平台标识
        min_sample_size: 最小样本量

    Returns:
        dict: {
            'titles': 标题列表,
            'stats': 统计结果列表,
            'show_title': 显示标题,
            'data_count': 数据量
        }
    """
    import pytz
    clone_pi_human_star_id = open("./data/pi_clone_star_ids.txt", "r").read()

    def group_by_country(item):
        return item.get('country')

    def group_by_star_type(item):
        user_id, star_id, ts_ms = item['order_id'].split("_")
        star_type = item['star_info'].get('starType', -1)
        if star_type == 2:
            return '批皮机器人'
        elif star_type == 0 and star_id not in clone_pi_human_star_id:
            return '真人'
        elif star_type == 0 and star_id in clone_pi_human_star_id:
            return '批皮真人'
        else:
            return None

    def coupons_type(item):
        return item['data'].get('coupons', {}).get('value', '无')

    def group_by_order_price_gt_0(item):
        return item.get("order_price") > 0

    user_id2purchase_router = load_pi_mixpanel_data()
    cprint(f"加载了 {len(user_id2purchase_router)} 个用户的购买路由数据")
    def router_from(item):
        route = user_id2purchase_router.get(item.get('user_id'), '无')
        if route == '无':
            return route
        if route == 'dialogFreeThreeMinutes/starCard/chatBtn':
            return '弹窗首单'
        elif route == 'home/starList/online/starGrid/starCard/chatBtn':
            return "指定顾问"
        else:
            return '其他途径'

    def purchase_before_read(item):
        return item['purchase_timing']

    def high_cost_country(item):
        if item['country'].lower() in ['us', 'ca', 'au', 'gb']:
            return '核心四国'
        return '其他国家'

    def before_3_min_star_msg_nums(item):
        before_3_msgs = [i for i in item['msc_dict'] if i['ts_ms'] - item['msc_dict'][0]['ts_ms']<= 3*60*1000 and i['from_user'] is False]
        return len(before_3_msgs)

    def before_3_min_user_msg_nums(item):
        before_3_msgs = [i for i in item['msc_dict'] if i['ts_ms'] - item['msc_dict'][0]['ts_ms']<= 3*60*1000 and i['from_user'] is True]
        return len(before_3_msgs)

    def star_msg_mean_lens(item):
        lens = []
        for i in item['msc_dict']:
            if i['from_user']:
                continue
            lens.append(len(i['text'].split()))
        if not lens:  # 如果没有顾问消息，返回0
            return 0
        return sum(lens) / len(lens)

    show_title = '分析结果'
    if start_date:
        show_title += f" 开始时间: {start_date}"
    if end_date:
        show_title += f' 结束时间: {end_date}'
    if platform:
        show_title += f' 限定平台: {platform}'

    groups = [
        (group_by_star_type, "顾问类型"),
        # (high_cost_country, "国家层级"),
        (purchase_before_read, "充值时机"),
        # (lambda item: item['user_info']['appVersion'], "app版本"),
        # (lambda item: item['data']['userEndReason'], "用户离开原因"),
        # (before_3_min_star_msg_nums, "3分钟内顾问消息数 | int"),
        # (before_3_min_user_msg_nums, "3分钟内用户消息数 | int"),
        # (get_time_activity_stats, "用户当地时间段"),
        # (star_msg_mean_lens, "顾问消息长度 | int"),
        # (lambda item: star_msg_mean_lens(item) < 14, "顾问消息长度 < 15"),
        # (lambda item: item['order_price']>0, "是否直转"),
    ]
    titles, stats = analyze_group_statistics(filtered_data, groups, min_sample_size, ignore_min_sample=True)

    return {
        'titles': titles,
        'stats': stats,
        'show_title': show_title,
        'data_count': len(filtered_data),
        'start_date': start_date,
        'end_date': end_date
    }


@script.command("analyze_flexible")
@click.option("--exclude_refund", default=True, help="排除退款记录")
@click.option("--ignore_no_messages", default=True, help="忽略无订单消息的记录")
@click.option("--ignore_short_orders", default=True, help="忽略短订单（订单时长小于1分钟）")
@click.option("--start_date", default=None, help="统计开始时间 (yyyy-mm-dd)")
@click.option("--end_date", default=None, help="统计结束时间 (yyyy-mm-dd)")
@click.option("--min_sample_size", default=10, help="最小样本量")
@click.option("--filter_user_purchase_route", default=None, help="过滤指定的用户购买路由")
@click.option("--platform", default='', help='指定平台')
def analyze_flexible(exclude_refund, ignore_no_messages, ignore_short_orders, start_date, end_date,
                    min_sample_size, filter_user_purchase_route, platform):
    """
    灵活的抽象化分析工具
    支持多种分析维度：
    - usertype_activity: 用户类型 x 时间活跃度
    - country_conversion: 国家 x 转化率
    - usertype_country: 用户类型 x 国家分布
    """
    filtered_data = filter_base_data(exclude_refund, ignore_no_messages, ignore_short_orders,
                                     start_date, end_date, filter_user_purchase_route, platform)
    if not filtered_data:
        return

    result = _analyze_flexible_core(filtered_data, start_date, end_date, platform, min_sample_size)
    tools.rich_print_list(result['stats'], result['titles'], result['show_title'])


def get_time_activity_stats(item):
    """获取时间活跃度统计"""
    import pytz
    from collections import defaultdict
    
    COUNTRY_TIMEZONE_MAP = {
        'US': 'America/New_York', 'CA': 'America/Toronto', 'GB': 'Europe/London',
        'AU': 'Australia/Sydney', 'DE': 'Europe/Berlin', 'FR': 'Europe/Paris',
        'JP': 'Asia/Tokyo', 'CN': 'Asia/Shanghai', 'IN': 'Asia/Kolkata',
    }
    
    TIME_PERIODS = {
        'period_1': (3, 8),    # 03:00-08:59
        'period_2': (9, 17),   # 09:00-19:59  
        'period_3': (18, 2),   # 20:00-02:59 (跨夜)
    }
    
    def get_time_period(hour):
        for period_name, (start_hour, end_hour) in TIME_PERIODS.items():
            if start_hour > end_hour:
                if hour >= start_hour or hour <= end_hour:
                    return period_name
            elif start_hour <= hour <= end_hour:
                return period_name
        return 'unknown'
    
    country = item.get('country')
    dis = []

    if country in COUNTRY_TIMEZONE_MAP and item.get('msc_dict'):
        timezone_name = COUNTRY_TIMEZONE_MAP[country]
        try:
            tz = pytz.timezone(timezone_name)
            for msg in item['msc_dict']:
                if msg.get('from_user', True):
                    utc_time = datetime.fromtimestamp(msg['ts_ms'] / 1000, pytz.UTC)
                    local_time = utc_time.astimezone(tz)
                    hour = local_time.hour
                    period = get_time_period(hour)
                    dis.append(period)
        except Exception:
            pass
    return tools.get_list_most_item(dis)


def _generate_date_ranges(start_date_str, end_date_str, period_type):
    """
    生成日期范围列表

    Args:
        start_date_str: 开始日期字符串 (yyyy-mm-dd)
        end_date_str: 结束日期字符串 (yyyy-mm-dd)
        period_type: 周期类型 ('week' 或 'month')

    Returns:
        list: [(period_start_str, period_end_str, period_label), ...]
    """
    from datetime import timedelta

    start_date = dt.strptime(start_date_str, "%Y-%m-%d")
    end_date = dt.strptime(end_date_str, "%Y-%m-%d")

    date_ranges = []
    current_date = start_date

    if period_type == 'week':
        # 按周分析
        while current_date <= end_date:
            period_start = current_date
            period_end = current_date + timedelta(days=6)
            if period_end > end_date:
                period_end = end_date

            period_label = f"{period_start.strftime('%m-%d')}至{period_end.strftime('%m-%d')}"
            date_ranges.append((
                period_start.strftime("%Y-%m-%d"),
                period_end.strftime("%Y-%m-%d"),
                period_label
            ))
            current_date = period_end + timedelta(days=1)

    elif period_type == 'month':
        # 按月分析
        while current_date <= end_date:
            period_start = current_date
            # 计算当月最后一天
            if current_date.month == 12:
                next_month = current_date.replace(year=current_date.year + 1, month=1, day=1)
            else:
                next_month = current_date.replace(month=current_date.month + 1, day=1)
            period_end = next_month - timedelta(days=1)

            if period_end > end_date:
                period_end = end_date

            period_label = f"{period_start.strftime('%Y年%m月')}"
            date_ranges.append((
                period_start.strftime("%Y-%m-%d"),
                period_end.strftime("%Y-%m-%d"),
                period_label
            ))
            current_date = next_month

    return date_ranges


def _print_periodic_summary(all_results, period_type):
    """
    打印周期性分析汇总

    Args:
        all_results: 所有周期的分析结果列表
        period_type: 周期类型 ('week' 或 'month')
    """
    from rich.table import Table
    from rich import box

    if not all_results:
        cprint("没有分析结果")
        return

    # 创建汇总表格
    period_name = "周" if period_type == 'week' else "月"
    table = Table(title=f"按{period_name}转化率对比分析", box=box.ROUNDED, show_header=True, header_style="bold magenta")

    # 添加列
    table.add_column("时间段", style="cyan", no_wrap=True)
    table.add_column("数据量", justify="right", style="green")

    # 从第一个结果获取所有分组标题
    first_result = all_results[0]
    for title in first_result['titles']:
        table.add_column(title, justify="left")

    # 添加数据行
    for result in all_results:
        row_data = [
            result['period_label'],
            str(result['data_count'])
        ]

        # 添加统计信息（简化显示）
        for stat in result['stats']:
            # stat 是一个列表，每个元素是一个字符串
            # 例如: ['批皮机器人: [100], 50.0%', '充值前阅读: [80], 80.0%']
            row_data.append("\n".join(stat))

        table.add_row(*row_data)

    console.print(table)
    console.print()

    # 打印详细对比
    console.print(f"\n[bold cyan]{'='*80}[/bold cyan]")
    console.print(f"[bold yellow]详细对比分析 (按{period_name})[/bold yellow]")
    console.print(f"[bold cyan]{'='*80}[/bold cyan]\n")

    for i, result in enumerate(all_results, 1):
        console.print(f"[bold green]{'='*80}[/bold green]")
        console.print(f"[bold magenta]第{i}个时间段: {result['period_label']}[/bold magenta]")
        console.print(f"[bold cyan]数据量: {result['data_count']}[/bold cyan]")
        console.print(f"[bold green]{'='*80}[/bold green]\n")

        tools.rich_print_list(result['stats'], result['titles'], result['show_title'])
        console.print("\n")


@script.command("analyze_periodic")
@click.option("--exclude_refund", default=True, help="排除退款记录")
@click.option("--ignore_no_messages", default=True, help="忽略无订单消息的记录")
@click.option("--ignore_short_orders", default=True, help="忽略短订单（订单时长小于1分钟）")
@click.option("--start_date", required=True, help="统计开始时间 (yyyy-mm-dd)")
@click.option("--end_date", required=True, help="统计结束时间 (yyyy-mm-dd)")
@click.option("--period_type", type=click.Choice(['week', 'month']), default='month', help="周期类型：week(周) 或 month(月)")
@click.option("--min_sample_size", default=10, help="最小样本量")
@click.option("--filter_user_purchase_route", default=None, help="过滤指定的用户购买路由")
@click.option("--platform", default='', help='指定平台')
def analyze_periodic(exclude_refund, ignore_no_messages, ignore_short_orders, start_date, end_date,
                    period_type, min_sample_size, filter_user_purchase_route, platform):
    """
    按周或按月进行转化率分析，并汇总对比

    示例：
    \b
    # 按月分析
    python conversion_rate_analysis.py analyze_periodic --start_date 2025-08-26 --end_date 2025-10-26 --period_type month --platform ios

    \b
    # 按周分析
    python conversion_rate_analysis.py analyze_periodic --start_date 2025-09-01 --end_date 2025-09-30 --period_type week --platform ios
    """
    # 生成日期范围
    date_ranges = _generate_date_ranges(start_date, end_date, period_type)

    period_name = "周" if period_type == 'week' else "月"
    cprint(f"[bold cyan]开始按{period_name}分析，共 {len(date_ranges)} 个时间段[/bold cyan]")

    all_results = []

    for i, (period_start, period_end, period_label) in enumerate(date_ranges, 1):
        cprint(f"\n[bold yellow]{'='*80}[/bold yellow]")
        cprint(f"[bold green]正在分析第 {i}/{len(date_ranges)} 个时间段: {period_label}[/bold green]")
        cprint(f"[bold yellow]{'='*80}[/bold yellow]\n")

        # 过滤当前时间段的数据
        filtered_data = filter_base_data(
            exclude_refund, ignore_no_messages, ignore_short_orders,
            period_start, period_end, filter_user_purchase_route, platform
        )

        if not filtered_data:
            cprint(f"[yellow]时间段 {period_label} 没有数据，跳过[/yellow]")
            continue

        # 执行分析
        result = _analyze_flexible_core(filtered_data, period_start, period_end, platform, min_sample_size)
        result['period_label'] = period_label
        all_results.append(result)

        # 显示当前时间段的详细结果
        tools.rich_print_list(result['stats'], result['titles'], result['show_title'])

    # 打印汇总对比
    if all_results:
        cprint(f"\n\n[bold cyan]{'='*80}[/bold cyan]")
        cprint(f"[bold magenta]所有时间段分析完成，正在生成汇总报告...[/bold magenta]")
        cprint(f"[bold cyan]{'='*80}[/bold cyan]\n")
        _print_periodic_summary(all_results, period_type)
    else:
        cprint("[red]没有任何时间段产生有效数据[/red]")


if __name__ == "__main__":
    script()
