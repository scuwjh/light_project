import os
import re
import time
import asyncio
import logging
import random
import pdb
import json
import collections
import concurrent.futures
from numpy.__config__ import show
import urllib3
from typing import List, Dict
import datetime
from functools import partial
from pathlib import Path
import hashlib
import traceback

import csv
import httpx
import backoff
import requests
import pandas as pd
from rich.console import Console
from rich.prompt import Prompt
from tqdm import tqdm
import numpy as np
import difflib

console_log_level = int(os.getenv("CONSOLE_LOG_LEVEL", 20))
try:
    from .log.log import init as init_log
except Exception:
    from log.log import init as init_log
finally:
    init_log(None, None, console_log_level=console_log_level)


# Disable SSL certificate verification for all requests
urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)


def list_of_lists_to_excel(data, file_path, sheet_name="Sheet1"):
    df = pd.DataFrame(data)
    df.to_excel(file_path, sheet_name=sheet_name, index=False)


console = Console()
cprint = console.print

# 添加一个全局字典来记录错误信息的打印时间
_error_print_cache = {}

def _print_detailed_error_with_throttle(e, error_context="", throttle_seconds=10):
    """
    控制错误信息打印频率的辅助函数
    
    Args:
        e: 异常对象
        error_context: 错误上下文信息
        throttle_seconds: 限制时间间隔（秒）
    """
    error_key = f"{type(e).__name__}:{str(e)}"
    current_time = time.time()
    
    if error_key not in _error_print_cache or (current_time - _error_print_cache[error_key]) > throttle_seconds:
        # 打印详细错误信息
        print(f"详细错误信息 [{error_context}]:")
        print(f"  错误类型: {type(e).__name__}")
        print(f"  错误信息: {str(e)}")
        print(f"  错误堆栈:")
        tb_lines = traceback.format_exc().split('\n')
        for line in tb_lines[-8:]:  # 只显示最后8行堆栈信息
            if line.strip():
                print(f"    {line}")
        print("-" * 50)
        
        _error_print_cache[error_key] = current_time
    else:
        print(f"Error processing prompt: {e}")

def calculate_cost(response_dict):
    input_price_cached = 0.1  # 元/百万tokens
    input_price_uncached = 1.0  # 元/百万tokens
    output_price = 2.0  # 元/百万tokens

    prompt_cache_hit_tokens = response_dict.get('prompt_cache_hit_tokens', 0)
    prompt_cache_miss_tokens = response_dict.get('prompt_cache_miss_tokens', 0)
    completion_tokens = response_dict.get('completion_tokens', 0)

    input_cost_cached = (prompt_cache_hit_tokens / 1_000_000) * input_price_cached
    input_cost_uncached = (prompt_cache_miss_tokens / 1_000_000) * input_price_uncached

    output_cost = (completion_tokens / 1_000_000) * output_price

    total_cost = input_cost_cached + input_cost_uncached + output_cost

    cost = f"{total_cost:.4f} RMB"
    return cost

def zhprint(ss, **kwargs):
    from .psychic_tool import translate

    if isinstance(ss, str):
        cprint(translate(ss), **kwargs)
    else:
        cprint(ss, **kwargs)


def rich_exception_handler(func):
    console = Console()

    def wrapper(*args, **kwargs):
        try:
            return func(*args, **kwargs)
        except Exception:
            console.print_exception(show_locals=True)

    return wrapper


async def send_fs(msg="default msg.", title="服务异常报警"):
    import httpx

    async with httpx.AsyncClient(verify=False, timeout=1) as client:
        data = {
            "token": "20553001-459d-42de-932d-78789dd64cca",
            "title": title,
            "content_md": msg,
        }
        rsp = await client.post(
            url="https://feishu.light-do.com/robot/markdown", content=json.dumps(data)
        )

def send_fs_notify(msg="default msg.", title="通知", token=""):
    import requests

    token = os.getenv("FS_TOKEN", "") or token
    if not token:
        logging.error("FS_TOKEN is not set, skip send fs notify")
        return
    resp = requests.post(
        "https://feishu.light-do.com/robot/markdown",
        json={
            "token": token,
            "title": title,
            "content_md": msg,
        },
    )

    try:
        print(resp.text)
    except Exception as err:
        logging.exception(err)


html_headers = """
<head>
  <meta charset="UTF-8">
</head>
<style>
    h3[class*="advisor"] {
      background-color: lightblue;
    }
    h3[class*="user"] {
      background-color: lightgreen;
    }
</style>

"""
def path_choose(base_path, path_keywords: List[str] = [], is_dir=False, max_nums=10, exclude_keywords: List[str] = []):
    if isinstance(path_keywords, str):
        path_keywords = [path_keywords]
    if isinstance(exclude_keywords, str):
        exclude_keywords = [exclude_keywords]

    # 扫描 base_path 下的所有文件夹
    if is_dir:
        files = [str(p) for p in Path(base_path).glob("*") if p.is_dir()]
        files = [file for file in files if all(exclude_keyword not in file for exclude_keyword in exclude_keywords)]
        files = [file for file in files if all(path_keyword in file for path_keyword in path_keywords)]
    else:
        files = [str(p) for p in Path(base_path).glob("*") if p.is_file()]
        files = [file for file in files if all(exclude_keyword not in file for exclude_keyword in exclude_keywords)]
        files = [file for file in files if all(path_keyword in file for path_keyword in path_keywords)]

    # 按照修改时间排序
    files.sort(key=lambda x: os.path.getmtime(x), reverse=True)

    # 打印可选和不可选的文件
    selectable_files = []
    cprint("Please choose a file:")
    for i, file_path in enumerate(files):
        contains_all_keywords = all(keyword in file_path for keyword in path_keywords)
        if contains_all_keywords:
            selectable_files.append(file_path)
        if len(selectable_files) > max_nums-1:
            break

    for i, v in enumerate(selectable_files):
        cprint(f"[green]{i+1}. {v}[/green]")
    chosen_index = Prompt.ask(
        "Enter the file number",
        choices=[str(i + 1) for i in range(len(selectable_files))],
    )
    # 返回选择的文件的绝对路径
    return os.path.abspath(selectable_files[int(chosen_index) - 1])


