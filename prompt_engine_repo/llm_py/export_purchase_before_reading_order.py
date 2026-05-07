#!/usr/bin/env python3
"""
导出所有解读之前就充值的订单
只导出充值时间之前的消息内容，把所有订单合并为一个txt文件
"""
import os
import sys
import json
import click
from datetime import datetime as dt
from tqdm import tqdm

from pytools.cli import script
from pytools.tools import cprint, console
from pytools import tools, psychic_tool

print = tools.cprint


@script.command("export_purchase_before_reading")
@click.option("--start_date", default=None, help="统计开始时间 (yyyy-mm-dd)")
@click.option("--end_date", default=None, help="统计结束时间 (yyyy-mm-dd)")
@click.option("--output", default="./tmp/purchase_before_reading_order_msgs.txt", help="输出文件路径")
@click.option("--exclude_refund", default=True, help="排除退款记录")
@click.option("--sample_non_purchase_before", default=0, help="随机采样非解读前充值订单数量")
@click.option("--non_purchase_msg_limit", default=12, help="非解读前充值订单的消息截断数量")
def export_purchase_before_reading_order(start_date, end_date, output, exclude_refund, sample_non_purchase_before, non_purchase_msg_limit):
    """
    导出所有解读之前就充值的订单
    解读前充值的定义：purchase_timing 为 '解读前首充' 或 '订单前充值'
    只导出充值时间之前的消息内容

    同时支持随机采样非解读前充值订单，消息数量会被截断到指定数量
    """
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

    console.print(f"[cyan]排除退款={exclude_refund}[/cyan]")
    console.print(f"[cyan]随机采样非解读前充值订单数量={sample_non_purchase_before}[/cyan]")
    console.print(f"[cyan]非解读前充值订单消息截断数量={non_purchase_msg_limit}[/cyan]")

    # 加载数据
    path = "/data/shi/repos/light-data/data/pi_first_order_and_attrs.jsonl"
    cprint(f"正在加载数据: {path}")
    data = tools.load_jsonl(path)
    cprint(f"数据加载完成，共 {len(data)} 条记录")

    # 确保输出目录存在
    output_dir = os.path.dirname(output)
    if output_dir and not os.path.exists(output_dir):
        os.makedirs(output_dir)
        cprint(f"创建输出目录: {output_dir}")

    # 收集符合条件的订单
    matched_orders = []  # 解读前充值订单
    non_purchase_before_orders = []  # 非解读前充值订单（用于随机采样）
    total_count = 0
    filtered_count = 0

    cprint("开始筛选订单...")
    for order in tqdm(data, desc="筛选订单"):
        # 1. 基础过滤
        if not order.get('msc_dict'):
            continue

        if not order['data']['isFirstOrder']:
            continue

        # 2. 时间过滤
        order_start_time = min(j['ts_ms'] for j in order['msc_dict'] if j.get('is_easy', False) == False)
        order_end_time = max(j['ts_ms'] for j in order['msc_dict'] if j.get('is_easy', False) == False)

        if start_timestamp and order_start_time < start_timestamp:
            continue
        if end_timestamp and order_end_time > end_timestamp:
            continue

        total_count += 1

        # 3. 判断是否为解读前充值订单
        # 条件：order_price > 0 且 purchase_timing 为 '解读前首充' 或 '订单前充值'
        if order['order_price'] > 0 and order['purchase_timing'] in ['解读前首充', '订单前充值']:
            # 4. 获取充值记录
            purchase_records = order.get('purchase_record', [])
            if not purchase_records:
                continue

            # 5. 找到第一次充值的时间
            purchase_timestamps = []
            for purchase in purchase_records:
                if exclude_refund and purchase.get('is_refund') == 1:
                    continue
                # 尝试不同的时间字段
                for time_field in ['created_at', 'create_at', 'timestamp', 'time', 'ts', 'ts_ms']:
                    if time_field in purchase:
                        purchase_timestamps.append(purchase[time_field])
                        break

            if not purchase_timestamps:
                continue

            first_purchase_ts = min(purchase_timestamps)

            # 6. 只保留充值时间之前的消息
            msc_dict_before_purchase = []
            for msg in order['msc_dict']:
                if msg.get('is_easy', False) == False and msg['ts_ms'] < first_purchase_ts:
                    msc_dict_before_purchase.append(msg)

            if msc_dict_before_purchase:
                matched_orders.append({
                    'order_id': order['order_id'],
                    'msc_dict': msc_dict_before_purchase,
                    'first_purchase_ts': first_purchase_ts,
                    'order_start_ts': order_start_time,
                    'purchase_timing': order['purchase_timing'],
                    'is_purchase_before': True
                })
                filtered_count += 1
        else:
            # 非解读前充值订单
            if sample_non_purchase_before > 0:
                # 只保留非简易消息
                msc_dict_filtered = [msg for msg in order['msc_dict'] if msg.get('is_easy', False) == False]
                if len(msc_dict_filtered) >= non_purchase_msg_limit:
                    non_purchase_before_orders.append({
                        'order_id': order['order_id'],
                        'msc_dict': msc_dict_filtered,
                        'order_start_ts': order_start_time,
                        'purchase_timing': order.get('purchase_timing', '未知'),
                        'is_purchase_before': False
                    })

    cprint(f"\n筛选完成:")
    cprint(f"  总订单数: {len(data)}")
    cprint(f"  符合时间范围的订单数: {total_count}")
    cprint(f"  解读前充值订单数: {filtered_count}")
    cprint(f"  非解读前充值订单候选数: {len(non_purchase_before_orders)}")

    # 随机采样非解读前充值订单
    import random
    sampled_non_purchase_orders = []
    if sample_non_purchase_before > 0 and non_purchase_before_orders:
        sample_count = min(sample_non_purchase_before, len(non_purchase_before_orders))
        sampled_non_purchase_orders = random.sample(non_purchase_before_orders, sample_count)
        cprint(f"  随机采样非解读前充值订单数: {len(sampled_non_purchase_orders)}")

        # 截断消息到指定数量
        for order_data in sampled_non_purchase_orders:
            order_data['msc_dict'] = order_data['msc_dict'][:non_purchase_msg_limit]

    # 合并订单列表
    all_orders = matched_orders + sampled_non_purchase_orders

    # 7. 生成输出文件
    if not all_orders:
        cprint("[yellow]警告: 没有找到符合条件的订单[/yellow]")
        return

    cprint(f"\n开始生成输出文件: {output}")
    with open(output, 'w', encoding='utf-8') as f:
        for idx, order_data in enumerate(all_orders, start=1):
            f.write(f"{'=' * 80}\n")
            f.write(f"订单 {idx}/{len(all_orders)}\n")
            order_type = "解读前充值" if order_data['is_purchase_before'] else "非解读前充值"
            f.write(f"订单类型: {order_type}\n")
            f.write(f"订单ID: {order_data['order_id']}\n")
            f.write(f"充值时机: {order_data['purchase_timing']}\n")
            f.write(f"消息数量: {len(order_data['msc_dict'])} 条\n")
            f.write(f"{'=' * 80}\n\n")

            # 使用 psychic_tool.build_msc_prompt_by_msc_dict 渲染消息
            msc_prompt = psychic_tool.build_msc_prompt_by_msc_dict(order_data['msc_dict'])
            f.write(msc_prompt)
            f.write("\n\n")

    cprint(f"[green]✓ 导出完成: {output}[/green]")
    cprint(f"[green]  共导出 {len(all_orders)} 个订单[/green]")
    cprint(f"[green]    - 解读前充值订单: {len(matched_orders)} 个[/green]")
    cprint(f"[green]    - 非解读前充值订单: {len(sampled_non_purchase_orders)} 个[/green]")

    # 8. 输出统计信息
    from collections import Counter
    import numpy as np

    # 统计所有订单的充值类型分布
    all_purchase_timing_counter = Counter([o['purchase_timing'] for o in all_orders])
    cprint("\n充值类型分布 (所有订单):")
    tools.rich_print_counter(all_purchase_timing_counter, title="充值类型统计")

    # 统计解读前充值订单的消息数量
    if matched_orders:
        msg_counts_before = [len(o['msc_dict']) for o in matched_orders]
        cprint(f"\n解读前充值订单消息数量统计:")
        cprint(f"  平均: {np.mean(msg_counts_before):.2f} 条")
        cprint(f"  中位数: {np.median(msg_counts_before):.1f} 条")
        cprint(f"  最小: {min(msg_counts_before)} 条")
        cprint(f"  最大: {max(msg_counts_before)} 条")

    # 统计非解读前充值订单的消息数量
    if sampled_non_purchase_orders:
        msg_counts_non_before = [len(o['msc_dict']) for o in sampled_non_purchase_orders]
        cprint(f"\n非解读前充值订单消息数量统计 (截断后):")
        cprint(f"  平均: {np.mean(msg_counts_non_before):.2f} 条")
        cprint(f"  中位数: {np.median(msg_counts_non_before):.1f} 条")
        cprint(f"  最小: {min(msg_counts_non_before)} 条")
        cprint(f"  最大: {max(msg_counts_non_before)} 条")


if __name__ == "__main__":
    script()
