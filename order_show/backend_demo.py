import os
import random
import json
import logging
import asyncio
from datetime import datetime, timedelta
from typing import List, Optional
import collections
from contextlib import asynccontextmanager
import time
from functools import wraps

import numpy as np
from fastapi import FastAPI, HTTPException, BackgroundTasks
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
import uvicorn


from pytools import tools

app = FastAPI()

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

class message(BaseModel):
    from_user: bool
    text: str
    ts_ms: int
    is_easy: bool
    role: Optional[str] = ""
    attr: Optional[str] = ""

class Message(BaseModel):
    text: str
    translation: str
    fromUser: bool
    attr: Optional[str] = None

class MessageDB:
    def __init__(self):
        self.data_path = "/data/shi/repos/light-data/data/lastest_one_month_order_msc.jsonl"
        self.attr_path = "/data/shi/repos/light-data/data/order_attrs.jsonl"

        self.orders = {}
        self.orde_id2attrs = {}
        self.order_id2summary = {}
        self.load_data()
        self.order_ids = sorted(list(self.orders.keys()), key=lambda x: int(x.split("_")[-1]), reverse=True)
        self.attr_path_ts_ms = os.path.getmtime(self.attr_path)

    def load_data(self):
        logging.info("start load data")
        with open(self.data_path, 'r') as f:
            for line in f:
                data = json.loads(line)
                order_id = data['order_id']
                self.orders[order_id] = data['msc_dict']

        attrs = tools.load_jsonl(self.attr_path)
        self.orde_id2attrs = {i['order_id']: i for i in attrs}

        for order_id in self.orders:
            if order_id not in self.orde_id2attrs:
                logging.error("order_id: %s not found in orde_id2attrs", order_id)

        user_id2order_ids = collections.defaultdict(list)
        for order_id in self.orders:
            user_id = order_id.split("_")[0]
            user_id2order_ids[user_id].append(order_id)
        self.user_id2order_ids = user_id2order_ids

        logging.info("load data done")
        self.load_extend_attrs()

    
    def load_extend_attrs(self):
        """
        导入临时扩展的数据 dict(order_id, xxx)
        """
        extend_paths = [
            '../prompt_engine/data/pi_reply_user_question.for_query.jsonl',
            "../prompt_engine/data/pi_metrics_evaluate_tasks.for_query.jsonl",
            "../prompt_engine/data/pi_ruq_v2_for_query.jsonl",
        ]
        for path in extend_paths:
            extend_data = tools.load_jsonl(path)
            for i in extend_data:
                if i['order_id'] not in self.orde_id2attrs:
                    continue
                self.orde_id2attrs[i['order_id']].update(i)
        logging.info("load extend attrs done")

    def get_attrs(self):
        return collections.defaultdict(lambda: {}, self.orde_id2attrs)

    def get_order_ids(self) -> List[str]:
        return self.order_ids

    def get_order_messages(self, order_id: str) -> Optional[List[message]]:
        if order_id not in self.orders:
            logging.error("not found order_id :%s", order_id)
            return None
        return self.orders.get(order_id, [])

    def get_user_order_ids(self, user_id):
        return self.user_id2order_ids.get(user_id, [])

    def check_and_reload(self):
        return False
        """检查attr_path文件是否被修改，如果修改了就重新加载数据"""
        current_ts = os.path.getmtime(self.attr_path)
        if current_ts != self.attr_path_ts_ms:
            logging.info(f"Detected attr file change, reloading data... (old_ts: {self.attr_path_ts_ms}, new_ts: {current_ts})")
            self.load_data()
            self.attr_path_ts_ms = current_ts
        else:
            logging.debug("No file changes detected")

    def get_order_summary(self, order_id: str):
        if order_id not in self.order_id2summary:
            logging.error("not found order_id :%s", order_id)
            return None
        return self.order_id2summary.get(order_id, {})

db = MessageDB()

@app.on_event("shutdown")
async def shutdown_event():
    """关闭时的清理工作"""
    logging.info("=== Application shutting down ===")

