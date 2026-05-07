import re
import pdb
import logging
import requests
import datetime
from typing import List
import collections
from copy import deepcopy
import random

from tqdm import tqdm, trange

from clickhouse_driver import Client
import xml.etree.ElementTree as ET


def convert_fold_msc(msc, only_user=True, min_threshold=4):
    # min_threshold: 一句话最少多少个词
    new_mscs = []
    while len(msc):
        if len(msc) == 1:
            new_mscs.append(msc.pop(0))
        else:
            if len(msc[0][1].split(" ")) < min_threshold and msc[1][0] == msc[0][0]:
                msc[0][1] += ", " + msc[1][1]
                msc.pop(1)
            else:
                new_mscs.append(msc.pop(0))
    return new_mscs


def build_xml_data(stand_msc, bot_prefix="Advisor", user_prefix="User"):

    conversation = ET.Element("conversation")
    for idx, msc in enumerate(stand_msc, start=1):
        role, content = bot_prefix if not msc[0] else "User", msc[1]
        message = ET.SubElement(conversation, "message", index=str(idx), role=role)
        content_elem = ET.SubElement(message, "content")
        content_elem.text = content
    return ET.tostring(conversation, encoding='unicode')


def build_msc_prompt_by_msc_dict(msc_dict):
    msc_prompt = ""
    for idx, msc in enumerate(msc_dict, start=1):
        role = "User" if msc['from_user'] else "Advisor"
        text = msc['text'].replace('\n', ' ')
        msc_prompt += f"{role}: {text}\n"
    return msc_prompt

def build_xml_prompt_by_msc_dict(msc_dict, bot_prefix="Advisor", user_prefix="User", only_order=False, idx_begin=1, only_msg=False):

    conversation = ET.Element("conversation")
    for idx, msc in enumerate(msc_dict, start=idx_begin):
        role, content, is_easy = bot_prefix if not msc['from_user'] else "User", msc['text'], msc.get('is_easy', False)
        content = content.replace("\n", " ")
        if only_order and is_easy:
            break
        if only_msg:
            message = ET.SubElement(conversation, "message", role=role)
        elif only_order:
            message = ET.SubElement(conversation, "message", index=str(idx), role=role)
        else:
            message = ET.SubElement(conversation, "message", index=str(idx), role=role, is_easy=str(is_easy))
        message.text = content
    val = ET.tostring(conversation, encoding='unicode')
    val = val.replace("<message", "\n<message")
    val = val.replace("</conversation>", "\n</conversation>")
    return val.strip()

def parse_msc_from_xml_prompt(xml_prompt):
    order_msc, easy_msc = [], []

    root = ET.fromstring(xml_prompt)
    for message in root.findall('message'):
        role = True if message.get('role') == "User" else False
        is_easy = message.get('is_easy') == "True"
        content = message.text.strip()

        if is_easy:
            easy_msc.append([role, content, 0])
        else:
            order_msc.append([role, content, 0])

    return order_msc, easy_msc