def list_choose(ans):
    if not isinstance(ans, list):
        ans = list(ans)

    if len(ans) > 10:
        logging.error("ans length > 10, skip choose")
        ans = ans[:10]

    for i, v in enumerate(ans):
        cprint(f"[green]{i}. {v}[/green]")

    chosen_index = Prompt.ask(
        "Enter the file number", choices=[str(i) for i in range(len(ans))]
    )
    return ans[int(chosen_index)]

def execute_tasks_concurrently_for_item(
    args_list_dict: List[Dict],
    # arg_key: str,
    func,
    # result_key: str = "result",
    timeout=10,
    max_workers=10,
    append_path="",
    append_time_str="%m%d",
):
    if append_path:
        if append_time_str:
            append_path = append_path + "." + datetime.datetime.now().strftime(append_time_str)
        print("append_path: {}".format(append_path))

    total = tqdm(total=len(args_list_dict), desc="execute_tasks_concurrently")
    with concurrent.futures.ThreadPoolExecutor(max_workers=max_workers) as executor:
        futures = {
            executor.submit(func, args): i
            for i, args in enumerate(args_list_dict)
        }
        final_res = []

        for future in concurrent.futures.as_completed(futures):
            index = futures[future]
            try:
                res = future.result(timeout=timeout)
            except concurrent.futures.TimeoutError:
                print(f"Timeout error for prompt at index {index}")
                continue
            except Exception as e:
                _print_detailed_error_with_throttle(e, f"execute_tasks_concurrently_for_item index:{index}")
                continue
            finally:
                total.update()

            final_res.append(res)
            if append_path:
                try:
                    append2jsonl(res, append_path)
                except Exception as e:
                    logging.error("error append to jsonl: %s", e)
    return final_res

def execute_tasks_concurrently(
    args_list_dict: List[Dict],
    arg_key: str,
    func,
    result_key: str = "result",
    timeout=10,
    max_workers=10,
):
    total = tqdm(total=len(args_list_dict), desc="execute_tasks_concurrently")
    with concurrent.futures.ThreadPoolExecutor(max_workers=max_workers) as executor:
        futures = {
            executor.submit(func, args[arg_key]): i
            for i, args in enumerate(args_list_dict)
        }

        for future in concurrent.futures.as_completed(futures):
            index = futures[future]
            try:
                args_list_dict[index][result_key] = future.result(timeout=timeout)
            except concurrent.futures.TimeoutError:
                print(f"Timeout error for prompt at index {index}")
            except Exception as e:
                args_list_dict[index][result_key] = None
                _print_detailed_error_with_throttle(e, f"execute_tasks_concurrently index:{index}")
            finally:
                total.update()

    return args_list_dict


def get_list_most_item(ll: list, strict_mode: bool = False, return_mutil_res=False):
    # strict_mode: if count(a) == count(b): return None
    if not ll:
        return None

    # [a,a,a,b,b] -> a
    if not strict_mode:
        return collections.Counter(ll).most_common(1)[0][0]
    else:
        res = collections.Counter(ll).most_common(2)
        if len(res) == 1:
            return res[0][0]
        elif res[0][1] == res[1][1]:
            if return_mutil_res:
                return "{}&{}".format(res[0][1], res[1][1])
            return None
        else:
            return res[0][0]


def sentence_has_words(sentences, words):
    if isinstance(words, str):
        keywords = [words]
    elif isinstance(words, list):
        keywords = words
    else:
        raise "not support type: {}".format(type(words))
    for key in keywords:
        pattern = re.compile(rf"\b{key}\b", re.IGNORECASE)
        if res := pattern.search(sentences):
            return res.span()
    return False


def check_filepath_ok(path, ask=True):
    # 检查path是否存在，如果存在 ask
    # 返回True 表示无风险
    import os

    if not os.path.exist(path):
        return True
    if ask:
        y = input(f"path: {path} exist. \noverwrite: (Y/other)")
        if y == "Y":
            return True
    return False


class SetEncoder(json.JSONEncoder):
    def default(self, obj):
        if isinstance(obj, set):
            return list(obj)
        elif isinstance(obj, datetime.datetime):
            return int(obj.timestamp() * 1000)  # 将datetime对象转换为毫秒时间戳
        elif isinstance(obj, datetime.date):
            return int(datetime.datetime.combine(obj, datetime.datetime.min.time()).timestamp() * 1000)  # 将date对象转换为毫秒时间戳
        return json.JSONEncoder.default(self, obj)


def compute_md5_hash(string):
    string = str(string)
    md5_hash = hashlib.md5()
    md5_hash.update(string.encode("utf-8"))
    return md5_hash.hexdigest()


def cal_list_distribution(data, key, desc="", show=True):
    if not isinstance(data, list):
        print("data is not list")
        return
    counter = collections.Counter()
    for item in data:
        if isinstance(item, dict):
            if key not in item:
                counter["key miss"] += 1
            else:
                counter[item[key]] += 1
        elif isinstance(item, str):
            counter[item] += 1

    counter["total"] = len(data)
    if desc and show:
        cprint("desc: ", desc, end=" ")
    if show:
        cprint(counter)
    return counter


def load_json(path, max_size=None):
    print("load data from : {}".format(path), end=" ")
    data = json.load(open(path))
    print(f"end, data lengths: {len(data)}")
    return data

def yield_jsonl(path, max_size=None, **kwargs):
    print(f"yield data from: {path}", end=" ", flush=True)
    size = 0
    with open(path, 'r') as file:
        for i, line in enumerate(file):
            line = line.strip()
            if not line:
                continue
            if max_size and i > max_size:
                break
            size += 1
            yield json.loads(line)
    print(f"end, data lengths: {size}")

