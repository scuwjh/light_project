import json
import os
import requests
import random
import subprocess
import re
import collections

# import tools
from . import tools
from datetime import datetime, timedelta
from pdb import set_trace as debug
from elasticsearch import Elasticsearch
from clickhouse_driver import Client
from collections import Counter, defaultdict
from rich.console import Console
from tqdm import tqdm, trange
import xml.etree.ElementTree as ET


import asyncio
# from .log_process import extract_s3_log

console = Console()

es = Elasticsearch(
    ["http://192.168.12.227:9200"], basic_auth=("shiluan", "&7t@CgnejwCzfG")
)


def fetch_all_by_order_id_from_227_es(
    order_id,
    services=["PsyAI-chat_suggest_v2", "PsyAI-mtclf", "PsyAI-reward", "PsyAI-gpt_api"],
):
    # services = ['PsyAI-reward']
    # 构建查询
    query = {
        "query": {
            "bool": {
                "must": [
                    {
                        "bool": {
                            "minimum_should_match": 1,
                            "should": [
                                {"match_phrase": {"service.name": i}} for i in services
                            ],
                        }
                    },
                    {"match_phrase": {"http.request.method": "POST"}},
                    {"term": {"labels.order_id": order_id}},
                ],
                "should": [],
                "must_not": [],
            },
        },
        "size": 1000,
    }
    # 执行查询
    # index = "apm-7.15.1-transaction-000010"
    index = "apm-*"
    result = es.search(index=index, body=query)
    print(result)
    # debug()

    # input()

    # 处理结果
    data = []
    for hit in result["hits"]["hits"]:
        name = hit["_source"]["service"]["name"]
        req = hit["_source"]["transaction"]["custom"]["request"]
        ts_ms = hit["_source"]["timestamp"]["us"] // 1000
        resp = hit["_source"]["transaction"]["custom"]["response"]
        data.append(dict(service=name, req=req, resp=resp, log_ts_ms=ts_ms))
    # debug()
    data.sort(key=lambda x: x["log_ts_ms"])
    return data


def fetch_all_by_order_id_from_s3_v2(order_id):
    cmd = [
        "/data/public/app/s3-log-cli-full",
        "-n",
        "ai",
        "-s",
        "reward-api",
        "-b",
        "eks-psy-ai-logs",
        "--order-id",
        order_id,
    ]
    try:
        result = subprocess.run(
            cmd,
            check=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            timeout=30,  # 设置超时时间（秒）
        )
    except Exception as e:
        print(f"s3 获取失败: {e}")
        return []

    try:
        data = extract_s3_log(result.stdout, order_id)
    except Exception as e:
        print(f"解析日志失败: {e}")
        return []

    return data