user2val2choices = collections.defaultdict(lambda: {}, {})

class condition(BaseModel):
    name: str
    val: str

class SearchOrderReq(BaseModel):
    begin_time: int = 0 # ts_ms
    end_time: int = 0
    conditions: Optional[List[condition]] = []
    user: str = ""

class condition_req(BaseModel):
    conditions: List[condition] = []

class condition_item(BaseModel):
    val: str
    precent: float
    count: int

class condition_rsp(BaseModel):
    name: str
    items: List[condition_item] = []

class get_condition_req(BaseModel):
    user: str = ""
    conds: str = ""
    begin_time: int = 0
    end_time: int = 0
    cond2val: dict = {}
    textsearch: str = "" # A:how,join;U:how,join  = 搜索Advisor 包含 how,join 且 用户包含 how,join
    textsearch_area: str = "easy" # easy,order,all

def log_time(func):
    @wraps(func)
    async def wrapper(*args, **kwargs):
        start_time = time.time()
        result = await func(*args, **kwargs)
        end_time = time.time()
        logging.info(f"API {func.__name__} took {(end_time - start_time)*1000:.2f}ms")
        return result
    return wrapper

@app.post("/condition", response_model=dict)
@log_time
async def get_condition(req: get_condition_req):
    
    order_ids = db.get_order_ids()
    begin_idx = 0
    end_idx = len(order_ids)
    
    for idx, order_id in enumerate(order_ids[::-1]):
        ts_ms = int(order_id.split("_")[-1])
        if ts_ms <= req.begin_time:
            begin_idx = idx
        if ts_ms > req.end_time:
            end_idx = idx
            break

    order_ids = order_ids[::-1][begin_idx:end_idx]
    order_id2attrs = db.get_attrs()
    rsp = []
    user = req.user

    for cond in req.conds.split(","):
        if not cond:
            continue

        values = []
        for i in order_ids:
            if i not in order_id2attrs:
                logging.error("order_id: %s not fount attr", i)
                continue
            values.append(tools.get_value_by_dict_path(order_id2attrs[i], cond))

        counter = collections.Counter(values)
        items = []

        for k, v in counter.most_common():
            items.append(condition_item(val=k, precent=round(v / len(values), 4), count=v))

        if not items:
            continue


        prev_choose = items[0].val if req.cond2val.get(cond, None) is None else req.cond2val[cond]
        items.sort(key=lambda x: x.val == prev_choose, reverse=True)
        
        order_ids = [i for i in order_ids if tools.get_value_by_dict_path(order_id2attrs[i], cond) == prev_choose]
        rsp.append(condition_rsp(name=cond, items=items))
    
    if req.textsearch:
        order_ids = [i for i in order_ids if order_contain_keywords(i, req.textsearch, req.textsearch_area)]

    final_rsp = {
        "condition": rsp,
        "order_ids": order_ids,
    }
    return final_rsp

def order_contain_keywords(order_id, keyword_str, area):
    msg_dict = db.get_order_messages(order_id)
    if area == "easy":
        msg_dict = [i for i in msg_dict if i['is_easy']]
    elif area == "order":
        msg_dict = [i for i in msg_dict if not i['is_easy']]

    if not msg_dict:
        return False

    for ss in keyword_str.split(";"):
        if not ss:
            continue

        ss_match = False
        if not ss:
            continue
        from_user = None
        if ":" in ss:
            role_str = ss.split(":")[0]
            from_user = True if role_str.lower() == "u" else False
            ss = ss.split(":", 1)[1]

        all_or_any = True # default all
        if "," in ss:
            keywords = ss.split(",")
            all_or_any = True
        elif "|" in ss:
            keywords = ss.split("|")
            all_or_any = False
        else:
            keywords = [ss]

        keywords = [i.lower() for i in keywords if i]
        if not keywords:
            continue

        for msg in msg_dict:
            if from_user is not None and msg['from_user'] != from_user:
                continue
                
            words = msg['text'].lower().split()
            if all_or_any:
                if all(keyword in words for keyword in keywords):
                    ss_match = True
                    break  # 找到匹配后立即跳出循环
            else:
                if any(keyword in words for keyword in keywords):
                    ss_match = True
                    break  # 找到匹配后立即跳出循环

        if not ss_match:
            return False

    return True  # 所有条件都匹配，返回True