def load_pkl(path):
    import pickle
    print(f"load pkl data from: {path}", end=" ", flush=True)
    with open(path, 'rb') as f:
        res = pickle.load(f)
    print(f"end, data lengths: {len(res)}")
    return res

def load_jsonl(path, max_size=None, **kwargs):
    print(f"load data from: {path}", end=" ", flush=True)
    data = []

    if "contain" in kwargs:
        print(f", filter by contain: {kwargs['contain']}", end=" ", flush=True)
    
    with open(path, 'r') as file:
        for line in file:
            line = line.strip()
            if not line:
                continue
            if "contain" in kwargs:
                if kwargs['contain'] not in line:
                    continue
            try:
                val = json.loads(line)
                if val is None:
                    continue
                data.append(val)
            except json.JSONDecodeError:
                logging.error("error load json")
                continue
            
            if max_size and len(data) >= max_size:
                break
    
    print(f"end, data lengths: {len(data)}")
    return data

def append2jsonl(data: List[Dict], path: str):
    if not isinstance(data, list):
        data = [data]
    data = [i for i in data if i is not None]
    if not os.path.exists(path):
        save2jsonl(data, path)
    else:
        with open(path, 'a') as f:
            for line in data:
                f.write(json.dumps(line, cls=SetEncoder, ensure_ascii=False) + '\n')

def save2jsonl(data: List[Dict], path: str, add_timestamp=False, time_str="%m%d%H%M", time_str_in_end=True):
    if isinstance(data, str):
        print("data is string, skip save")
        return 
    if not isinstance(path, str):
        print("path is not string, skip save")
        return 

    if time_str != "%m%d%H%M":
        add_timestamp = True
    if not time_str:
        add_timestamp = False

    now = datetime.datetime.now()
    time_str = now.strftime(time_str)

    if add_timestamp:
        if time_str_in_end:
            path = path + "." + time_str
        else:
            path = path.split(".")
            path.insert(-1, time_str)
            path = ".".join(path)

    if len(data) == 0:
        print("len object: {} is empty skip save.".format(len(data)))
        return
    else:
        print("save2jsonl len object: {}, save file: {}".format(len(data), path))

    with open(path, 'w') as f:
        for line in tqdm(data, total=len(data), desc='write_jsonl'):
            try:
                f.write(json.dumps(line, cls=SetEncoder, ensure_ascii=False) + '\n')
            except Exception as e:
                print("write jsonl error, skip, error: {}".format(e))
                continue

    print(f"write jsonl data 2: {path}")
    return path

def save2json(ob, path, indent=2, add_timestamp=False, overwrite=False, time_str="%m%d%H%M", time_str_in_end=True):
    if isinstance(ob, str):
        print("ob is string, check input path: {}".format(path))
        return 

    if time_str != "%m%d%H%M":
        add_timestamp = True
    if not time_str:
        add_timestamp = False

    if len(ob) == 0:
        print("len object: {} is empty skip save.".format(len(ob)))
        return
    else:
        print("save2json len object: {}".format(len(ob)))

    now = datetime.datetime.now()
    time_str = now.strftime(time_str)

    if add_timestamp:
        if time_str_in_end:
            path = path + "." + time_str
        else:
            path = path.split(".")
            path.insert(-1, time_str)
            path = ".".join(path)

    try:
        with open(path, "w") as f:
            json.dump(ob, f, indent=indent, cls=SetEncoder, ensure_ascii=False)
            print("save object to file: {}".format(path))
    except:
        print("error save object to file: {}".format(path))
        basename = os.path.basename(path)
        path = "/tmp/{}".format(basename)
        with open(path, "w") as f:
            json.dump(ob, f, indent=indent, cls=SetEncoder)
            print("save object to file: {}".format(path))
    return path

def save_counter_to_json_sorted(counter, path, **kwargs):
    """将 Counter 按值降序保存到 JSON 文件中。"""
    sorted_items = sorted(counter.items(), key=lambda item: item[1], reverse=True)
    sorted_dict = collections.OrderedDict(sorted_items)
    save2json(sorted_dict, path, **kwargs)


def request_openai_embedding(
    texts: List[str], channel="gptapi.us", model="text-embedding-ada-002"
):
    import requests
    import json

    if channel == "x-see":
        url = "https://aigc.x-see.cn/v1/embeddings"
        token = ""
    elif channel == "gptapi.us":
        url = "https://www.gptapi.us/v1/embeddings"
        token = ""
    elif channel == "openai":
        url = "https://api.openai.com/v1/embeddings"
        token = ""
        token = "text-embedding-ada-002"
    else:
        raise ValueError(f"not support channel: {channel}")

    payload = json.dumps({"model": model, "input": texts})
    headers = {"Authorization": token, "Content-Type": "application/json"}

    be_time = time.time()
    response = requests.request("POST", url, headers=headers, data=payload)
    cost = (time.time() - be_time) * 1000
    cost = round(cost, 0)
    time_cost = str(cost) + "ms"

    embeddings = [None] * len(texts)
    try:
        res = response.json()
        usage = res.get("usage", {})
        logging.info(
            "embedding cost: %s, channel: [%s], model: [%s] token useage: %s",
            time_cost,
            channel,
            model,
            usage,
        )
        for each in res["data"]:
            embeddings[each["index"]] = each["embedding"]
        for each in embeddings:
            if not each:
                logging.erorr("request embedding but some text is empty!")

        return embeddings
    except Exception as e:
        logging.error("error: %s resp: %s", e, response.text)
        return embeddings

def load_data_from_path_list(paths: List[str]):
    data = None

    for i in tqdm(paths, desc="load data from path"):
        if not os.path.exists(i):
            logging.error("path: %s not exist, skip.", i)
            continue
        t = json.load(open(i))
        if data is None:
            data = t
        elif isinstance(data, list):
            data.extend(t)
        elif isinstance(data, dict):
            data.update(t)
        else:
            raise ValueError("not support data type %s", type(t))

    logging.info("load data end, data length: %d", len(data))

    return data

