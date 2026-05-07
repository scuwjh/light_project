import os
import time
import logging

import requests
import jwt # pyjwt
from rich.console import Console
import backoff
import httpx
from typing import Optional

cprint = Console().print

# 全局变量
HOST_DEV = "https://api-star-utils-dev.healux-advisor.com"
HOST_PROD = "https://api-star-utils-prod.healux-advisor.com"
HOST = HOST_DEV  # 可以根据需要切换到生产环境

def gen_token():

    ts_ms = int(time.time() * 1000)
    key = "562a7c90079d14577837f863dd6fa5c7"
    token_dict = {
        "user_id": 'shiluan_user_id',
        "name": 'shiluan',
        "timestamp": ts_ms,
    }

    token = jwt.encode(token_dict, key)
    return token

def to_milliseconds(timestamp):
    ts = int(timestamp)
    if len(str(ts)) == 10:  # 秒级时间戳
        return ts * 1000
    elif len(str(ts)) == 13:  # 毫秒级时间戳
        return ts
    elif len(str(ts)) == 16:  # 微秒级时间戳
        return ts // 1000
    elif len(str(ts)) == 19:  # 纳秒级时间戳
        return ts // 1000000
    else:
        raise ValueError("无法识别的时间戳格式")

# 根据order_id拿订单xmpp消息和订单结束后5分钟内的私信
def get_order_message_and_easy(order_id, use_proxy=False, filter_bot_msg=False, return_msc_dict=False):

    headers = {
        'Content-Type': 'application/json',
        "X-Token": gen_token(),
    }
    
    params = {
        'order_id': order_id,
        'filter_bot_msg': filter_bot_msg, # 过滤智能私信的消息
    }
    
    url = 'https://api-star-utils-dev.healux-advisor.com/message/order/easy/list/'
    res = requests.get(url, params=params, headers=headers)

    all_msgs = res.json()['data']
    order_msgs = []
    easy_msgs = []
    msc_dict = []
    for i in all_msgs:
        assert i['identity'] in ['star', 'user'], "identity appear monster"
        target_list = order_msgs if not i['is_easy'] else easy_msgs
        is_user = True if i['identity'] == 'user' else False
        target_list.append([is_user, i['text'], to_milliseconds(i['timestamp'])])

        msc_dict.append(dict(
            from_user=is_user,
            text=i['text'],
            ts_ms=to_milliseconds(i['timestamp']),
            role='AI-Easy' if i['is_easy_suggest'] else '',
        ))
    return order_msgs, easy_msgs

# 只拉订单消息
def get_order_msc_dict(order_id, v2=True):
    headers = {
        'Content-Type': 'application/json',
        "X-Token": gen_token(),
    }
    
    params = {
        'order_id': order_id,
        'filter_bot_msg': False, # 过滤智能私信的消息
    }
    # export https_proxy=http://192.168.201.30:7890 http_proxy=http://192.168.201.30:7890 all_proxy=socks5://192.168.201.30:7890
    
    url = 'https://api-star-utils-dev.healux-advisor.com/message/order/easy/list/v2/'
    try:
        res = requests.get(url, params=params, headers=headers)
    except Exception:
        logging.exception(Exception)
        return []

    all_msgs = res.json()['data']
    msc_dict = []
    for i in all_msgs:
        if v2 and (i['cmd_action_type'] in ('24', '27') or i['message_type'] == '5'):
            continue
        assert i['identity'] in ['star', 'user'], "identity appear monster"
        is_user = True if i['identity'] == 'user' else False

        msc_dict.append(dict(
            from_user=is_user,
            text=i['text'],
            ts_ms=to_milliseconds(i['timestamp']),
            is_easy=i['is_easy'],
            role=i['bot_msg_source'] if i['is_easy_suggest'] else '',
            chat_marker=i.get("chat_marker", -1),
            message_id=i.get("messageId", ""),
        ))
    return msc_dict


zendiac_headers = {
    'accept': 'application/json, text/plain, */*',
    'accept-language': 'zh-CN,zh;q=0.9',
    'origin': 'https://inweb.light-do.com',
    'priority': 'u=1, i',
    'referer': 'https://inweb.light-do.com/',
    'sec-ch-ua': '"Google Chrome";v="131", "Chromium";v="131", "Not_A Brand";v="24"',
    'sec-ch-ua-mobile': '?0',
    'sec-ch-ua-platform': '"macOS"',
    'sec-fetch-dest': 'empty',
    'sec-fetch-mode': 'cors',
    'sec-fetch-site': 'same-site',
    'user-agent': 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36',
    'user-info': 'answer-planet_web_v1.0',
    'x-signature': '9f140746944f750fbbbe0e3078cd2538',
    'x-timestamp': '1733900778353',
    # 'x-token': 'eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJ1c2VySWQiOiJjYWU5NTJjNC1lYzFmLTQ4ZWEtOTRhNy1jMzk3ODkwMDYyYjUiLCJpZGVudGlmeSI6InVzZXIiLCJwcm9kdWN0IjoiYW5zd2VyLXBsYW5ldCIsInNhbHQiOjE3MzM5MDA3NTU3MDQsImlhdCI6MTczMzkwMDc1NX0.7haAJWVAjV1LgLd3SUzl73rQq97PbjyuQBMfcETIh4Y',
    # 'x-token': 'eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJ1c2VySWQiOiJjYWU5NTJjNC1lYzFmLTQ4ZWEtOTRhNy1jMzk3ODkwMDYyYjUiLCJpZGVudGlmeSI6InVzZXIiLCJwcm9kdWN0IjoiYW5zd2VyLXBsYW5ldCIsInNhbHQiOjE3MzcwMTc5NjMwOTcsImlhdCI6MTczNzAxNzk2M30.7uqFToNzTGhGjbtIXMeB9QCTXIShqQZ09cNxPdXf2Zs',
}