def fetch_all_by_order_id_from_s3(order_id):
    # 构建命令行命令
    cmd = [
        "/data/public/app/s3-log-cli-full",
        "-n",
        "ai",
        "-s",
        "reward-api",
        "-b",
        "eks-psy-ai-logs",
        "--order-id",
        order_id,
    ]
    try:
        # 执行命令并捕获输出
        result = subprocess.run(
            cmd,
            check=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            timeout=30,  # 设置超时时间（秒）
        )

        data = []
        # 解析日志文本
        for line in result.stdout.split("\n"):
            if "INFO:" in line and "(log_id:" in line:
                try:
                    # 改进正则表达式匹配
                    req_match = re.search(r"\((.*?)\)\s*-->", line)
                    resp_match = re.search(r"-->.*?\((.*?)\)", line)
                    if not req_match or not resp_match:
                        continue

                    # 优化参数解析逻辑
                    def parse_params(param_str):
                        params = {}
                        # 先处理history字段，因为它包含特殊格式
                        history_match = re.search(r"history=\[(.*?)\]", param_str)
                        if history_match:
                            history_str = history_match.group(1)
                            try:
                                parsed_history = []
                                # 使用正则表达式提取每个MessageIn结构
                                for msg in re.findall(
                                    r"MessageIn\((.*?)\)", history_str
                                ):
                                    # 使用正则表达式匹配键值对
                                    msg_params = dict(
                                        re.findall(r"(\w+)=([^,)]+)", msg)
                                    )
                                    history_item = {
                                        "ts_ms": msg_params.get("ts_ms", "").strip("'"),
                                        "from_user": msg_params.get(
                                            "from_user", "False"
                                        )
                                        .strip("'")
                                        .lower()
                                        == "true",
                                        "msg": msg_params.get("msg", "").strip("'"),
                                    }
                                    parsed_history.append(history_item)
                                params["history"] = parsed_history
                            except Exception as e:
                                print(f"解析history失败: {e}")

                        # 处理其他参数
                        # 使用正则表达式匹配键值对，但排除已处理的history部分
                        param_str_without_history = re.sub(
                            r"history=\[.*?\]", "", param_str
                        )
                        pattern = r"(\w+)=([^=]*?)(?=\s\w+=|$)"
                        matches = re.findall(pattern, param_str_without_history)

                        for key, value in matches:
                            value = value.strip("'")
                            # 处理candidate字段
                            if (
                                key == "candidate"
                                and value.startswith("[")
                                and value.endswith("]")
                            ):
                                value = [
                                    item.strip("' ") for item in value[1:-1].split(",")
                                ]
                            # 处理其他列表类型的值
                            elif value.startswith("[") and value.endswith("]"):
                                value = [
                                    item.strip("' ") for item in value[1:-1].split(",")
                                ]
                                # 类型转换
                                if key in ["ranked_score"]:
                                    value = [str(x) for x in value if x]
                                elif key in ["ranked_idx"]:
                                    value = [str(x) for x in value if x]
                            params[key] = value

                        return params

                    # 解析请求参数
                    req_dict = parse_params(req_match.group(1))

                    # 解析响应参数
                    resp_dict = parse_params(resp_match.group(1))

                    # 处理时间戳
                    timestamp_match = re.search(
                        r"(\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2})", line
                    )
                    if timestamp_match:
                        ts_ms = int(
                            datetime.strptime(
                                timestamp_match.group(1), "%Y-%m-%d %H:%M:%S"
                            ).timestamp()
                            * 1000
                        )
                    else:
                        continue

                    # 构建最终数据结构
                    data_item = {
                        "service": "PsyAI-reward",
                        "req": req_dict,
                        "resp": resp_dict,
                        "log_ts_ms": ts_ms,
                    }

                    if order_id != data_item["req"]["order_id"]:
                        continue

                    data.append(data_item)

                except Exception as e:
                    print(f"解析日志行失败: {e}")
                    continue

        return data

    except Exception as e:
        print(f"s3 获取失败: {e}")
        return []


def message_in_str_to_message_item(message_in_str):
    ts_ms_str = message_in_str.split("ts_ms=")[1].split(", from_user=")[0]
    ts_ms = int(ts_ms_str)

    from_user_str = message_in_str.split("from_user=")[1].split(", msg=")[0]
    from_user = from_user_str == "True"

    msg_text = message_in_str.split("msg=")[1].split(")")[0][1:-1]

    return {"ts_ms": ts_ms, "from_user": from_user, "msg": msg_text}


def candidates_part_to_candidates(candidates_part):
    candidates_part = candidates_part[1:-3]
    split_patterns = ["', '", '", "', "', \"", "\", '"]
    splitted_candidates_part = [candidates_part]
    for split_pattern in split_patterns:
        new_splitted_candidates_part = []
        for part in splitted_candidates_part:
            new_splitted_candidates_part.extend(part.split(split_pattern))
        splitted_candidates_part = new_splitted_candidates_part

    return splitted_candidates_part


def history_part_to_history(history_part):
    try:
        history = []
        message_in_str_list = history_part.split("MessageIn")
        for message_in_str in message_in_str_list[1:]:
            message_item = message_in_str_to_message_item(message_in_str)
            history.append(message_item)
    except Exception as e:
        return None

    return history


def get_channel_from_s3_line(line):
    try:
        channel = line.split("channel=")[1].split("order_id=")[0].strip()[1:-1]
    except Exception as e:
        return None
    return channel