def write_page_for_demo_path(path):
    pages = os.listdir(path)
    pages = [[os.path.join(path, i), i] for i in pages if i.endswith(".html")]
    pages.sort()
    for i, (page, basename) in enumerate(tqdm(pages, desc="write page for path")):
        f = open(page, "a")
        prev_page = pages[i - 1][-1] if i > 0 else pages[-1][-1]
        next_page = pages[i + 1][-1] if i < len(pages) - 1 else pages[0][-1]
        random_page = random.choice([p[-1] for p in pages if p != page])

        button_html = """
        <style>
        .nav-button {{
            padding: 10px 20px;
            margin: 5px;
            text-decoration: none;
            color: white;
            background-color: #007BFF;
            border-radius: 5px;
            display: inline-block;
        }}
        .nav-button:hover {{
            background-color: #0056b3;
        }}
        </style>
        <div style="text-align: center;">
            <a href="{prev_page}" class="nav-button">上一个</a>
            <a href="{random_page}" class="nav-button">随机</a>
            <a href="{next_page}" class="nav-button">下一个</a>
        </div>""".format(
            prev_page=prev_page, next_page=next_page, random_page=random_page
        )

        f.write(button_html)
        f.close()

def read_jsonl(file_path):
    """
    Reads a JSONL (JSON Lines) file and returns a list of JSON-serializable objects.

    Args:
        Path to the JSONL file.
    
    Returns:
        List of JSON-serializable objects.
    """
    data = []
    try:
        with open(file_path, 'r', encoding='utf-8') as file:
            for line in file:
                data.append(json.loads(line.strip()))
    except FileNotFoundError:
        print(f"File not found: {file_path}")
    except json.JSONDecodeError as e:
        print(f"Error decoding JSON: {e}")
    
    print("load {} item data from path {}".format(len(data), file_path))
    return data

def query_deekseek_balance():

    def _query(token):
        import requests

        url = "https://api.deepseek.com/user/balance"
        payload={}
        headers = {
          'Accept': 'application/json',
          'Authorization': 'Bearer {}'.format(token)
        }
        
        response = requests.request("GET", url, headers=headers, data=payload)
        return response.json()

    tokens = [
        "sk-d84adb3653fb4ceb825881fa2b555969", # 176
    ]
    tokens_zh = ['176']

    for token, zh in zip(tokens, tokens_zh):
        res = _query(token)
        cprint(zh, "\n", res)

def now_date():
    return datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")

def now_ts_ms():
    return int(time.time() * 1000)

def append_log(data=None, file_path=None):

    if not data:
        return

    if isinstance(data, dict) and "time" not in data:
        data['time'] = now_date()

    if not file_path:
        file_path = os.path.join(os.getcwd(), 'extra.jsonl')
        
    os.makedirs(os.path.dirname(file_path), exist_ok=True)
    
    with open(file_path, 'a', encoding='utf-8') as f:
        f.write(json.dumps(data, ensure_ascii=False) + '\n')

import math
import statistics
from collections import Counter
from typing import List