def format_timedelta(delta):
    formatted_time = ""
    if delta.days > 0:
        formatted_time += str(delta.days) + " days, "
    if delta.seconds // 3600 > 0:
        formatted_time += str(delta.seconds // 3600) + " hours, "
    if delta.seconds // 60 > 0:
        formatted_time += str((delta.seconds // 60) % 60) + " minutes"

    if (
        delta.days == 0
        and delta.seconds // 3600 == 0
        and (delta.seconds // 60) % 60 == 0
    ):
        if formatted_time:
            formatted_time += ", "
        formatted_time += str(delta.seconds) + " seconds"
    return formatted_time


def format_duration(duration_ms):
    delta = datetime.timedelta(milliseconds=duration_ms)
    return format_timedelta(delta)

def build_msc_with_time_pass(msc_dict, passed_ts_ms=None, full_begin=True):
    prev = None
    prompt = []
    # if full_begin:
    #     prompt.append("System: conversation start")
    # else:
    #     prompt.append("System: conversation continue")
    for i in msc_dict:
        role = "Advisor: " if not i['from_user'] else "User: "
        if prev and i['ts_ms'] - prev['ts_ms'] > 30*1000:
            prompt.append(f"System: passed {format_duration(i['ts_ms'] - prev['ts_ms'])}")
        prompt.append(role + i['text'].replace("\n", " "))
        prev = i
    if passed_ts_ms and prev and passed_ts_ms > 30*1000:
        passed_tips = format_duration(passed_ts_ms)
        if passed_tips:
            prompt.append(f"System: passed {passed_tips}")
    return "\n".join(prompt)

def build_msc_by_role(role_dict):
    """
    根据 role 来构建prompt, 方便加入system 这一role信号特征
    """
    prompt = ""
    for i in role_dict:
        text = i['text'].replace("\n", " ")
        prompt += f"{i['role']}: {text}\n"
    return prompt.strip()

def build_msc_with_time_pass_and_begin(msc_dict, passed_ts_ms=None, full_begin=True):
    prev = None
    prompt = []
    full_begin = False if len(msc_dict) > 23 else True
    if full_begin:
        prompt.append("System: conversation start")
    else:
        prompt.append("System: conversation continue\n...")

    for i in msc_dict[-23:]:
        role = "Advisor: " if not i['from_user'] else "User: "
        prompt.append(role + i['text'].replace("\n", " "))
        if prev and i['ts_ms'] - prev['ts_ms'] > 30*1000:
            prompt.append(f"System: passed {format_duration(i['ts_ms'] - prev['ts_ms'])}")
        prev = i
    if passed_ts_ms and prev and passed_ts_ms > 30*1000:
        passed_tips = format_duration(passed_ts_ms)
        if passed_tips:
            prompt.append(f"System: passed {passed_tips}")
    return "\n".join(prompt)

def build_msc_prompt(
    msc,
    msc_type="list",  # list, dict
    add_time=False,
    msg_key="msg",
    add_index=False,
    remove_newline=True,
    user_prefix="User: ",
    bot_prefix="Advisor: ",
    add_time_pass=False,  # <passed 39 seconds>
    duration_ms=None,
):
    msc = deepcopy(msc)
    def check_time_attr():
        msc_item = msc[0]
        if msc_type == "list" and len(msc_item) == 3 and isinstance(msc_item[-1], int):
            return True
        elif msc_type == "dict" and "ts_ms" in msc_item.keys():
            return True
        else:
            logging.error("check time_str fail. msc_item: %s", msc_item[0])
            return False

    # list or dict
    msc_prompt = ""
    for idx, msg in enumerate(msc):
        if idx > 0 and add_time_pass and check_time_attr():
            if msc_type == "list":
                time_diff = msc[idx][-1] - msc[idx - 1][-1]
            elif msc_type == "dict":
                time_diff = msc[idx]["ts_ms"] - msc[idx - 1]["ts_ms"]
            else:
                raise ValueError("not support msc_type")
            if time_diff > 30*1000:
                 duration = "<passed {}>".format(format_duration(time_diff))
                 msc_prompt += duration + "\n"

        if msc_type == "list":
            if remove_newline:
                msg[1] = msg[1].replace("\n", " ")

            prefix = user_prefix if msg[0] else bot_prefix
            if add_index:
                prefix = f"{idx} " + prefix
            msc_prompt += prefix + msg[1] + "\n"
        elif msc_type == "dict":
            if remove_newline:
                msg[msg_key] = msg[msg_key].replace("\n", " ")
            prefix = user_prefix if msg["from_user"] else bot_prefix
            if add_index:
                prefix = f"{idx} " + prefix
            msc_prompt += prefix + msg[msg_key] + "\n"
        else:
            raise ValueError("not support msc_type")

    return msc_prompt


def format_ts_ms(ts_ms):
    import datetime

    dt_object = datetime.datetime.fromtimestamp(ts_ms / 1e6)
    format_str = dt_object.strftime("%H:%M:%S")
    return format_str

def batch_translate_with_size(msgs, from_lang='en', target='zh', batch_size=100):
    all_text = []
    for i in trange(0, len(msgs), batch_size):
        batch_text = msgs[i:i+batch_size]
        all_text.extend(batch_translate(batch_text, from_lang, target))
    return all_text
        

def batch_translate(msgs, from_lang='en', target='zh'):
    headers = {
        "Accept": "*/*",
        "Referer": "http://192.168.12.226:2345/",
        "X-Requested-With": "XMLHttpRequest",
        "User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/115.0.0.0 Safari/537.36",
        "Content-Type": "application/json",
        "Authorization": "shiluan"
    }
    if not isinstance(msgs, list):
        msgs = [msgs]

    data = {
        "from": from_lang,
        "to": target,
        "texts": msgs,
    }
    try:
        response = requests.post(
            "http://192.168.12.224:8989/translate/batch",
            headers=headers,
            json=data,
            verify=False,
        )
        res = response.json()
        return res['results']

    except Exception as e:
        return ["" for _ in range(len(msgs))]


def translate(msg, target="zh"):
    headers = {
        "Accept": "*/*",
        "Referer": "http://192.168.12.226:2345/",
        "X-Requested-With": "XMLHttpRequest",
        "User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/115.0.0.0 Safari/537.36",
        "Content-Type": "application/json",
    }
    data = {
        "translate_type": target,
        "content": msg,
    }
    try:
        response = requests.post(
            "http://192.168.12.224:2345/translate/",
            headers=headers,
            json=data,
            verify=False,
        )
        res = response.json()
        res = res["translation"]
        return res
    except Exception as e:
        logging.error("translate error, text: ", response.text)
        return None


def query_order_ids_by_pair_id(star_id, user_id):
    client = Client(host="192.168.12.223", port=9000)
    client.execute("use psychic;")
    result = client.execute(
        "select order_id from orders where star_id='{}' and user_id='{}' ".format(
            star_id, user_id
        )
    )
    return [i[0] for i in result]


def query_order_ids_by_star_id(star_id):
    client = Client(host="192.168.12.223", port=9000)
    client.execute("use psychic;")
    result = client.execute(
        "select order_id from orders where star_id='{}' ".format(star_id)
    )
    return [i[0] for i in result]


def query_star_first_order_ids(star_id):
    client = Client(host="192.168.12.223", port=9000)
    client.execute("use psychic;")
    result = client.execute(
        "SELECT order_id, user_id, star_id, create_time AS first_order_create_time FROM orders WHERE (star_id, create_time) IN (SELECT star_id, MIN(create_time) AS first_order_create_time FROM orders WHERE star_id = '{}' GROUP BY user_id, star_id)".format(
            star_id
        )
    )
    return [i[0] for i in result]


def query_all_order_ids_between_user_and_star(user_id, star_id):
    client = Client(host="192.168.12.223", port=9000)
    client.execute("use psychic;")
    result = client.execute(
        "SELECT order_id FROM orders WHERE user_id = '{}' AND star_id = '{}'".format(
            user_id, star_id
        )
    )
    return [row[0] for row in result]


def export_order_msc_by_pair_id(star_id, user_id):
    res = []
    order_ids = query_all_order_ids_between_user_and_star(
        user_id=user_id, star_id=star_id
    )
    print("order ids lenghts: ", len(order_ids))
    for order_id in tqdm(order_ids):
        mscs = export_xmpp_msg_by_order_ids([order_id])
        res.append(dict(order_id=order_id, msc=mscs))
    return res


def conversation_stage_detect(msc):
    url = "http://192.168.12.226:16543/api/v0/conversation_stage/detect"
    data = {"history": [
        {"from_user": i[0], "msg": i[1], "ts_ms": 0} for i in msc]}
    res = requests.post(url, json=data)
    return res.json()["labels"]


async def sort_chat_suggest_by_reward(stand_msc, candidates: List[str]) -> List[str]:

    from httpx import AsyncClient
    url = "http://lightgogogo.com:12825/api/v0/chat_rerank/"
    history = [
        dict(
            from_user=i[0],
            msg=i[1],
        ) for i in stand_msc
    ]

    async with AsyncClient() as client:
        response = await client.post(url, json=dict(history=history, candidate=candidates, user_id='shiluan-test'))

        if response.status_code == 200:
            result = response.json()
        else:
            error_msg = "status code: {}, {}".format(response.status_code, await response.text())
            logging.error(error_msg)
            return candidates

    return [candidates[i] for i in result['ranked_idx']]

def map_gpt_args2openai_args(args: dict):
    mapping = {
        "model": "model",
        "prompt": "prompt",
        "num_return_sequences": "n",
        "max_length": "max_tokens",
        "min_length": "min_tokens",
        "top_p": "top_p",
        "top_k": "top_k",
        "temperature": "temperature",
        "repetition_penalty": "repetition_penalty",
        "length_penalty": "presence_penalty",
        "stop_words": "stop",
        "stop_words_ids": "stop_token_ids",
    }
    return {mapping[k]: v for k, v in args.items() if k in mapping}

def vllm_model_info(url):
    url = url.replace("/v1/completions", "/v1/models")
    rsp = requests.get(url)
    resp = rsp.json()
    model_info = resp.get('data', [{}])[0].get('id', '')
    return model_info

def get_last_summary(url, order_id):
    user_id, star_id = order_id.split("_")[:2]

    rsp = requests.get(
        url,
        headers={
            "x-secret": "!M!p3F^u@b8="
        },
        params={
            "user_id": user_id,
            "star_id": star_id,
        },
        timeout=10
    )

    return rsp.json().get('data', {})

def extract_order_msgs_from_pair_msgs(pair_msgs):
    orders = []
    if not pair_msgs:
        return orders

    order_id, order_msgs, easy_msgs = "", [], []
    is_first_order = True

    for msg in pair_msgs:
        # 如果消息有订单ID且当前没有处理订单，则开始新订单
        if not order_id and msg['order_id']:
            order_id = msg['order_id']
        
        # 处理easy消息
        if msg['is_easy']:
            # 只有当已有订单ID时才添加easy消息
            if order_id:
                easy_msgs.append(msg)
        else:
            # 处理非easy消息
            if msg['order_id']:  # 确保消息有订单ID
                if not order_id:  # 如果还没有设置订单ID
                    order_id = msg['order_id']
                    order_msgs.append(msg)
                elif msg['order_id'] == order_id:  # 如果属于当前订单
                    order_msgs.append(msg)
                else:  # 如果是新订单
                    # 只有当order_id不为空时才添加到orders
                    if order_id:
                        orders.append({
                            "order_id": order_id,
                            "msc_dict": order_msgs + easy_msgs,
                            "is_first": is_first_order,
                        })
                    # 重置为新订单
                    order_id = msg['order_id']
                    order_msgs = [msg]
                    easy_msgs = []  # 清空easy_msgs，因为它们应该与特定订单关联
                    is_first_order = False

    # 只有当最后处理的order_id不为空时才添加
    if order_id and order_msgs:
        orders.append({
            "order_id": order_id,
            "msc_dict": order_msgs + easy_msgs,
            "is_first": is_first_order,
        })
        
    return orders

def ms_to_datetime(ts_ms):
    return datetime.datetime.fromtimestamp(ts_ms / 1000.0)


def sentiment_clf(msc_dict):
    url = "http://192.168.12.225:8355/api/v0/user_sentiment/"
    order_msc = [i for i in msc_dict if not i['is_easy']]
    if not order_msc:
        return {}

    req_dict = dict(
        user_id="user_id_test",
        star_id="star_id_test",
        msgs=order_msc,
    )
    res = requests.post(url, json=req_dict)
    try:
        res.raise_for_status()
        res = res.json()
    except:
        return {}

    setence2tags = {}

    for i in res['angry_idxs']:
        setence2tags[order_msc[i]['text']] = "angry"
    for i in res['urging_idxs']:
        setence2tags[order_msc[i]['text']] = "urging"
    for i in res['thank_idxs']:
        setence2tags[order_msc[i]['text']] = "thank"
    return setence2tags

def prase_msc_dict_from_prompt(prompt):
    msc_dict = []
    for i in prompt.split("\n"):
        if "message index" not in i:
            continue
        from_user = "role=\"User" in i
        text = i.split("\">")[1].split("</")[0]
        msc_dict.append({
            "from_user": from_user,
            "text": text,
            "ts_ms": 0,
        })
    return msc_dict

BASE_FILTER_PATTERNS = ["System Note", "Coupon Arrival!", "[Coupon]", "[Automatic Message]"]

def load_similar_filter_texts(path: str = None):

    from .tools import load_jsonl
    path = path or "/tmp/similar_filter_text_list.jsonl"  # 226 : /tmp/
    data = load_jsonl(path)
    return set(data)

def _filter_chosen_keywords(s):
    keywords = [
        "welcome back",
        "# background", "# memory", "# specific instruction",
        "<background>", "<memory>", "<specific instruction>",
        "</background>", "</memory>", "</specific instruction>",
        "Advisor: ", "User: ", "System: ",
        "advisor: ", "user: ", "system: ",
    ]
    keywords += BASE_FILTER_PATTERNS
    for ptr in keywords:
        if ptr in s:
            return True
    def contains_chinese(text):
        return bool(re.search(r'[\u4e00-\u9fa5]', text))
    if contains_chinese(s):
        return True
    return False

def judge_badcase_output_with_msc_dict(msc_dict, text, last_msg_num=3): # True 是相似的回复
    from .deduplicate_text import levenshtein_dist_rate
    for i in msc_dict[-last_msg_num:]:
        if i['from_user']:
            continue
        if levenshtein_dist_rate(text, i['text'], 0.9) > 0.9:
            return True
    return False


def contain_words_in_order(text, words):
    text_idx = 0
    for word in words:
        match = False
        for idx, i in enumerate(text.split()[text_idx:]):
            if i == word:
                text_idx = idx
                match = True
                break
        if not match:
            return False
    return True


def sentence_contain_repeat_words(text, window_size=3, repeat_count=3):
    """
    检测文本中是否包含重复的词组。
    
    Args:
        text (str): 待检测的文本
        window_size (int): 滑动窗口大小，用于定义连续词组的长度。默认为3，
                          表示检测连续3个单词组成的词组是否有重复
        repeat_count (int): 重复次数，默认为3，表示检测连续3次重复的词组
    
    Returns:
        bool: 如果文本中存在重复的词组则返回True, 否则返回False
    
    """
    import re
    from collections import Counter
    
    cleaned_text = re.sub(r'[^\w\s]', ' ', text.lower())
    words = [word for word in cleaned_text.split() if word.strip()]
    
    if len(words) < window_size * 2:
        return False
    
    word_groups = []
    for i in range(len(words) - window_size + 1):
        group = ' '.join(words[i:i + window_size])
        word_groups.append(group)
    
    group_counts = Counter(word_groups)
    
    for group, count in group_counts.items():
        if count >= repeat_count:
            return group
    
    return False

def ask_people_gender_with_his_her(text):
    sentence_group_workds = [['his', 'gender'], ['her', 'gender']]
    for group_words in sentence_group_workds:
        if contain_words_in_order(text.lower(), group_words):
            logging.warning(f"found badcase words [{group_words}] in text: {text}")
            return True
    return False

def skip_system_msg(text):
    # starbot中逻辑发的一些话术，需要跳过的
    if "under 18" in text:
        return True
    return False


def is_taboo_sentence(text):
    taboo_keywords = [
        "Viper",
        "Venom",
        "Black magic",
        "Blackmagic",
        "Black spell",
        "Blackspell",
        "Witchcraft",
        "witch craft",
        "Witch",
        "Witching",
        "Wizard",
        "Witchery",
        "Spell craft",
        "spellcraft",
        "Paganism",
        "Spell casting",
        "spellcasting",
        "Necromancy",
        "Accusation",
        "Demonology",
        "Sorcery",
        "Removal spell",
        "Removalspell",
        "cord cutting"
    ]
    if any(i.lower() in text.lower() for i in taboo_keywords):
        return True, "match taboo keywords"
    return False, ""

def judge_text_badcase_type(text) -> (bool, str):
    import re
    
    # 使用相同的改进emoji正则表达式
    emoji_pattern = re.compile("["
        u"\U0001F600-\U0001F64F"  # emoticons
        u"\U0001F300-\U0001F5FF"  # symbols & pictographs
        u"\U0001F680-\U0001F6FF"  # transport & map symbols
        u"\U0001F1E0-\U0001F1FF"  # flags (iOS)
        u"\U00002702-\U000027B0"  # dingbats
        u"\U000024C2-\U0001F251"  # enclosed characters
        u"\U0001F900-\U0001F9FF"  # supplemental symbols and pictographs
        u"\U0001FA70-\U0001FAFF"  # symbols and pictographs extended-A
        u"\U00002600-\U000026FF"  # miscellaneous symbols
        u"\U00002700-\U000027BF"  # dingbats
        u"\U0000FE00-\U0000FE0F"  # variation selectors
        u"\U0001F004\U0001F0CF"   # mahjong and playing cards
        u"\u263a-\u2653"          # miscellaneous symbols
        u"\u2764"                 # heavy black heart ❤
        u"\u2600"                 # sun symbol ☀
        u"\u263A"                 # smiling face ☺
        "]+", flags=re.UNICODE)

    emoji_matches = emoji_pattern.findall(text)
    emoji_text = ''.join(emoji_matches)
    emoji_text_clean = re.sub(r'[\uFE00-\uFE0F]', '', emoji_text)
    emoji_count = len(emoji_text_clean)
    
    if emoji_count > 2:
        return True, "emoji > 2"

    is_taboo, reason = is_taboo_sentence(text)
    if is_taboo:
        return is_taboo, reason
    
    text = text.lower().strip()
    # if text.lower().strip().startswith("advisor") or "advisor:" in text.lower().strip():
    #     return True, "start with role"
    if text.count("...") > 2:
        return True, "count(...) > 2" 
    if text.lower().strip().startswith("system"):
        return True, "start with system"
    if text.count("^^") > 2:
        return True, "count(^^) > 2"
    if _filter_chosen_keywords(text):
        return True, "badcase keywords"
    if text.count("but") >= 2:
        return True, "count(but) >= 2"
    
    sentence_group_workds = [['add', 'time'], ['add', 'credit']]
    for group_words in sentence_group_workds:
        text_words = text.lower().split()
        if group_words[0] in text_words and group_words[1] in text_words:
            idx1 = text_words.index(group_words[0])
            idx2 = text_words.index(group_words[1])
            if idx2 - idx1 <= 2:
                return True, "add time/credit"
    return False, ""

def is_badcase_output(text)  -> bool: # True: 删除， False 保留
    is_bad, reason = judge_text_badcase_type(text)
    return is_bad


def words_count(sentence):
    w = sentence.split()
    w = [i for i in w if len(i) >=2]
    return len(w)

def split_sentence(sentence, end_char='.?'):
    sentences = [s for s in re.split(f"(?<=[{end_char}])", sentence) if s.strip()]

    processed_sentences = []
    for sentence in sentences:
        if not processed_sentences:
            processed_sentences.append(sentence)
            continue

        if (words_count(sentence) < 15 and random.random() < 0.8) and words_count(
            processed_sentences[-1]
        ) < 30:
            processed_sentences[-1] = processed_sentences[-1] + sentence
        else:
            processed_sentences.append(sentence)

    return [i.strip() for i in processed_sentences if i and i.strip("., ")]

def parse_msc_dict_from_prompt(prompt):
    msc_dict = []
    for i in prompt.split("\n"):
        if not i:
            continue
        if i.startswith("Advisor"):
            msc_dict.append(dict(
            from_user=False,
            text=i.split("Advisor",)[1].strip(": "),
            ts_ms=0,
            ))
        elif i.startswith("User"):
            msc_dict.append(dict(
                from_user=True,
                text=i.split("User",)[1].strip(": "),
                ts_ms=0,
            ))
        else:
            continue
    return msc_dict

import json

def transfer_last_summary_dict2memory_v4(summary):
    if summary is None:
        return ""
    summary_prompt = ""
    user_profile = summary['user_profile']
    user_profile_key = ['name', 'gender', 'dob', 'age']
    user_profile = {k: user_profile.get(k, "") for k in user_profile_key if user_profile.get(k, "")}
    summary_prompt += f"User Profile: {json.dumps(user_profile, ensure_ascii=False)}\n"
    others_profiles = summary['others_profiles']
    ohters_profile_keys = user_profile_key + ['idx', 'relation_definition']
    others_profiles_for_render = []
    for i in others_profiles:
        i = {k: i.get(k, "") for k in ohters_profile_keys if i.get(k, "")}
        others_profiles_for_render.append(i)
    summary_prompt += f"Other Mentioned Personnel Profiles: {json.dumps(others_profiles_for_render, ensure_ascii=False)}\n"
    # summary_prompt += f"Other Mentioned Personnel Profiles: {json.dumps(others_profiles, ensure_ascii=False)}\n"
    user_latest_concern = summary['user_summary']['user_latest_concern']
    summary_prompt += f"User Latest Concern: {user_latest_concern}\n"
    last_conversation_summary = summary['level_summary']['overall_detail_summary']
    summary_prompt += f"Last Conversation Summary: {last_conversation_summary}\n"
    return summary_prompt

def convert_order_id2pair_id(order_id):
    user_id, star_id = order_id.split("_")[:2]
    return f"{user_id}|{star_id}"

if __name__ == "__main__":

    texts = [
    " But I do see here that you will encounter problems along the way dear, because you're cousins and you don't want to ruin that connection.",
    ' Dear but I do sense reservations on him. I see here that because of your relation, he feels hesitant at times. It was too much for him.',
    " However, I also see here that you will encounter hurdles along the way, especially to you coming from his mom. Dear I see her being suspicious about you two having a deep connection. She's been keepingher guard up for you two.",
    "Dear there is also reservations between you two due to his age difference and the family constraints, but I am seeing here there's something brewing here too that will make your connection more strong dear. Advisor:Dear I also see here that there's reservations in family, right? Advisor:But I see here that he wanted to pursue you more, despite this reservations I see here that he's really interested. Advisor:Dear I also see that his thoughts about you were romantic sometimes, I can even see here that this happened a lot. Advisor:Dear I do sense here that he does not realize",
    "I understand my love, I see that your heart is heavy and I assure you that you are not alone on this dear, things will change for the better ☺️☀️❤️"
    ]

    for i in texts[-1:]:
        print(is_badcase_output(i))