@app.post("/search_order")
@log_time
async def search_order(req: SearchOrderReq):
    if req.begin_time == 0 and req.end_time == 0 and len(req.conditions) == 0:
        return db.get_order_ids()[:100]

    order_ids = db.get_order_ids()
    begin_idx = 0
    end_idx = len(order_ids)
    
    for idx, order_id in enumerate(order_ids[::-1]):
        ts_ms = int(order_id.split("_")[-1])
        if ts_ms < req.begin_time:
            begin_idx = idx
        if ts_ms > req.end_time:
            end_idx = idx
            break

    order_ids = order_ids[::-1][begin_idx+1:end_idx]

    for cond in req.conditions:
        order_ids = [i for i in order_ids if tools.get_value_by_dict_path(db.get_attrs()[i], cond.name) == cond.val]

    return order_ids

@app.get("/messages/{order_id}")
@log_time
async def get_order_messages(order_id: str):
    messages = db.get_order_messages(order_id)
    if messages is None:
        raise HTTPException(status_code=404, detail="Order not found")
    for i in messages:
        is_easy = True if str(i['is_easy']).lower() == 'true' else False
        i['is_easy'] = is_easy
    return messages


@app.get("/summary/{order_id}")
@log_time
async def get_order_summary(order_id: str):
    summary = db.get_order_summary(order_id)
    if summary is None:
        raise HTTPException(status_code=404, detail="summary not found")
    return summary

@app.get("/api/messages/{order_id}")
@log_time
async def get_order_messages_order_id(order_id: str):
    messages = db.get_order_messages(order_id)
    other_order_ids = db.get_user_order_ids(order_id.split("_")[0])
    other_order_ids.sort(key=lambda x: int(x.split("_")[-1]), reverse=True)
    if other_order_ids:
        if_last_order = other_order_ids[-1] == order_id
    else:
        if_last_order = True
    if messages is None:
        raise HTTPException(status_code=404, detail="Order not found")
    for i in messages:
        is_easy = True if str(i['is_easy']).lower() == 'true' else False
        i['is_easy'] = is_easy
    return dict(result=messages, order_ids=other_order_ids, is_last_order=if_last_order)

@app.get("/order_attrs/{order_id}")
@log_time
async def get_order_attrs(order_id: str):
    attrs = db.get_attrs()[order_id]
    logging.info("order_id: %s, get_order_attrs: %s", order_id, attrs)
    return attrs

class MetricsReq(BaseModel):
    order_ids: List[str]
    group_size: str = "day", # day, week, month, all

def safe_num(val):
    try:
        return float(val)
    except:
        return -1