def display_distribution(data: List[int], title = "数据分布展示") -> None:
    """
    在终端中可视化整数列表的分布情况，包含多维度统计分析
    
    参数：
        data: 要分析的整数列表
    """
    
    if not data:
        print("输入数据为空")
        return

    # 基础数据准备
    n = len(data)
    data_sorted = sorted(data)
    min_val = data_sorted[0]
    max_val = data_sorted[-1]
    
    # 判断是否为全整数
    is_integer = all(x == int(x) for x in data)
    
    
    mean = statistics.mean(data)
    median = statistics.median(data)
    stdev = statistics.stdev(data) if n >= 2 else 0.0
    
    # 众数计算
    counts = Counter(data)
    max_count = max(counts.values(), default=0)
    modes = [k for k, v in counts.items() if v == max_count]
    mode_str = (f"众数: {modes}" if len(modes) == 1 else 
               f"多众数: {modes} (各出现{max_count}次)") if modes else "无众数"
    
    # 分位数计算
    quartiles = statistics.quantiles(data, n=4)
    deciles = statistics.quantiles(data, n=10)
    
    
    if is_integer:
        min_val = int(min_val)
        max_val = int(max_val)
        range_size = max_val - min_val + 1
        
        # 小范围整数使用精确分箱
        if range_size <= 20:
            bins = list(range(min_val, max_val + 2))  # 左闭右开区间
            num_bins = len(bins) - 1
        else:
            # 大范围整数使用等宽分箱
            num_bins = 10
            bin_width = math.ceil((max_val - min_val) / num_bins)
            bins = [min_val + i*bin_width for i in range(num_bins + 1)]
            bins[-1] = max_val + 1  # 确保包含最大值
    else:
        # 浮点数分箱
        num_bins = 10
        if min_val == max_val:
            bins = [min_val, min_val + 1e-9]
        else:
            bin_width = (max_val - min_val) / num_bins
            bins = [min_val + i*bin_width for i in range(num_bins + 1)]
            bins[-1] = max_val + 1e-9  # 确保包含最大值
    
    num_bins = len(bins) - 1
    
    # 计算频数
    freq = [0] * num_bins
    for val in data:
        for i in range(num_bins):
            if bins[i] <= val < bins[i+1]:
                freq[i] += 1
                break
    
    # 动态调整直方图显示比例
    max_freq = max(freq) if freq else 1
    hist_width = 50  # 最大显示宽度
    step = max(1, math.ceil(max_freq / hist_width)) if max_freq else 1
    
    # 生成直方图字符串
    histogram = []
    for i in range(num_bins):
        lower = bins[i]
        upper = bins[i+1]
        
        # 优化整数显示
        if is_integer and bins[i+1] - bins[i] == 1:
            label = f"{int(lower)}"
        else:
            label = f"{lower:.1f}-{upper:.1f}"
        
        # 生成条形
        bar = "█" * (freq[i] // step)
        histogram.append(f"{label:>15} | {bar} ({freq[i]})")
    
    # ======================
    # 终端输出格式化
    # ======================
    
    print("=" * 70)
    print(f"[{title:^70}]")
    print("=" * 70)
    
    # 基本统计
    print("\n【基础统计】")
    print(f"样本总数: {n}")
    print(f"取值范围: {min_val} ~ {max_val}")
    print(f"平均值: {mean:.2f}  |  中位数: {median:.2f}")
    print(f"标准差: {stdev:.2f}  |  {mode_str}")
    
    # 分位数信息
    print("\n【分位数分布】")
    per_rate = [10, 20, 30, 40, 50, 60, 70, 80, 90, 95, 99, 100]
    percentiles_res = [[i, np.percentile(data, i)] for i in per_rate]
    print("分位:", "  ".join(f"P{i}:{d:.2f}" for i, d in percentiles_res))
    
    # 直方图显示
    print(f"\n【分布直方图 (每个 █ 代表 {step} 个样本)】")
    print("\n".join(histogram))
    print("=" * 70)

def get_value_by_dict_path(item:dict, path:str):
    paths = [i.strip() for i in path.split(".") if i.strip()]
    item = item
    try:
        for idx, p in enumerate(paths):
            if idx == len(paths) - 1:
                if ">" in p:
                    p, val = p.split(">")
                    val = float(val)
                    if p not in item:
                        return "?"
                    else:
                        return str(float(item[p]) > val)
                elif "<" in p:
                    p, val = p.split("<")
                    val = float(val)
                    if p not in item:
                        return "?"
                    else:
                        return str(float(item[p]) < val)
                elif "!=" in p:
                    p, val = p.split("!=")
                    return str(str(item[p]) != str(val))
                elif "==" in p:
                    p, val = p.split("==")
                    return str(str(item[p]) == str(val))
                # elif "IN" in p:
                #     pass
                    # p, val = p.split("IN")
                    # try:
                    #     val = eval(val)
                    # except:
                    #     val = []
                    # return str(str(item[p]) in val)
            item = item.get(p, {})
        if item == {}:
            return "?"
        return str(item)
    except:
        return "?"

def sentence_is_question(sentence, accpet_short=True) -> bool:
    contains = [
          "why ", "who ", "what ", "when ", "where", "whose ", "how ", "?",
          "do we ", "do you ", "do they ", "does he ", "does she ",
          "did we ", "did you ", "did they ", "did he ", "did she ", "have we ", "have you ", "have they ",
          "has he ", "has she ", "had we ", "had they ", "had you ", "had he ", "had she ", "may i ",
          "are you ", "are they ", "is he ", "is she ", "was he ", "was she ", "should we ", "should they ", "should he ", "should she ",
    ]
    pattern = [
       "can ", "could ", "would ", "will ", "are ", "were ",
    ]
    if accpet_short:
        contains = [i.strip() for i in contains]
        pattern = [i.strip() for i in pattern]
    lower_str = sentence.lower()
    for cot in contains:
        if cot in lower_str:
            return True
    for pat in pattern:
        if lower_str.startswith(pat):
            return True
    return False

text2embed_cache = {}

def sort_by_embedding(reference, datas, encode_model, text_key=lambda x: x, show_bar=False, return_distance=False):
    global text2embed_cache
    todo_texts = [text_key(d) for d in datas]
    todo_texts = [i for i in todo_texts if i not in text2embed_cache]
    if todo_texts:
        embeddings = encode_model.encode(todo_texts, show_progress_bar=show_bar)
        for text, embedding in zip(todo_texts, embeddings):
            text2embed_cache[text] = embedding
            
    reference_embedding = encode_model.encode(text_key(reference), show_progress_bar=show_bar)
    embeddings = [text2embed_cache[text_key(i)] for i in datas]
    
    similarities = np.dot(embeddings, reference_embedding) / (
        np.linalg.norm(embeddings, axis=1) * np.linalg.norm(reference_embedding)
    )
    sorted_data = sorted(zip(similarities, datas), key=lambda x: x[0], reverse=True)
    if return_distance:
        return sorted_data
    else:
        return [i[1] for i in sorted_data]

def vllm_model_info(base_url):
   base_url = base_url.strip("/")
   if "v1" not in base_url:
       base_url = base_url + "/v1"
   url = base_url + "/models"
   rsp = requests.get(url, verify=False)
   resp = rsp.json()
   model_info = resp.get('data', [{}])[0].get('id', '')
   return model_info   

def extract_json_from_response(ss):
    if "ss" == "[]":
        return []
    while "</think>" in ss:
        ss = ss[ss.index("</think>")+len("</think>"):]
        ss = ss.strip()

    ss = ss.strip()
    try:
        ss = eval(ss)
        return ss
    except:
        pass
    try:
        ss = json.loads(ss)
        return ss
    except:
        pass
    if ss.startswith("```json"):
        ss = ss[len("```json"):]
    if ss.endswith("```"):
        ss = ss[:-len("```")]
    if "```" in ss:
        ss = ss[:ss.index("```")]

    try:
        ss = json.loads(ss)
        return ss
    except:
        pass

    try:
        ss = eval(ss)
        return ss
    except:
        pass

    try:
        ss_begin, ss_end = ss.index("{"), ss.rindex("}") + 1
        ss = eval(ss[ss_begin:ss_end])
        return ss
    except:
        pass

    return None

def auto_find_depoly_urls(keywords, only_local=False, use_smart_selection=False, selection_strategy="min_waiting"):
    """
    自动查找部署的URL，支持智能节点选择
    
    Args:
        keywords: 模型关键词
        only_local: 是否只使用本地URL
        use_smart_selection: 是否使用基于负载的智能选择
        selection_strategy: 选择策略 ("min_waiting", "min_total", "min_load")
    
    Returns:
        匹配的URL列表，如果启用智能选择则按负载排序
    """
    urls = [
        "http://shiluan.space:18334/v1",
        "http://shiluan.space:18330/v1",
        "http://shiluan.space:18331/v1",
        "http://shiluan.space:18310/v1",
        "http://shiluan.space:18311/v1",
        "http://shiluan.space:18312/v1",
        "http://shiluan.space:18313/v1",
        "http://shiluan.space:18314/v1",
        "http://shiluan.space:18315/v1",
        "http://shiluan.space:18316/v1",
        "http://shiluan.space:18317/v1",
        "http://shiluan.space:18318/v1",
        "http://shiluan.space:18319/v1",
        "http://shiluan.space:18300/v1",
        "http://shiluan.space:18301/v1",
        "http://shiluan.space:18302/v1",
        "http://shiluan.space:18303/v1",
        "http://shiluan.space:18304/v1",
        "http://shiluan.space:18305/v1",
        "http://shiluan.space:18306/v1",
        "http://shiluan.space:18307/v1",
        "http://shiluan.space:18308/v1",
        "http://shiluan.space:18309/v1",
        "http://192.168.12.226:18001/v1",
        "http://192.168.12.228:18001/v1",
        "http://192.168.12.226:28030/v1",
        "http://192.168.12.228:28030/v1",
        "http://192.168.12.228:18030/v1",
        "http://192.168.12.226:18030/v1",
        "http://192.168.12.226:18032/v1",
        "http://192.168.12.228:18031/v1",
        "http://192.168.12.226:28031/v1",
        "http://192.168.12.226:28032/v1",
    ]
    if only_local:
        urls = [f"http://127.0.0.1:{i}/v1" for i in range(8000, 8010)]
    urls = list(set(urls))
    ok_urls = []
    for i in urls:
        try:
            model_info = vllm_model_info(i)
        except:
            continue

        if keywords.lower() in model_info.lower():
            ok_urls.append(i)
            cprint(f"[green]url: {i} model_info: {model_info} match[/green]")
        else:
            cprint(f"[red]url: {i} model_info: {model_info} not match[/red]")
    
    if not ok_urls:
        cprint(f"no match url for {keywords}", style="bold red")
        # raise Exception(f"no match url for {keywords}")
        return ok_urls
    
    cprint("total urls: ", len(ok_urls))
    
    # 如果启用智能选择，根据节点负载排序
    if use_smart_selection and ok_urls:
        try:
            # 导入节点选择器
            import sys
            import os
            sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))
            from node_selector import NodeSelector
            
            selector = NodeSelector()
            
            # 获取所有节点的负载信息
            load_info = selector.get_node_load_info(ok_urls)
            cprint("[yellow]节点负载信息:[/yellow]")
            
            available_nodes = []
            for url, info in load_info:
                if info["is_available"]:
                    available_nodes.append((url, info))
                    cprint(f"[green]{url}: waiting={info['waiting']}, running={info['running']}, total={info['total_load']}[/green]")
                else:
                    cprint(f"[red]{url}: 不可用 - {info['error_message']}[/red]")
            
            if available_nodes:
                # 根据策略排序
                if selection_strategy == "min_waiting":
                    available_nodes.sort(key=lambda x: x[1]['waiting'])
                elif selection_strategy == "min_total":
                    available_nodes.sort(key=lambda x: (x[1]['running'] + x[1]['waiting'] + x[1]['swapped']))
                elif selection_strategy == "min_load":
                    available_nodes.sort(key=lambda x: (x[1]['running'] + x[1]['waiting']))
                
                # 返回排序后的URL列表
                sorted_urls = [url for url, _ in available_nodes]
                cprint(f"[green]智能排序后的URL列表 (策略: {selection_strategy}):[/green]")
                for i, url in enumerate(sorted_urls):
                    info = next(info for u, info in available_nodes if u == url)
                    cprint(f"  {i+1}. {url} (waiting: {info['waiting']}, load: {info['total_load']})")
                
                return sorted_urls
            else:
                cprint("[yellow]没有可用的节点，返回原始URL列表[/yellow]")
                
        except Exception as e:
            cprint(f"[red]智能选择失败: {e}，使用原始URL列表[/red]")
    
    return ok_urls

