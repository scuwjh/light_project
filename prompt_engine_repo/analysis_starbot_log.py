from gc import is_finalized
import os
import sys
import json
import re
import glob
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
import ast


import requests
from tqdm import tqdm, trange


from pytools.cli import script, make_sync
from pytools.tools import cprint, console
from pytools import tools, psychic_tool


def safe_eval_dict(dict_str):
    """安全解析Python字典字符串"""
    try:
        return ast.literal_eval(dict_str)
    except:
        try:
            # 回退: 转换为JSON格式再解析
            json_str = dict_str.replace("'", '"').replace('True', 'true').replace('False', 'false').replace('None', 'null')
            return json.loads(json_str)
        except:
            return None

def parse_ab_config_line(line, order_data, stats, debug=False):
    try:
        order_id = line.split('[')[1].split(']')[0]
        config_str = line.split('name2value: ')[1].strip()
        ab_config = safe_eval_dict(config_str)

        if not ab_config:
            if debug:
                cprint(f"⚠️ AB配置解析失败: {config_str[:100]}", style="red")
            return

        # 初始化或更新（只保留首次）
        if order_id not in order_data:
            order_data[order_id] = {
                'order_id': order_id,
                'ab_test_config': ab_config,
                'msg_model_ids': [],
                'connect_info': None
            }
        elif order_data[order_id]['ab_test_config'] is None:
            order_data[order_id]['ab_test_config'] = ab_config
            if debug:
                cprint(f"✅ 更新订单AB配置: {order_id[:20]}...", style="green")

        stats['ab_configs_found'] += 1
    except Exception as e:
        if debug:
            cprint(f"❌ 解析异常: {str(e)}", style="red")
        stats['parse_errors'] += 1

def parse_receive_stream_line(line, order_data, stats):
    """解析ReceiveStream消息行"""
    try:
        json_start = line.find('ReceiveStream: ') + len('ReceiveStream: ')
        json_str = line[json_start:].strip()
        msg_data = json.loads(json_str)

        order_id = msg_data.get('order_id')
        model_id = msg_data.get('model_id', '')

        if not order_id:
            return

        # 初始化订单（如需）
        if order_id not in order_data:
            order_data[order_id] = {
                'order_id': order_id,
                'ab_test_config': None,
                'msg_model_ids': [],
                'connect_info': None
            }

        # 追加model_id
        order_data[order_id]['msg_model_ids'].append(model_id)
        stats['messages_found'] += 1
    except:
        stats['parse_errors'] += 1

def parse_connect_line(line, order_data, stats, debug=False):
    """解析Connect连接信息行"""
    try:
        order_id = line.split('[')[1].split(']')[0]
        json_start = line.find('Connect: ') + len('Connect: ')
        dict_str = line[json_start:].strip()

        # 使用 safe_eval_dict 解析（支持Python字典格式）
        connect_info = safe_eval_dict(dict_str)

        if not connect_info:
            if debug:
                cprint(f"⚠️ Connect解析失败: {dict_str[:100]}", style="red")
            stats['parse_errors'] += 1
            return

        # 初始化或更新（只保留首次）
        if order_id not in order_data:
            order_data[order_id] = {
                'order_id': order_id,
                'ab_test_config': None,
                'msg_model_ids': [],
                'connect_info': connect_info
            }
            if debug:
                cprint(f"✅ 新订单Connect信息: {order_id[:20]}...", style="green")
        elif order_data[order_id].get('connect_info') is None:
            order_data[order_id]['connect_info'] = connect_info
            if debug:
                cprint(f"✅ 更新订单Connect信息: {order_id[:20]}...", style="green")

        stats['connects_found'] += 1
    except Exception as e:
        if debug:
            cprint(f"❌ Connect解析异常: {str(e)}", style="red")
        stats['parse_errors'] += 1