@app.post("/metrics")
async def metrics(req: MetricsReq):

    human_date2metrics = collections.defaultdict(dict)
    ai_date2metrics = collections.defaultdict(dict)

    date2order_ids = collections.defaultdict(list)
    for order_id in req.order_ids:
        _, _, ts_ms = order_id.split("_")
        ts_ms = int(ts_ms)
        if req.group_size == "day":
            date = time.strftime("%Y-%m-%d", time.localtime(int(ts_ms) / 1000))
        elif req.group_size == "week":
            date = datetime.fromtimestamp(ts_ms / 1000)
            weekday = date.weekday()  # Monday is 0 and Sunday is 6
            start_date = date - timedelta(days=weekday)  # Get Monday
            end_date = start_date + timedelta(days=6)  # Get Sunday
            date = f"{start_date.strftime('%Y-%m-%d')}~{end_date.strftime('%Y-%m-%d')}"
        elif req.group_size == "month":
            date = time.strftime("%Y-%m", time.localtime(int(ts_ms) / 1000))
        elif req.group_size == "all":
            date = "all"
        date2order_ids[date].append(order_id)

    order_attrs = db.get_attrs()
    def cal_metrics(order_ids, target_metrics_collection):

        default_val  = {
            "直接转化率": 0,
            "总转化率": 0,
            "私信贡献的转化率": 0,
            "用户私信回复率": 0,
            "用户私信平均发送条数": 0,
            "顾问私信平均发送条数": 0,
            "私信>=2带来的转化": 0,
            "订单数量": 0,
        }
        if not order_ids:
            for k, v in default_val.items():
                target_metrics_collection[k] = v
            return target_metrics_collection
        
        convert_by_easy = 0
        gvbd = tools.get_value_by_dict_path
        for order_id in order_ids:
            attr = order_attrs[order_id]
            if safe_num(gvbd(attr, 'total_cost')) > 0 and gvbd(attr, 'ord_type') == '未转化' and safe_num(gvbd(attr, 'purchase_easy_num_advisor')) >= 2:
                convert_by_easy += 1

        target_metrics_collection['订单数量'] = len(order_ids)
        target_metrics_collection['直接转化率'] = sum(1 for i in order_ids if tools.get_value_by_dict_path(order_attrs[i], 'ord_type') == '当单转化') / len(order_ids)

        target_metrics_collection['总转化率'] = sum(1 for i in order_ids if order_attrs[i]['total_cost'] > 0) / len(order_ids)
        target_metrics_collection['私信贡献的转化率'] = sum(1 for i in order_ids if order_attrs[i]['total_cost'] > 0 and tools.get_value_by_dict_path(order_attrs[i], 'ord_type') != '当单转化') / len(order_ids)
        target_metrics_collection['用户私信回复率'] = sum(
            1 for i in order_ids if order_attrs[i]["user_easy_msg_num"] > 0
        ) / len(order_ids)
        user_reply_count_in_easy = list(
            order_attrs[i]["user_easy_msg_num"] for i in order_ids
        )
        target_metrics_collection['用户私信平均发送条数'] = np.mean(user_reply_count_in_easy)
        advisor_reply_count_in_easy = list(
            order_attrs[i]["advisor_easy_msg_num"] for i in order_ids
        )
        target_metrics_collection['顾问私信平均发送条数'] = np.mean(advisor_reply_count_in_easy)
        target_metrics_collection['私信 >=2 带来的转化'] = convert_by_easy / len(order_ids)
        
        direct_user_id = set()
        total_convert_user_id = set()
        all_user_id = set()
        for order_id in order_ids:
            user_id = order_id.split("_")[0]
            if gvbd(order_attrs[order_id], 'ord_type') == '当单转化':
                direct_user_id.add(user_id)

            if order_attrs[order_id]['total_cost'] > 0:
                total_convert_user_id.add(user_id)
            all_user_id.add(user_id)

        target_metrics_collection['用户/直接转化率'] = len(direct_user_id) / len(all_user_id)
        target_metrics_collection['用户/总转化率'] = len(total_convert_user_id) / len(all_user_id)
        target_metrics_collection['总用户数'] = len(all_user_id)
        return target_metrics_collection


    for date, order_ids in date2order_ids.items():
        # st.write(date, order_ids)
        is_ai_order_ids = [i for i in order_ids if str(order_attrs[i]['ai']) == "True"]
        not_ai_order_ids = [i for i in order_ids if str(order_attrs[i]['ai']) != "True"]
        cal_metrics(is_ai_order_ids, ai_date2metrics[date])
        cal_metrics(not_ai_order_ids, human_date2metrics[date])
    
    return dict(
        human_date2metrics=human_date2metrics,
        ai_date2metrics=ai_date2metrics,
    )

@app.get("/healthy")
async def healthy():
    return "I'm ok"

if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    # must use command to run
    # uvicorn backend_demo:app --port 8031 --host 0.0.0.0