def get_ranked_score_from_s3_line(line):
    try:
        ranked_score_part = (
            line.split("ranked_score=")[1].split("ranked_idx=")[0].strip()
        )
        ranked_score_part = ranked_score_part.strip()[1:-1]
        ranked_score_list = ranked_score_part.split(",")
        ranked_score_list = [score_str.strip() for score_str in ranked_score_list]
        return ranked_score_list
    except Exception as e:
        return None


def get_star_id_from_s3_line(line):
    try:
        star_id_part = line.split("star_id=")[1].split("gender=")[0].strip()
        star_id_part = star_id_part.strip()
        if "'" in star_id_part or '"' in star_id_part:
            star_id_part = star_id_part[1:-1]
        return star_id_part
    except Exception as e:
        return None


def get_ranked_idx_from_s3_line(line):
    try:
        ranked_idx_part = line.split("ranked_idx=")[1].split("model_info=")[0].strip()
        ranked_idx_part = ranked_idx_part.strip()[1:-1]
        ranked_idx_list = ranked_idx_part.split(",")
        ranked_idx_list = [idx_str.strip() for idx_str in ranked_idx_list]
        return ranked_idx_list
    except Exception as e:
        return None


def get_candidates_part_from_s3_line(line):
    try:
        candidates_part = line.split("candidate=[")[1].split("channel=")[0]
    except Exception as e:
        return None
    return candidates_part


def get_history_part_from_s3_line(line):
    try:
        history_part = line.split("history=[")[1].split("candidate=[")[0]
    except Exception as e:
        return None

    return history_part


def extract_s3_log(log_content, order_id):
    data = []
    for line in log_content.split("\n"):
        if "INFO:" not in line or "(log_id:" not in line or order_id not in line:
            continue

        history_part = get_history_part_from_s3_line(line)
        candidates_part = get_candidates_part_from_s3_line(line)
        channel = get_channel_from_s3_line(line)
        ranked_score = get_ranked_score_from_s3_line(line)
        ranked_idx = get_ranked_idx_from_s3_line(line)
        star_id = get_star_id_from_s3_line(line)

        if history_part is None or candidates_part is None or channel is None:
            continue

        history = history_part_to_history(history_part)
        candidates = candidates_part_to_candidates(candidates_part)

        data.append(
            {
                "service": "PsyAI-reward",
                "req": {
                    "history": history,
                    "candidate": candidates,
                    "channel": channel,
                    "order_id": order_id,
                    "star_id": star_id,
                },
                "resp": {"ranked_score": ranked_score, "ranked_idx": ranked_idx},
            }
        )

    return data


def fetch_all_by_order_id_from_offline_log(order_id):
    try:
        response = requests.get(
            f"http://192.168.12.225:13567/api/v1/logs/{order_id}", timeout=30
        )
        response.raise_for_status()
        # 流式处理日志内容
        log_content = response.text
        result_from_225 = parse_log_content(log_content)

        response = requests.get(
            f"http://192.168.12.226:13567/api/v1/logs/{order_id}", timeout=30
        )
        response.raise_for_status()
        # 流式处理日志内容
        log_content = response.text
        result_from_226 = parse_log_content(log_content)

        if result_from_225:
            result = result_from_225
        else:
            result = result_from_226
    except requests.exceptions.RequestException as e:
        print(f"225 离线日志获取失败: {e}")
        result = []
    except Exception as e:
        print(f"处理日志时发生错误: {e}")
        result = []

    return result


source2url = {
    "local": "http://127.0.0.1:12549/api/v0/chat_rerank/",
    "228": "http://192.168.12.228:12549/api/v0/chat_rerank/",
    "r8.1": "http://lightgogogo.com:12825/api/v0/chat_rerank/",  # 225
    "r4": "http://150.136.111.38:8021/api/v0/chat_rerank/",  # A10-02
    "v4-pvp": "http://192.168.12.226:12649/api/v0/chat_rerank/",
}