@script.command()
@click.option("--log_dir", type=str, default="/data3/public/logs/psychic-star-bot-zendiac-prod")
@click.option("--output", type=str, default="./tmp/starbot_order_analysis.jsonl")
@click.option("--debug", is_flag=True, help="Debug模式：仅处理前5个日志文件")
def parse_order_info_from_log(log_dir, output, debug):
    """从日志中解析订单ID、AB测试配置和消息model_id"""

    # 1. 初始化
    order_data = {}
    stats = {
        'total_files': 0,
        'total_lines': 0,
        'ab_configs_found': 0,
        'messages_found': 0,
        'connects_found': 0,
        'parse_errors': 0
    }

    # 2. 获取日志文件 (sorted)
    log_files = sorted(glob.glob(os.path.join(log_dir, "app.log.*")))

    if debug:
        log_files = log_files[-5:]  # Debug模式：只取最新的5个文件
        cprint(f"🐛 Debug模式：仅处理最新的 {len(log_files)} 个日志文件", style="yellow")

    stats['total_files'] = len(log_files)


    # 3. 遍历处理
    for log_file in tqdm(log_files, desc="Processing log files", disable=debug):

        with open(log_file, 'r', encoding='utf-8', errors='ignore') as f:
            for line in f:
                stats['total_lines'] += 1
                if 'ab_test config: AB_TEST_CONFIG' in line:
                    parse_ab_config_line(line, order_data, stats, debug=debug)
                elif 'ReceiveStream:' in line:
                    parse_receive_stream_line(line, order_data, stats)
                elif 'Connect: {' in line:
                    parse_connect_line(line, order_data, stats, debug=debug)

    # 4. 转换并保存
    result_data = list(order_data.values())

    # 5. 统计model_id
    all_model_ids = []
    contain_ab_test_config = []
    contain_connect_info = []
    for order in result_data:
        all_model_ids.extend(order['msg_model_ids'])
        contain_ab_test_config.append(order['ab_test_config'] is not None)
        contain_connect_info.append(order.get('connect_info') is not None)

    model_id_counter = Counter(all_model_ids)
    tools.rich_print_counter(model_id_counter, show_top_k=20, title='消息中出现的model_id分布')
    tools.rich_print_counter(Counter(contain_ab_test_config), title='是否解析出ab_test_config')
    tools.rich_print_counter(Counter(contain_connect_info), title='是否解析出connect_info')

    cprint("\n✅ Processing Summary:", style="green")
    print(f"  Total files: {stats['total_files']}")
    print(f"  Total lines: {stats['total_lines']:,}")
    print(f"  AB configs found: {stats['ab_configs_found']:,}")
    print(f"  Messages found: {stats['messages_found']:,}")
    print(f"  Connects found: {stats['connects_found']:,}")
    print(f"  Unique orders: {len(result_data):,}")
    print(f"  Parse errors: {stats['parse_errors']:,}")

    tools.save2jsonl(result_data, output)

@script.command("fetch_order_info_from_clickhouse")
@click.option("--input_path", default='./tmp/starbot_order_analysis.jsonl')
@click.option("--output", default='./tmp/starbot_order_with_clickhouse.jsonl')
@click.option("--debug", is_flag=True, help="Debug模式：仅处理前10个订单")
def fetch_order_info_from_clickhouse(input_path, output, debug):
    """
    从clickhouse 中查询订单的 order_price, total_cost, country 等信息
    """
    from clickhouse_driver import Client

    # 1. 加载日志解析结果
    cprint(f"📂 正在加载日志解析结果: {input_path}", style="cyan")
    log_data = tools.load_jsonl(input_path)

    if debug:
        log_data = log_data[:10]
        cprint(f"🐛 Debug模式：仅处理前 {len(log_data)} 个订单", style="yellow")

    order_ids = [item['order_id'] for item in log_data]
    cprint(f"✅ 加载了 {len(order_ids)} 个订单ID", style="green")

    cprint("🔌 正在连接 ClickHouse...", style="cyan")
    client = Client(host="192.168.12.227", port=9000, user="work", password="lightdata2024")
    batch_size = 1000
    order_id2info = {}

    for i in tqdm(range(0, len(order_ids), batch_size), desc="查询 ClickHouse"):
        batch_order_ids = order_ids[i:i+batch_size]
        order_ids_str = ", ".join([f"'{order_id}'" for order_id in batch_order_ids])

        sql = f"""
        SELECT
            a.order_id,
            a.order_price,
            b.total_cost,
            b.country,
            b.product,
            a.status,
            a.is_robot,
            a.user_info,
            toInt32OrNull(JSON_VALUE(a.data, '$.tickTimes')) AS ticktime
        FROM psychic.orders a
        JOIN psychic.users b ON a.user_id = b.user_id
        WHERE a.order_id IN ({order_ids_str})
        """

        try:
            raw_res = client.execute(sql)
            for item in raw_res:
                order_id, order_price, total_cost, country, product, status, is_robot, user_info, ticktime = item
                order_id2info[order_id] = {
                    'order_price': order_price,
                    'total_cost': total_cost,
                    'country': country,
                    'product': product,
                    'status': status,
                    'is_robot': is_robot,
                    'user_info': json.loads(user_info),
                    'ticktime': ticktime,
                }
        except Exception as e:
            cprint(f"❌ 批量查询出错: {e}", style="red")
            continue

    # 4. 合并数据
    result_data = []
    found_count = 0
    not_found_count = 0

    for item in log_data:
        order_id = item['order_id']
        if order_id in order_id2info:
            item['clickhouse_info'] = order_id2info[order_id]
            found_count += 1
        else:
            item['clickhouse_info'] = None
            not_found_count += 1
        result_data.append(item)

    # 5. 统计
    cprint("\n📊 查询统计:", style="cyan")
    print(f"  总订单数: {len(order_ids)}")
    print(f"  找到信息: {found_count}")
    print(f"  未找到: {not_found_count}")

    if found_count > 0:
        # 统计产品分布
        product_counter = Counter([info['product'] for info in order_id2info.values()])
        cprint("\n产品分布:", style="cyan")
        tools.rich_print_counter(product_counter, title='产品分布')

        # 统计国家分布
        country_counter = Counter([info['country'] for info in order_id2info.values()])
        cprint("\n国家分布 (Top 10):", style="cyan")
        tools.rich_print_counter(country_counter, show_top_k=10, title='国家分布')

    tools.save2jsonl(result_data, output)