def select_best_node_by_load(urls, strategy="min_waiting"):
    """
    根据负载选择最佳节点（便捷函数）
    
    Args:
        urls: 候选URL列表
        strategy: 选择策略 ("min_waiting", "min_total", "min_load")
    
    Returns:
        最佳节点URL，如果没有可用节点则返回None
    """
    try:
        # 导入节点选择器
        import sys
        import os
        sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))
        from node_selector import select_idle_node
        
        return select_idle_node(urls, strategy)
    except Exception as e:
        cprint(f"[red]选择最佳节点失败: {e}[/red]")
        return urls[0] if urls else None

def print_nodes_load_status(urls):
    """
    打印节点负载状态（便捷函数）
    
    Args:
        urls: 节点URL列表
    """
    try:
        # 导入节点选择器
        import sys
        import os
        sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))
        from node_selector import print_nodes_status
        
        print_nodes_status(urls)
    except Exception as e:
        cprint(f"[red]获取节点状态失败: {e}[/red]")

def find_gpu_with_enough_memory(min_memory_gb=20):
    """
    查找显存大于指定值的第一张显卡
    Args:
        min_memory_gb: 最小显存要求(GB)
    Returns:
        满足要求的第一个显卡序号,如果没有返回None
    """
    try:
        import torch
        if not torch.cuda.is_available():
            return None
            
        for i in range(torch.cuda.device_count()):
            total_memory = torch.cuda.get_device_properties(i).total_memory / (1024**3)  # 转换为GB
            if total_memory > min_memory_gb:
                return i
        return None
    except:
        return None


default_encode_model = None
def load_or_get_encode_model():
    from sentence_transformers import SentenceTransformer
    global default_encode_model
    if default_encode_model is None:
        default_encode_model = SentenceTransformer("/data3/public/models/all-MiniLM-L6-v2")
    return default_encode_model