def get_extra_reward_scores(req_data, url_source="local"):
    model_info2show = {
        "gpt2_medium_finetune_dpov5_origin0.25_debug_specific_dpo_type_checkpoint-25000": "R4",
    }
    url = source2url[url_source]
    rsp = requests.post(url, json=req_data)
    text2score = {}
    if rsp.status_code == 200:
        rsp_data = rsp.json()
        print(model_info2show.get(rsp_data["model_info"], rsp_data["model_info"]))
        idx2text = {i: req_data["candidate"][i] for i in rsp_data["ranked_idx"]}
        for score, idx in zip(rsp_data["ranked_score"], rsp_data["ranked_idx"]):
            print(f"{idx2text[idx]}: {score}")
            text2score[idx2text[idx]] = score
    else:
        print(rsp.status_code, rsp.text)

    return text2score


def fetch_order_then_save(order_id):
    # order_id = 'bec33e76-4e24-4c9a-ada0-c55b38b26af0_6a8bfb1e-dbd1-4916-8c91-8d1630711038_1751499971191'
    # order_id = '3ad98ce8-ba46-4a85-8a3b-d5c4319c393d_99f55fe5-739f-41a3-863c-4a739a0c3847_1751490802798'i

    order_datas = fetch_all_by_order_id(order_id, services=["PsyAI-reward"])
    # debug()
    # data = utils.fetch_all_by_order_id(order_id)
    # debug()
    # print(data)
    # tools.save_jsonl(data, './online_reward_data_1,jsonl')

    # order_datas = tools.read_jsonl('./online_reward_data_1.jsonl')
    print(f"total reward check point: {len(order_datas)}")
    result_list = []
    _result_item = {
        "order_id": order_datas[0]["req"]["order_id"],
        "channel": order_datas[0]["req"]["channel"],
        "model_info": order_datas[0]["resp"]["model_info"],
        "conv": order_datas[-1]["req"]["history"],
        "msg_idx2text2reward_score": {},
        # "msg_idx2text2reward_score_extra": {}
    }
    msg_idx2text2reward_score = {}
    # msg_idx2text2reward_score_extra = {}
    # msg_idx2text2reward_score_dev_1 = {}

    for data in order_datas:
        user_name = data["req"]["user_name"]
        history = [
            {"from_user": m["from_user"], "msg": m["msg"]}
            for m in data["req"]["history"]
        ]
        candidate = data["req"]["candidate"]
        msg_idx = len(history)

        req_data = {
            "user_name": data["req"]["user_name"],
            "user_id": data["req"]["user_id"],
            "history": history,
            "candidate": candidate,
        }

        reward_model = data["resp"]["model_info"]
        url_source = "local"

        reward_model2url_source = {
            "R8.1": "r4",
            "R4": "r8.1",
        }

        # if reward_model in reward_model2url_source:
        #    url_source = reward_model2url_source.get(reward_model, 'r8.1')
        # url_source = reward_model2url_source.get(reward_model, 'r8.1')

        # if reward_model == 'R8.1':
        #    url_source = 'r4'
        # elif reward_model == 'R4':
        #    url_source = 'r8.1'

        # import pdb;pdb.set_trace()
        text2score = get_text2score(candidate, data["resp"])
        msg_idx2text2reward_score[msg_idx] = text2score

        # text2score_extra = get_extra_reward_scores(req_data, url_source=url_source)
        # msg_idx2text2reward_score_extra[msg_idx] = text2score_extra

        # text2score_dev_1 = get_extra_reward_scores(req_data, url_source='v4-pvp')
        # msg_idx2text2reward_score_dev_1[msg_idx] = text2score_dev_1

        # debug()
        # print()

        # 拿到请求数据
    result_list = [
        {
            "order_id": order_datas[0]["req"]["order_id"],
            "channel": order_datas[0]["req"]["channel"],
            "model_info": order_datas[0]["resp"]["model_info"],
            "conv": order_datas[-1]["req"]["history"],
            "msg_idx2text2reward_score": msg_idx2text2reward_score,
            # "msg_idx2text2reward_score_extra": msg_idx2text2reward_score_extra,
            # "msg_idx2text2reward_score_dev_1": msg_idx2text2reward_score_dev_1
        }
    ]
    tools.add_jsonl(
        result_list, "./online_reward_datas/orders_reward_scores_with_dev.jsonl"
    )
    return result_list[0]