@script.command('stat_rush_msg_convert_rate')
@click.option("--input_path", default='./tmp/starbot_order_with_clickhouse.jsonl')
@click.option("--group_dimension", default='rush_msg', help="分析维度，可选: rush_msg(催单消息类型), ab_test_group(AB测试分组), rush_condition(催单条件), rush(是否发送了催单消息), country (国家梯度)")
@click.option("--debug", default=False, is_flag=True, help="Debug模式: 仅处理前10个订单")
@click.option("--start_date", default='2025-09-11', help="统计开始时间 (yyyy-mm-dd)")
@click.option("--end_date", default='2025-12-20', help="统计结束时间 (yyyy-mm-dd)")
@click.option("--filter_user_platform", default=None, help="过滤用户平台，可选: web, android, ios")
@click.option("--filter_country_type", default=None, help="过滤国家类型，可选: high_level, no_high_level, 即核心四国，非核心四国")
def stat_rush_msg_convert_rate(input_path, group_dimension, debug, start_date, end_date, filter_user_platform, filter_country_type):
    """
    分析starbot日志, 催单消息和订单转化率分析

    支持多种分析维度:
    - rush_msg: 按催单消息类型分析 (LogicControlAddTimeGeneralMode, LogicControlAddTimeMsgByPositiveAndNegative等)
    - ab_test_group: 按AB测试分组分析 (add_time_prompt_type字段)
    - rush_condition: 按催单条件分析 (通用催单, 积极阻碍, 用户连续说话等)
    """
    from datetime import datetime as dt

    # 解析时间参数
    start_timestamp = None
    end_timestamp = None

    if start_date:
        try:
            start_dt = dt.strptime(start_date, "%Y-%m-%d")
            start_timestamp = int(start_dt.timestamp() * 1000)  # 转换为毫秒
            console.print(f"[cyan]开始时间: {start_date} ({start_timestamp})[/cyan]")
        except ValueError:
            console.print(f"[red]开始时间格式错误: {start_date}, 应为 yyyy-mm-dd[/red]")
            return

    if end_date:
        try:
            end_dt = dt.strptime(end_date, "%Y-%m-%d")
            end_dt = end_dt.replace(hour=23, minute=59, second=59)
            end_timestamp = int(end_dt.timestamp() * 1000)  # 转换为毫秒
            console.print(f"[cyan]结束时间: {end_date} ({end_timestamp})[/cyan]")
        except ValueError:
            console.print(f"[red]结束时间格式错误: {end_date}, 应为 yyyy-mm-dd[/red]")
            return

    # 过滤订单
    type2counter = collections.defaultdict(Counter)
    data = tools.load_jsonl(input_path, max_size=1000 if debug else None)
    filter_data = []
    for i in data:
        clickhouse_info = i.get('clickhouse_info') or {}
        ab_test_config = i.get('ab_test_config') or {}
        info = {**clickhouse_info, **ab_test_config}
        info['country_type'] = 'high_level' if info.get('country').lower() in ['us', 'gb', 'au', 'ca'] else 'no_high_level'
        if filter_country_type:
            country_type = info.get('country_type')
            if country_type != filter_country_type:
                type2counter['filter'][f'filter country type: {country_type}'] += 1
                continue

        if filter_user_platform and info.get('user_info', {}).get('platform') != filter_user_platform:
            type2counter['filter'][f'filter platform: {info.get("user_info", {}).get("platform")}'] += 1
            continue

        if info.get('product') != 'genescope':
            type2counter['filter'][f'filter product: {info.get("product")}'] += 1
            continue

        # 时间范围过滤
        order_id = i.get('order_id', '')
        try:
            # 从order_id中提取时间戳 (格式: user_id_star_id_timestamp)
            parts = order_id.split("_")
            if len(parts) >= 3:
                ts_ms = parts[-1]
                order_timestamp = int(ts_ms)

                if start_timestamp and order_timestamp < start_timestamp:
                    type2counter['filter']['订单时间早于起始时间'] += 1
                    continue
                if end_timestamp and order_timestamp > end_timestamp:
                    type2counter['filter']['订单时间晚于结束时间'] += 1
                    continue
        except (ValueError, IndexError):
            # order_id格式不符合预期,如果设置了时间过滤则跳过该订单
            if start_date or end_date:
                type2counter['filter']['order_id格式错误,无法解析时间戳'] += 1
                continue

        filter_data.append(i)

    cprint(f"过滤后订单数: {len(filter_data)}", style="green")

    def model_id2condition(model_ids):
        """将model_ids映射为催单条件"""
        if "LogicControlAddTime" not in str(model_ids):
            return '无催单'
        if "ByPositiveAndNegative" in str(model_ids):
            return "积极阻碍"
        if "GeneralMode" in str(model_ids):
            return "通用催单"
        if "UserContinueSpeak" in str(model_ids):
            return "用户连续说话"
        return ",".join(model_ids)

    def get_group_val(item, group_key):
        """根据维度提取分组键列表"""
        msg_model_ids = item.get('msg_model_ids', [])
        ab_test_config = item.get('ab_test_config') or {}
        if group_key == 'rush':
            return '是' if "AddTime" in str(msg_model_ids) else '否'
        elif group_key == 'rush_msg':
            rush_msg_types = [mid for mid in msg_model_ids if 'AddTime' in mid]
            return set(rush_msg_types) if rush_msg_types else '无催单消息'
        elif group_key == 'ab_test_group':
            return ab_test_config.get('add_time_prompt_type', '未设置')
        elif group_key == 'rush_condition':
            return model_id2condition(msg_model_ids)
        elif group_key == 'country':
            if item['clickhouse_info']['country'].lower() in ['us', 'ca', 'au', 'gb']:
                return '核心四国'
            return '其他国家'
        else:
            raise ValueError("未知的分析维度: ")

    def get_group_key_value(item):
        val = ""
        for key in group_dimension.split(","):
            val += f"{get_group_val(item, key)},"
        return val.rstrip(",")

    group_key2orders = collections.defaultdict(list)

    for item in filter_data:
        group_key = get_group_key_value(item)
        group_key2orders[group_key].append(item)

    table_data = []
    all_group_keys = sorted(list(group_key2orders.keys()))
    for group_key in all_group_keys:
        orders = group_key2orders[group_key]
        trigger_count = sum(1 for o in orders if "AddTime" in str(o.get('msg_model_ids', [])))
        direct_convert_count = sum(1 for o in orders if o['clickhouse_info']['order_price'] > 0)
        total_convert_count = sum(1 for o in orders if o['clickhouse_info']['total_cost'] > 0)

        trigger_rate = f"{trigger_count / len(orders) * 100:.2f}%"
        direct_rate = f"{direct_convert_count / len(orders) * 100:.2f}%" if len(orders) else "0%"
        total_rate = f"{total_convert_count / len(orders) * 100:.2f}%" if len(orders) else "0%"

        table_data.append([
            group_key,
            trigger_rate,
            len(orders),
            direct_convert_count,
            direct_rate,
            total_convert_count,
            total_rate,
        ])

    columns = [group_dimension, '触发率 (%)', '订单数', '直转订单数', '直转率 (%)', '总转订单数', '总转率 (%)']
    tools.rich_print_list(table_data, columns=columns, title=f"{group_dimension} 催单消息和订单转化率分析")

    if type2counter['filter']:
        cprint("\n📊 数据过滤统计:", style="cyan")
        tools.rich_print_counter(type2counter['filter'], title='过滤原因统计')


if __name__ == "__main__":
    script()