default_x_token = "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJ1c2VySWQiOiJjYWU5NTJjNC1lYzFmLTQ4ZWEtOTRhNy1jMzk3ODkwMDYyYjUiLCJpZGVudGlmeSI6InVzZXIiLCJwcm9kdWN0IjoiYW5zd2VyLXBsYW5ldCIsInNhbHQiOjE3NDEyNDYwNzg3NTAsImlhdCI6MTc0MTI0NjA3OH0.rw8s5tDhe84rPfquf3PPynLashe6ZUwV6M4g0ZslOVI"
def get_zendiac_msg_dict(order_id, xtoken=default_x_token):

    params = (
        ('orderId', order_id),
    )
    user_id, star_id, _ = order_id.split("_")
    res = []
    done_message_id = set()
    url = "https://api-padmin-test.light-do.com/v2/admin/xmpp/chat/messages"
    zendiac_headers['x-token'] = xtoken
    try:
        response = requests.get(url, headers=zendiac_headers, params=params)
        if response.status_code != 200:
            logging.error(f"get zendiac msg dict failed, status code: {response.status_code}, response: {response.text}")
        raw_res = response.json()
        for item in raw_res['data']['rows']:
            msg_id = item['message']['messageId']
            if msg_id in done_message_id:
                continue
            done_message_id.add(msg_id)
            res.append(dict(
                from_user = item['message']['senderId'] == user_id,
                text = item['message']['text'],
                ts_ms = to_milliseconds(item['message']['timestamp']),
                is_easy = False,
            ))
    except Exception:
        logging.exception(Exception)

    res.sort(key=lambda x:x['ts_ms'])
    return res

def parse_msc_from_txt(txt_path):
    from tools import save2json
    user_id = input("请输入user_id: ")
    import json
    raw_res = json.load(open(txt_path))
    done_message_id = set()
    res = []
    for item in raw_res['data']:
        msg_id = item['txt']['messageId']
        if msg_id in done_message_id:
            continue
        done_message_id.add(msg_id)
        res.append(dict(
            from_user = item['txt']['senderId'] == user_id,
            text = item['txt']['text'],
            ts_ms = to_milliseconds(item['txt']['timestamp']),
            is_easy = False,
        ))
    cprint(res)
    save2json(res, "/tmp/tt.json")


def _fetch_zendiac_aibot_msg_rate(order_ids):
    url = "https://api.zendiacastro.com/v2/xmpp/rate/record/"
    data = {
        "orderIds": order_ids
    }
    headers = {
        "x-debug": "true",
        "accept": "application/json",
        "content-type": "application/json",
    }
    res = requests.post(url, json=data, headers=headers)
    return res.json()['data']
    
def get_message_content_list(
    user_id: str,
    star_id: str,
    size: int = 30,
    cursor: Optional[str] = None,
    end_timestamp: Optional[int] = None,
    filter_bot_msg: Optional[bool] = None,
    x_token: str = "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJ0aW1lc3RhbXAiOjE3NjIyMjY1NjcwNDEsInVzZXJfaWQiOiI0ODY0OTM3Zi1hNjg4LTQ5ZjgtOGUzMy0xYzQ2MWQ1YzU1MTcifQ.XBJkw2--EuSlXWee-_Bt90a9X52Rb9e9xLdHN2yaHT0"
) -> dict:
    """
    获取消息内容列表接口封装
    :param user_id: 用户ID（必填）
    :param star_id: Star ID（必填）
    :param size: 分页大小（默认30，需>=0）
    :param cursor: 游标（可选，用于分页，需>=0）
    :param end_timestamp: 结束时间戳（可选，需>=0）
    :param filter_bot_msg: 是否过滤机器人消息（可选布尔值）
    :param x_token: 请求头中的X-Token（需替换为有效token）
    :return: 接口返回的JSON响应（字典格式）
    """
    base_url = "https://api-star-utils-dev.healux-advisor.com/message/content/list"
    params = {
        "user_id": user_id,
        "star_id": star_id,
        "size": size
    }
    if cursor is not None:
        params["cursor"] = cursor
    if end_timestamp is not None:
        params["end_timestamp"] = end_timestamp
    if filter_bot_msg is not None:
        params["filter_bot_msg"] = filter_bot_msg
    headers = {
        "Content-Type": "application/json",
        "X-Token": x_token
    }
    msgs = []
    try:
        response = requests.get(base_url, params=params, headers=headers)
        response.raise_for_status()
        resp = response.json()
        for item in resp['data']:
            msgs.append(dict(
                from_user=item['senderId'] == user_id,
                text=item['text'],
                ts_ms=to_milliseconds(item['timestamp']),
                is_easy=item['easyMsg'],
            ))
    except Exception as e:
        logging.exception(e)
    return msgs

if __name__ == "__main__":
    aibot_order_ids = ['032b9ee0-1781-47f5-a96d-af14073488cc_419a2483-03d7-4ba1-8760-a20126f2e18d_1749868930994']
    # aibot_order_ids = ['484b083d-dfab-4fb1-a62f-bb3416cae6f8_7aec076e-7ae9-41be-8242-d2c064d74d73_1750121594551'] 
    _fetch_zendiac_aibot_msg_rate(aibot_order_ids)