def fetch_order_target_msg_idx(order_id):
    # order_id = '3ad98ce8-ba46-4a85-8a3b-d5c4319c393d_99f55fe5-739f-41a3-863c-4a739a0c3847_1751490802798'i

    order_datas = fetch_all_by_order_id(order_id, services=["PsyAI-reward"])
    # debug()
    # data = utils.fetch_all_by_order_id(order_id)
    # debug()
    # print(data)
    # tools.save_jsonl(data, './online_reward_data_1,jsonl')

    # order_datas = tools.read_jsonl('./online_reward_data_1.jsonl')
    print(f"total reward check point: {len(order_datas)}")
    result_list = []
    _result_item = {
        "order_id": order_datas[0]["req"]["order_id"],
        "channel": order_datas[0]["req"]["channel"],
        "model_info": order_datas[0]["resp"]["model_info"],
        "conv": order_datas[-1]["req"]["history"],
        "msg_idx2text2reward_score": {},
        # "msg_idx2text2reward_score_extra": {}
    }
    msg_idx2text2reward_score = {}
    # msg_idx2text2reward_score_extra = {}
    # msg_idx2text2reward_score_dev_1 = {}

    for data in order_datas:
        user_name = data["req"]["user_name"]
        history = [
            {"from_user": m["from_user"], "msg": m["msg"]}
            for m in data["req"]["history"]
        ]
        candidate = data["req"]["candidate"]
        msg_idx = len(history)

        req_data = {
            "user_name": data["req"]["user_name"],
            "user_id": data["req"]["user_id"],
            "history": history,
            "candidate": candidate,
        }

        reward_model = data["resp"]["model_info"]
        url_source = "local"

        reward_model2url_source = {
            "R8.1": "r4",
            "R4": "r8.1",
        }

        # if reward_model in reward_model2url_source:
        #    url_source = reward_model2url_source.get(reward_model, 'r8.1')
        # url_source = reward_model2url_source.get(reward_model, 'r8.1')

        # if reward_model == 'R8.1':
        #    url_source = 'r4'
        # elif reward_model == 'R4':
        #    url_source = 'r8.1'

        # import pdb;pdb.set_trace()
        text2score = get_text2score(candidate, data["resp"])
        msg_idx2text2reward_score[msg_idx] = text2score

        # text2score_extra = get_extra_reward_scores(req_data, url_source=url_source)
        # msg_idx2text2reward_score_extra[msg_idx] = text2score_extra

        # text2score_dev_1 = get_extra_reward_scores(req_data, url_source='v4-pvp')
        # msg_idx2text2reward_score_dev_1[msg_idx] = text2score_dev_1

        # debug()
        # print()

        # 拿到请求数据
    result_list = [
        {
            "order_id": order_datas[0]["req"]["order_id"],
            "channel": order_datas[0]["req"]["channel"],
            "model_info": order_datas[0]["resp"]["model_info"],
            "conv": order_datas[-1]["req"]["history"],
            "msg_idx2text2reward_score": msg_idx2text2reward_score,
            # "msg_idx2text2reward_score_extra": msg_idx2text2reward_score_extra,
            # "msg_idx2text2reward_score_dev_1": msg_idx2text2reward_score_dev_1
        }
    ]
    tools.add_jsonl(
        result_list, "./online_reward_datas/orders_reward_scores_with_dev.jsonl"
    )
    return result_list[0]


def fetch_all_by_order_id(
    order_id,
    services=["PsyAI-chat_suggest_v2", "PsyAI-mtclf", "PsyAI-reward", "PsyAI-gpt_api"],
    sources=["227_es", "s3", "offline_log"],
):
    data = []
    print(f"services: {services}")
    # import pdb;pdb.set_trace()
    if "227_es" in sources:
        data.extend(fetch_all_by_order_id_from_227_es(order_id, services))

    if len(data) == 0 and "s3" in sources:
        # data.extend(fetch_all_by_order_id_from_s3(order_id))
        data.extend(fetch_all_by_order_id_from_s3_v2(order_id))
    else:
        print("found from es")
        return data

    if len(data) == 0 and "offline_log" in sources:
        data.extend(fetch_all_by_order_id_from_offline_log(order_id))
    else:
        print("found from s3")

    return data