def dedup_by_text_radious(texts, threshold=0.6):
    """
    使用编辑距离进行文本去重
    Args:
        texts: 文本列表
        threshold: 相似度阈值，超过此阈值认为是重复文本
    Returns:
        去重后的文本列表
    """
    
    texts = [i.strip() for i in texts if i.strip()]
    if not texts:
        return []
    
    dedup_texts = []
    
    for text in texts:
        is_duplicate = False
        for existing_text in dedup_texts:
            # 计算相似度
            similarity = difflib.SequenceMatcher(None, text, existing_text).ratio()
            if similarity >= threshold:
                is_duplicate = True
                break
        
        if not is_duplicate:
            dedup_texts.append(text)
    
    return dedup_texts

def reply_is_similar_context(msc_dict, reply):
    advisor_msgs = [i for i in msc_dict if i['from_user'] == False]
    for i in advisor_msgs[:-3:-1]:
        begin_part = " ".join(i['text'].split()[:5])
        reply_begin_part = " ".join(reply.split()[:5])

        if difflib.SequenceMatcher(None, begin_part, reply_begin_part).ratio() > 0.8:
            return True

        if difflib.SequenceMatcher(None, i['text'], reply).ratio() > 0.8:
            return True
    return False

def dedup_by_embedding(texts, threshold=0.6, min_community_size=1, encode_model=None):

    from sentence_transformers.util import community_detection
    texts = [i.strip() for i in texts if i.strip()][:]
    if not texts:
        return []
    encode_model = encode_model or load_or_get_encode_model()

    group_res = community_detection(
        encode_model.encode(texts, show_progress_bar=False),
        threshold=threshold,
        min_community_size=min_community_size,
    )
    dedup_texts = []
    for group in group_res:
        dedup_texts.append(texts[group[0]])
    return dedup_texts


def rich_print_counter(counter, title="Counter", write_to_file=False, show_top_k=0):
    import os
    import inspect
    from datetime import datetime
    from rich.table import Table
    from rich.console import Console
    
    table = Table(title=f"{title}")
    table.add_column("Idx", justify="left")
    table.add_column("Item", justify="left")
    table.add_column("Count", justify="right")
    table.add_column("Percentage", justify="right")
    
    total_count = sum(counter.values())
    sorted_items = sorted(counter.items(), key=lambda x: x[1], reverse=True)
    
    # 准备数据行
    data_rows = []
    for idx, (item, count) in enumerate(sorted_items):
        percentage = f"{count/total_count:.2%}" if total_count > 0 else "0.00%"
        row_data = [str(idx), str(item), str(count), percentage]
        data_rows.append(row_data)
        if show_top_k > 0 and idx >= show_top_k:
            break
        table.add_row(*row_data)

    if show_top_k > 0:
        row_data = ["", f"其他({len(sorted_items)-show_top_k})项省略", "...", "..."]
        table.add_row(*row_data)
        data_rows.append(row_data)
    
    # 总计行
    if total_count > 0:
        separator_row = ["", "——", "——", "——"]
        total_row = ["", "Total", str(total_count), "100.00%"]
        table.add_row(*separator_row)
        table.add_row(*total_row)
        data_rows.append(separator_row)
        data_rows.append(total_row)
    
    # 显示Rich表格
    console = Console()
    console.print(table)
    
    # 同时生成markdown格式并追加到文件
    def generate_markdown_content():
        # 获取调用此函数的文件路径
        frame = inspect.currentframe()
        try:
            caller_frame = frame.f_back
            caller_file = caller_frame.f_code.co_filename
            caller_file = os.path.basename(caller_file)  # 只保留文件名
        except:
            caller_file = "unknown_file"
        finally:
            del frame
        
        # 生成时间戳
        timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        
        # 构建markdown内容
        md_content = f"\n\n---\n\n"
        md_content += f"## {title} STAT\n\n"
        md_content += f"**生成时间**: {timestamp}  \n"
        
        # 构建表头
        headers = ["Idx", "Item", "Count", "Percentage"]
        md_content += "| " + " | ".join(headers) + " |\n"
        md_content += "|" + "|".join([" --- " for _ in headers]) + "|\n"
        
        # 添加数据行
        for row in data_rows:
            md_content += "| " + " | ".join(row) + " |\n"
        
        md_content += f"\n\n"
        
        return md_content
    
    return generate_markdown_content()

def rich_print_list(data: List[any], columns: List[str], title="Tabel"):
    """
    打印列表数据为Rich表格，并返回markdown格式内容

    Args:
        data: 数据列表，每个元素是一行数据
        columns: 列名列表
        title: 表格标题

    Returns:
        str: markdown格式的表格内容
    """
    import os
    import inspect
    from datetime import datetime
    from rich.table import Table
    from rich.console import Console

    # 创建Rich表格
    table = Table(title=title)
    for column in columns:
        table.add_column(column, justify="left")

    # 准备数据行（用于Rich表格和markdown）
    data_rows = []
    for row in data:
        formatted_row = [str(round(i, 3)) if isinstance(i, float) else str(i) for i in row]
        data_rows.append(formatted_row)
        table.add_row(*formatted_row)

    # 显示Rich表格
    console = Console()
    console.print(table)

    # 生成markdown内容
    def generate_markdown_content():
        # 获取调用此函数的文件路径
        frame = inspect.currentframe()
        try:
            caller_frame = frame.f_back
            caller_file = caller_frame.f_code.co_filename
            caller_file = os.path.basename(caller_file)
        except:
            caller_file = "unknown_file"
        finally:
            del frame

        # 生成时间戳
        timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

        # 构建markdown内容
        md_content = f"\n\n---\n\n"
        md_content += f"## {title}\n\n"
        md_content += f"**生成时间**: {timestamp}  \n"
        md_content += f"**数据行数**: {len(data_rows)}  \n\n"

        # 构建表头
        md_content += "| " + " | ".join(columns) + " |\n"
        md_content += "|" + "|".join([" --- " for _ in columns]) + "|\n"

        # 添加数据行
        for row in data_rows:
            md_content += "| " + " | ".join(row) + " |\n"

        md_content += f"\n\n"

        return md_content

    return generate_markdown_content()