def get_text2score(candidates, resp_data):
    text2score = {}

    for idx, candidates_idx in enumerate(resp_data["ranked_idx"]):
        candidates_idx = int(candidates_idx)
        text2score[candidates[candidates_idx]] = resp_data["ranked_score"][idx]

    return text2score


#
def fetch_online_order_logs_then_save(
    order_ids, save_file, services=["PsyAI-reward"], sources=["227_es"]
):
    # order_id = '3ad98ce8-ba46-4a85-8a3b-d5c4319c393d_99f55fe5-739f-41a3-863c-4a739a0c3847_1751490802798'ee'e'e'e
    result_list = []
    for order_id in order_ids:
        order_datas = fetch_all_by_order_id_from_227_mongo(order_id)
        if not order_datas["data"]:
            print(f"not found order_id: {order_id}")
            continue
        result_list.append(order_datas["data"])

    # debug()
    print(f"log_data len before filter: {len(result_list)}")
    filtered_result_list = []

    for order_log_list in tqdm(result_list):
        try:
            # Filter out 'message_loop' entries from each order's log list
            filtered_logs = [
                log for log in order_log_list if log["channel"] != "message_loop"
            ]
            if filtered_logs:  # Only add if there are logs left after filtering
                filtered_result_list.append(filtered_logs)
        except Exception as e:
            print(f"Error processing order log: {e}")
            import traceback

            traceback.print_exc()

    print(f"log_data len after filter: {len(filtered_result_list)}")
    tools.save_jsonl(filtered_result_list, save_file)
    print(f"Saved {len(filtered_result_list)} order logs to {save_file}")
    return filtered_result_list
    # debug()


api_url_227 = "http://192.168.12.227:3000/data"


def fetch_all_by_order_id_from_227_mongo(order_id: str):
    """
    Fetches data associated with a given order_id from a MongoDB instance accessible via a REST API.

    Args:
        order_id (str): The unique identifier for the order to fetch data for.

    Returns:
        dict: The JSON response from the API if successful.
        None: If an error occurs during the request.
    """
    try:
        url = f"{api_url_227}?order_id={order_id}"
        response = requests.get(url)
        response.raise_for_status()
        # debug()
        return response.json()

    except requests.exceptions.RequestException as e:
        print(f"Error fetching data for order_id {order_id}: {str(e)}")
        return None


def get_order_sorted_candidates_info_by_order_id(order_id: str):
    order_datas = fetch_all_by_order_id_from_227_mongo(order_id)
    if not order_datas["data"]:
        print(f"not found order_id: {order_id}")
        return None
    order_datas = [
        d
        for d in order_datas["data"]
        if d["channel"] != "message_loop" and d["service"] == "reward_api"
    ]

    msg_idx2candidate_info = {}
    for d in order_datas:
        msg_idx = len(d["request"]["history"])
        candidates = d["request"]["candidate"]
        ranked_idx = d["response"]["ranked_idx"]
        ranked_score = d["response"]["ranked_score"]

        candidates_sorted = get_sorted_candidates_by_reward_score(
            candidates, ranked_idx
        )
        msg_idx2candidate_info[msg_idx] = {
            "candidates": candidates_sorted,
            "ranked_score": ranked_score,
            "model_info": d["response"]["model_info"],
        }
    return msg_idx2candidate_info


def get_sorted_candidates_by_reward_score(candidate, ranked_idx):
    candidate_sorted = [candidate[i] for i in ranked_idx]
    return candidate_sorted


# def get_sorted_candidates_by_reward_score_with_score(candidate, ranked_idx, ranked_scores):
#     candidate_sorted = [candidate[i] for i in ranked_idx]
#     candidate_sorted_with_score = [ {'text': t, 'score': ranked_scores[i]} for i, t in enumerate(candidate_sorted)]
#     return candidate_sorted_with_score


# 除了基础的 candidates，还要获取 es 相关的打点信息，比如 predict模型的输出
def get_es_candidates_info_by_order_id(order_id: str):
    order_datas = fetch_all_by_order_id_from_227_mongo(order_id)
    if not order_datas["data"]:
        print(f"not found order_id: {order_id}")
        return None

    predict_datas = [
        d
        for d in order_datas["data"]
        if d["channel"] != "message_loop" and d["service"] == "es_chat_api"
    ]
    order_datas = [
        d
        for d in order_datas["data"]
        if d["channel"] != "message_loop" and d["service"] == "reward_api"
    ]
    # import pdb;pdb.set_trace()
    msg_idx2predict_info = {}
    for d in predict_datas:
        msg_idx = len(d["request"]["msgs"])
        now_predict = d["response"].get("now_predict", {})
        if not now_predict:
            continue
        next_predicts = d["response"].get("next_predicts", [])
        all_predicts = d["response"].get("all_predicts", [])
        _model_info = d["response"].get("model_info", {})
        route2model_info = {
            "/root/models/psy-l3.1-8b.es.dpo.b.1.v2.ft.0904.e1": "r102",
        }
        model_info = route2model_info.get(_model_info, _model_info)
        msg_idx2predict_info[msg_idx] = {
            "now_predict": now_predict,
            "next_predict": next_predicts,
            "all_predict": all_predicts,
            "model_info": model_info,
        }

    msg_idx2candidate_info = {}
    for d in order_datas:
        msg_idx = len(d["request"]["history"])
        candidates = d["request"]["candidate"]
        ranked_idx = d["response"]["ranked_idx"]
        ranked_score = d["response"]["ranked_score"]
        # import pdb;pdb.set_trace()
        candidates_sorted = get_sorted_candidates_by_reward_score(
            candidates, ranked_idx
        )
        msg_idx2candidate_info[msg_idx] = {
            "candidates": candidates_sorted,
            "ranked_score": ranked_score,
            "model_info": d["response"]["model_info"],
        }
    return msg_idx2candidate_info, msg_idx2predict_info


def gen_result_by_llm(models, prompt, temperature=0.7):
    async def process_data(models, prompt, temperature):
        try:
            # 并行跑每个 model 的两个 prompt（to_do 和 have_done），把阻塞调用放到线程里
            async def run_one(model, prompt, temperature):
                if model == "qwen/qwen3-30b-a3b-instruct-2507":
                    thinking = ""
                    resp = await asyncio.to_thread(
                        request_by_model_name,
                        prompt,
                        model=model,
                        temperature=temperature,
                    )
                else:
                    resp, thinking = await asyncio.to_thread(
                        request_by_model_name,
                        prompt,
                        model=model,
                        temperature=temperature,
                    )
                # import pdb;pdb.set_trace()
                return {"model": model, "result": resp, "thinking": thinking}

            tasks = []
            for model in models:
                tasks.append(run_one(model, prompt, temperature))
                # tasks.append(run_one(model, prompt_to_do_version, 'to_do'))
                # tasks.append(run_one(model, prompt_have_done_version, 'have_done'))

            _results = await asyncio.gather(*tasks, return_exceptions=False)

            # new_data = dict(data)
            # new_data['results'] = results
            # count['success'] += 1
            return _results

        except Exception as e:
            print(f"Error processing data: {e}")
            # import pdb;pdb.set_trace()
            return None

    results = asyncio.run(process_data(models, prompt, temperature))
    return results


def build_xml_data(stand_msc, bot_prefix="Advisor", user_prefix="User", add_index=True):
    conversation = ET.Element("conversation")
    for idx, msc in enumerate(stand_msc, start=1):
        role, content = (
            bot_prefix if not msc["from_user"] else "User",
            msc["text"].replace("\n", " "),
        )
        attrs = {"role": role}
        if add_index:
            attrs["index"] = str(idx)
        message = ET.SubElement(conversation, "message", **attrs)
        message.text = content

    xml_string = ET.tostring(conversation, encoding="unicode")
    xml_string = xml_string.replace("><", ">\n<")
    if xml_string.startswith("<?xml"):
        xml_string = xml_string.split(">", 1)[1]
    return xml_string


def build_reply_xml(texts):
    """
    <reference_reply>
    <message role="Advisor">{texts}</message>
    ...
    </reference_reply>
    """
    xml_lines = []
    xml_lines.append("<reference_reply>")
    for text in texts:
        xml_lines.append(f'<message role="Advisor">{text}</message>')
    xml_lines.append("</reference_reply>")
    return "\n".join(xml_lines)