def input_with_timeout(prompt="Continue? [y/n]", timeout=10, default="y"):
    import sys, select
    """
    带超时功能的输入函数，超时自动返回默认值
    
    Args:
        prompt (str): 提示信息
        timeout (int): 超时时间（秒）
        default (str): 默认返回值
        
    Returns:
        str: 用户输入或默认值
    """
    from rich.prompt import Confirm
    cprint(f"{prompt} (默认 {timeout}s 后选择 '{default}')")
    
    ready, _, _ = select.select([sys.stdin], [], [], timeout)
    
    if ready:
        try:
            result = Confirm.ask(prompt, default=(default.lower() == 'y'))
            return 'y' if result else 'n'
        except KeyboardInterrupt:
            console.print("\n操作已取消")
            return 'n'
    else:
        console.print(f"\n超时，自动选择: {default}")
        return default

def format_ts_ms_for_train(ts_ms):
    import datetime

    dt_object = datetime.datetime.fromtimestamp(ts_ms / 1e3)
    format_str = dt_object.strftime("%Y-%m-%d %H:%M:%S")
    return format_str


def print_label_count_and_label_lens_display(label2lens, title="", target_p_vals=None, output_format="rich", write_to_file=False, show_top_k=0):
    import os
    import inspect
    from datetime import datetime
    from rich.table import Table
    from rich.console import Console

    if target_p_vals is None:
        target_p_vals = [0, 10, 30, 50, 70, 85, 90, 99, 100]

    # 构建表格数据（公共逻辑）
    all_labels = list(label2lens.keys())
    label_counter = Counter({k: len(v) for k, v in label2lens.items()})
    all_count = sum(label_counter.values())
    all_labels.sort()
    all_lens = []

    # 准备数据行
    data_rows = []
    for idx, label in enumerate(all_labels):
        lens = label2lens[label]
        all_lens.extend(lens)

        # 动态计算百分位数
        percentiles = [f"{np.percentile(lens, p):.1f}" for p in target_p_vals]

        row_data = [
            label,
            str(label_counter[label]),
            f"{label_counter[label]/all_count:.2%}",
            *percentiles
        ]
        data_rows.append(row_data)

        # 如果设置了 show_top_k，则只显示前 k 个
        if show_top_k > 0 and idx >= show_top_k - 1:
            # 添加省略行
            if idx < len(all_labels) - 1:
                omitted_count = len(all_labels) - show_top_k
                # 计算剩余所有标签的总长度
                remaining_lens = []
                for remaining_label in all_labels[show_top_k:]:
                    remaining_lens.extend(label2lens[remaining_label])
                all_lens.extend(remaining_lens)
                data_rows.append([f"其他({omitted_count})项省略", "...", "...", *["..." for _ in target_p_vals]])
            break

    # 总计行（分隔线和总计）
    separator_row = ["——", "——", "——", *["——" for _ in target_p_vals]]
    total_percentiles = [f"{np.percentile(all_lens, p):.1f}" for p in target_p_vals]
    total_row_data = [
        "TOTAL",
        str(all_count),
        "100%",
        *total_percentiles
    ]

    # 默认使用Rich格式显示在终端
    table = Table(title=title or "Label Statistics")
    table.add_column("Label", justify="left")
    table.add_column("Count", justify="right")
    table.add_column("rate", justify="right")

    # 动态添加百分位数列
    for p in target_p_vals:
        table.add_column(f"p{p}", justify="right")

    # 添加数据行到Rich表格
    for row in data_rows:
        table.add_row(*row)

    # 添加分隔线和总计行
    table.add_row(*separator_row)
    table.add_row(*total_row_data)

    console = Console()
    console.print(table)

    # 生成markdown内容的函数
    def generate_markdown_content():
        # 获取调用此函数的文件路径
        frame = inspect.currentframe()
        try:
            caller_frame = frame.f_back.f_back  # 需要回退两层因为有内部函数
            caller_file = caller_frame.f_code.co_filename
            caller_file = os.path.basename(caller_file)  # 只保留文件名
        except:
            caller_file = "unknown_file"
        finally:
            del frame

        # 生成时间戳
        timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

        # 构建markdown内容
        md_content = f"\n\n---\n\n"
        md_content += f"## {title or 'Label Statistics'} STAT\n\n"
        md_content += f"**生成时间**: {timestamp}  \n"

        # 构建表头
        headers = ["Label", "Count", "Rate"] + [f"p{p}" for p in target_p_vals]
        md_content += "| " + " | ".join(headers) + " |\n"
        md_content += "|" + "|".join([" --- " for _ in headers]) + "|\n"

        # 添加数据行
        for row in data_rows:
            md_content += "| " + " | ".join(row) + " |\n"

        # 添加分隔线和总计行
        md_content += "| " + " | ".join(separator_row) + " |\n"
        md_content += "| " + " | ".join(total_row_data) + " |\n"

        md_content += f"\n\n"

        return md_content

    # 返回markdown内容（与rich_print_counter保持一致的接口）
    return generate_markdown_content()

if __name__ == "__main__":
    # t = path_choose("/data/shiluan/repos/dialog_content_analysis/0422_dataset", ['eval'])


    # from sentence_transformers import SentenceTransformer
    # texts = [
    #     "please give me your name",
    #     "please give me his name",
    #     "your jack is nice",
    #     "my name is jack",
    # ]
    # encode_model = SentenceTransformer("/data2/public/models/all-MiniLM-L6-v2")
    # res = sort_by_embedding("hello, your name is ?", texts, encode_model)
    # print(res)



    url = auto_find_depoly_urls("reward")
    url.sort()
    cprint(url)



