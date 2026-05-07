import os
import streamlit as st
import pandas as pd
import json
from typing import List
import random

import redis
import datetime
from clickhouse_driver import Client
from streamlit import runtime
from streamlit.runtime.scriptrunner import get_script_run_ctx


import streamlit as st
import requests
import time


# 创建Redis连接
redis_client = redis.Redis(
    host='192.168.12.224',
    port=6379,
    db=0,  # 使用默认数据库
    decode_responses=True  # 自动解码响应
)

def store_val_history_choose(key, val):
    try:
        redis_key = f'streamlit:store_{key}'
        if not isinstance(val, str):
            val = json.dumps(val)
        redis_client.set(redis_key, val)
        st.session_state[f'store_{key}'] = val
        # print(f"已存储到Redis: {redis_key} = {val}")
    except redis.RedisError as e:
        # print(f"Redis存储错误: {e}")
        st.session_state[f'store_{key}'] = val

def get_val_history_choose(key):
    try:
        redis_key = f'streamlit:store_{key}'
        val = redis_client.get(redis_key)
        if val is None:
            val = ""
        else:
            try:
                val = json.loads(val)
            except json.JSONDecodeError:
                pass  
        
        st.session_state[f'store_{key}'] = val
        # print(f"从Redis读取: {redis_key} = {val}")
        return val
    except redis.RedisError as e:
        # print(f"Redis读取错误: {e}")
        return st.session_state.get(f"store_{key}", "")


def render_msc_sentence(msc, attr, zh, color='#e99b2c', not_show_en=False, center=False):
    # if zh:
    #     zh = "&nbsp;"*20 + zh
    if not_show_en:
        if not zh:
            zh = msc
        else:
            zh = msc.split(": ")[0] + ": " + zh
        msc = ""

    zh_size = "0.95em" if not not_show_en else "1em"
    # if attr:
    #     print(f"msc: {msc}, attr: {attr}, zh: {zh}, color: {color}")
    center_val = "center" if center else "space-between"
    html = f"""
<div id='{hash(msc)}_{int(time.time())}' style='background-color: {color}; 
           margin: 3px; 
           padding: 5px; 
           border-radius: 6px; 
           display: flex; 
           justify-content: {center_val}; 
           align-items: center;'>
  <div>
    <div>{msc}</div>
    <div style='margin-top: 3px; font-size: {zh_size}; color: #2b2d37;'>{zh}</div>
  </div>
  <div style='font-size: 0.8em; 
              color: #666; 
              white-space: pre-line;'>{attr.replace('\n', '<br>')}</div>
</div>"""
    html = f"""
<div id='{hash(msc)}_{int(time.time())}' style='background-color: {color}; 
           margin: 3px; 
           padding: 5px; 
           border-radius: 6px; 
           display: flex; 
           flex-wrap: wrap;
           justify-content: {center_val}; 
           align-items: center;'>
  <div style='flex: 1; min-width: 0;'>
    <div style='word-wrap: break-word;'>{msc}</div>
    <div style='margin-top: 3px; font-size: {zh_size}; color: #2b2d37;'>{zh}</div>
  </div>
  <div style='font-size: 0.8em; 
              color: #666; 
              white-space: pre-line;
              margin-left: 10px;
              flex-shrink: 0;'>{attr.replace('\n', '<br>')}</div>
</div>"""
    return html

def choose_time(use_utc_0=False):
    import datetime as datetime_moudle
    
    if use_utc_0:
        # 基于UTC时区计算
        now = datetime_moudle.datetime.now(datetime_moudle.timezone.utc)
        today = now.date()
        today_midnight = datetime_moudle.datetime.combine(today, datetime_moudle.time.min).replace(tzinfo=datetime_moudle.timezone.utc)
    else:
        today = datetime_moudle.date.today()
        today_midnight = datetime_moudle.datetime.combine(today, datetime_moudle.time.min)

    left_col, right_col = st.columns([1, 1])
    choose_method_str = "使用右边手动查询"
    with left_col:
        used = st.selectbox(
            "日期查询方法",
            [choose_method_str, "昨天", "所有", "过去一周", "过去一个月", "10月", "9月", "8月", "7月", "6月", "5月", "4月", "3月", "2月", "1月"],
            index=0
        )
    with right_col:
        if used == choose_method_str:
            d = st.date_input(
                "选择日期范围",
                (today - datetime_moudle.timedelta(days=7), today),
                min_value=today - datetime_moudle.timedelta(days=365),
                max_value=today + datetime_moudle.timedelta(days=1),
                format="YYYY/MM/DD",
            )
            if isinstance(d, tuple) and len(d) == 2:
                start_dt = datetime_moudle.datetime.combine(d[0], datetime_moudle.time.min)
                end_dt = datetime_moudle.datetime.combine(d[1] + datetime_moudle.timedelta(days=1), datetime_moudle.time.min)
                if use_utc_0:
                    start_dt = start_dt.replace(tzinfo=datetime_moudle.timezone.utc)
                    end_dt = end_dt.replace(tzinfo=datetime_moudle.timezone.utc)
                return (start_dt, end_dt)
            elif isinstance(d, datetime_moudle.date):
                start_dt = datetime_moudle.datetime.combine(d, datetime_moudle.time.min)
                end_dt = datetime_moudle.datetime.combine(d + datetime_moudle.timedelta(days=1), datetime_moudle.time.min)
                if use_utc_0:
                    start_dt = start_dt.replace(tzinfo=datetime_moudle.timezone.utc)
                    end_dt = end_dt.replace(tzinfo=datetime_moudle.timezone.utc)
                return (start_dt, end_dt)
            else:
                # 基于对应时区的今天0点计算默认范围
                start_dt = today_midnight - datetime_moudle.timedelta(days=7)
                end_dt = today_midnight + datetime_moudle.timedelta(days=1)
                return (start_dt, end_dt)
        elif used == "昨天":
            # 基于对应时区计算昨天
            start_dt = today_midnight - datetime_moudle.timedelta(days=1)
            end_dt = today_midnight
            d = (start_dt, end_dt)
        elif used == "所有":
            start_dt = today_midnight - datetime_moudle.timedelta(days=360)
            end_dt = today_midnight
            return (start_dt, end_dt)
        elif used == "过去一周":
            start_dt = today_midnight - datetime_moudle.timedelta(days=7)
            end_dt = today_midnight
            d = (start_dt, end_dt)
        elif used == "过去一个月":
            start_dt = today_midnight - datetime_moudle.timedelta(days=30)
            end_dt = today_midnight
            d = (start_dt, end_dt)
        else:
            # Extract month number from the selection text (e.g. "10月" -> 10)
            month = int(used.replace("月", ""))
            
            # 使用 calendar 模块获取月份的天数，更简洁和可靠
            import calendar
            year = today.year if not use_utc_0 else datetime_moudle.datetime.now(datetime_moudle.timezone.utc).year
            last_day = calendar.monthrange(year, month)[1]
            
            # 创建对应时区的月份开始和结束时间
            start_dt = datetime_moudle.datetime(year, month, 1)
            end_dt = datetime_moudle.datetime(year, month, last_day, 23, 59, 59)
            
            if use_utc_0:
                start_dt = start_dt.replace(tzinfo=datetime_moudle.timezone.utc)
                end_dt = end_dt.replace(tzinfo=datetime_moudle.timezone.utc)
                
            d = (start_dt, end_dt)

    return d

def render_gpt_eval(gpt_eval):
    """
    gpt_eval : {
        xx-score: ,
        xx-question: ,
        xx-answer: ,
    }
    """
    eval_id2config = get_gpt_eval_config()
    eval_id2score = {}
    eval_id2ans = {}
    eval_id2question = {}
    table_res = []
    for k, v in gpt_eval.items():
        eval_id = int(k.split("-")[0])
        if "score" in k:
            eval_id2score[eval_id] = v
        elif "question" in k:
            eval_id2question[eval_id] = v
        else:
            eval_id2ans[eval_id] = v

    total_base, total_define = 0, 0
    for eval_id in eval_id2score:
        total = eval_id2config[eval_id]['data'].get('total', "??")
        if total == "??" or total == 1:
            rate = "?"
            continue
        else:
            rate = round(eval_id2score[eval_id]/eval_id2config[eval_id]['data']['total']*100, 1)
            total_base += eval_id2score[eval_id]
            total_define += eval_id2config[eval_id]['data']['total']

        table_res.append(
            [
                eval_id2config[eval_id]['data'].get('title', "??"),
                eval_id2score[eval_id], 
                eval_id2config[eval_id]['data'].get('total', "??"), 
                str(rate)+"%",
            ]
        )
    table_res.insert(0, ["累计", total_base, total_define, str(round(total_base/total_define*100, 1)) + "%"])
    table_res = pd.DataFrame(table_res, columns=['子项', '打分', '满分', "占比"])
    with st.expander("gpt 打分结果:", expanded=False):
        st.table(table_res)

    with st.expander("gpt 定义和原因"):
        for eval_id in eval_id2score.keys():
            st.markdown(f"#### 子项 {eval_id2config[eval_id]['data'].get('title', '??')}")
            st.markdown("**问题**")
            st.markdown(eval_id2question[eval_id])
            st.markdown("**打分**")
            st.markdown(eval_id2score[eval_id])
            st.markdown("**解释**")
            try:
                st.markdown(eval_id2ans[eval_id])
            except:
                st.markdown("显示不了找石滦吧")
            st.divider()

@st.cache_resource()
def get_gpt_eval_config():
    sql = """select id, text, data from healux_admin.expert_questions_prod"""
    client = Client(
        host="192.168.12.227", port=9000, user="work", password="lightdata2024"
    )
    res = client.execute(sql)
    result = {}
    for id, text, data in res:
        result[id] = dict(text=text, data=json.loads(data))
    return result


def format_timedelta(delta):
    formatted_time = ''
    if delta.days > 0:
        formatted_time += str(delta.days) + ' days, '
    if delta.seconds//3600 > 0:
        formatted_time += str(delta.seconds//3600) + ' hours, '
    if delta.seconds//60 > 0:
        formatted_time += str((delta.seconds//60)%60) + ' minutes'

    if delta.days == 0 and delta.seconds//3600 == 0 and (delta.seconds//60)%60 == 0:
        if formatted_time:
            formatted_time += ', '
        formatted_time += str(delta.seconds) + ' seconds'
    return formatted_time

def build_msc_markdown_show(msc, delta_threshold=60, show_time=True):
    if not msc:
        return []

    if msc and msc[0][-1] > 0:
        # sort ts_ms 
        msc.sort(key=lambda x: x[-1])
        if msc[0][-1] < 2147483647:
            for i in msc:
                i[-1] = i[-1]*1000
        elif msc[0][-1] < 2147483647000:
            pass
        elif msc[0][-1] < 2147483647000000:
            for i in msc:
                i[-1] = i[-1]//1000

    data = []

    for idx, item in enumerate(msc):
        duration_ms = 0 if not idx else msc[idx][2]-msc[idx-1][2]
        assert duration_ms >= 0, 'ts_ms error'
        if duration_ms > 1000 * delta_threshold:
            delta = datetime.timedelta(milliseconds=duration_ms)
            data.append(dict(text=f'System: passed {format_timedelta(delta)}', color='#C76854', ts_ms=msc[idx][2], raw_text=""))

        role = "Advisor: " if not item[0] else "User: "
        color = '#bad7e5' if not item[0] else '#b2ea94'
        try:
            if show_time:
                time_str = datetime.datetime.fromtimestamp(item[2]//1000).strftime("%Y-%m-%d %H:%M:%S ")
            else:
                time_str = ""
        except:
            time_str = ""
        data.append(dict(text=role+item[1], color=color, ts_ms=item[2], raw_text=item[1], time_str=time_str))

    return data

def render_msc_dict(msc_dict, auto_translate=False, show_idx=False):
    # if len(msc_dict) > 20:
    #     st.warning("消息太多! 只显示后10条")
    #     msc_dict = msc_dict[-23:]

    order_msc = [[i['from_user'], i['text'], i.get('ts_ms', 0)] for i in msc_dict if not i.get('is_easy', False)]
    easy_msc = [[i['from_user'], i['text'], i.get('ts_ms', 0)] for i in msc_dict if i.get('is_easy', False)]
    st.write("### 订单消息")
    text2note = {}
    if show_idx:
        idx = 0
        for i in msc_dict:
            text2note[i['text']] = f"IDX: {idx}"
            idx += 1
    with st.container(key=hash(str(msc_dict)), border=False):
        render_msc(order_msc, auto_translate=auto_translate, text2note=text2note)
        if easy_msc:
            st.write("### 私信消息")
            render_msc(easy_msc, auto_translate=auto_translate, text2note=text2note)


def render_msc(stand_msc, exteral_msg = [], text2note ={}, text2zh ={}, show_msc_time=True, auto_translate=False):
    """
    stand_msc: [[from_user:bool, text:str, ts_ms:int]]
    exteral_msg: [[text:str, ts_ms:int]]
    text2note: {text:note}
    """
    if auto_translate and not text2zh:
        ens = batch_translate([i[1] for i in stand_msc])
        text2zh = dict(zip([i[1] for i in stand_msc], ens))

    for i in exteral_msg:
        formatted_time = datetime.datetime.fromtimestamp(i[1] // 1000).strftime("%Y-%m-%d %H:%M:%S")
        i[0] = f"{formatted_time} {i[0]} "
    markdown_data = []
    markdown_data.extend(build_msc_markdown_show(stand_msc, show_time=show_msc_time))
    for msg in exteral_msg:
        markdown_data.append(dict(text=msg[0], color='#f2c831', ts_ms=msg[1], raw_text=msg[0]))
    markdown_data.sort(key=lambda x: x['ts_ms'])

    for idx, line in enumerate(markdown_data):
        if line.get('raw_text', "") in [i[0] for i in exteral_msg]:
            center = True
        else:
            center = False
        if "time_str" in line:
            note = line['time_str']+"\n"+ text2note.get(line["raw_text"], "")
        else:
            note = text2note.get(line["raw_text"], "")
        html = render_msc_sentence(
            line["text"],
            note,
            text2zh.get(line["raw_text"], ""),
            line["color"],
            center=center,
        )
        st.markdown(html, unsafe_allow_html=True)#, key=f"msc_{line['ts_ms']}_{idx}")
    return markdown_data

@st.cache_data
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

# deprecated
@st.cache_data
def _batch_translate(msgs, target='zh'):
    assert target == "zh", "only support zh"
    headers = {
        "Accept": "*/*",
        "Referer": "http://192.168.12.226:2345/",
        "X-Requested-With": "XMLHttpRequest",
        "User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/115.0.0.0 Safari/537.36",
        "Content-Type": "application/json",
    }
    if not isinstance(msgs, list):
        msgs = [msgs]

    data = {
        "content": msgs,
    }
    try:
        response = requests.post(
            "http://192.168.12.224:2345/batch_translate/",
            headers=headers,
            json=data,
            verify=False,
        )
        res = response.json()
        return res

    except Exception as e:
        return ["" for _ in range(len(msgs))]

def build_msc_prompt(msc):
    res = ""
    for i in msc:
        role = "Advisor" if not i[0] else "User"
        res += f"{role}: {i[1]}\n"
    return res

def get_value_by_dict_path(item:dict, path:str):
    paths = [i.strip() for i in path.split(".") if i.strip()]
    item = item
    try:
        for idx, p in enumerate(paths):
            if idx == len(paths) - 1:
                if ">" in p:
                    p, val = p.split(">")
                    val = int(val)
                    if p not in item:
                        return "?"
                    else:
                        return str(int(item[p]) > val)
                elif "<" in p:
                    p, val = p.split("<")
                    val = int(val)
                    if p not in item:
                        return "?"
                    else:
                        return str(int(item[p]) < val)
            item = item.get(p, {})
        if item == {}:
            return "?"
        return str(item)
    except:
        return "?"

def get_value_by_dict_path_list(item:dict, path:str):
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
            item = item.get(p, {})
        if item == {}:
            return "?"
        return str(item)
    except:
        return "?"


def render_metrics_auto(metrics:List[List[str]], group_size=3):
    for i in range(0, len(metrics), group_size):
        group = metrics[i:i+group_size]
        cols = st.columns(group_size)
        
        # 遍历每组中的指标
        for idx, metric in enumerate(group):
            if idx < len(group):  # 确保有数据
                cols[idx].metric(
                    label=metric[0],  # 第一个元素作为标签
                    value=metric[1],  # 第二个元素作为值
                    delta=metric[2] if len(metric) > 2 else None,
                    border=True
                )

def load_data(path, type=None, max_size=None):
    if not type:
        if "jsonl" in path:
            type = "jsonl"
        elif "json" in path:
            type = "json"
        else:
            raise ValueError(f"不支持的文件类型: {path}")
    file_update_at = os.path.getmtime(path)
    return _load_jsonl(path, file_update_at, type, max_size)

@st.cache_data
def _load_jsonl(path, update_at, type, max_size):
    if type == "jsonl":
        try:
            data = []
            with open(path, 'r', encoding='utf-8') as f:
                for line in f:
                    line = line.strip()
                    if line:
                        data.append(json.loads(line))
                        if max_size and len(data) >= max_size:
                            return data
            return data
        except Exception as e:
            st.error(f"加载 {path} 失败: {e}")
            return []
    elif type == "json":
        return json.load(open(path))
    else:
        raise ValueError(f"不支持的类型: {type}")

def select_file_from_path(path, keywords=None, match_method='any', must_contain=None, key=None):
    # keywords: List[str]
    # must_contain: List[str]
    # match_method: str, 'any' or 'all'
    files = os.listdir(path)
    if keywords:
        if match_method == 'any':
            files = [i for i in files if any(k in i for k in keywords)]
        elif match_method == 'all':
            files = [i for i in files if all(k in i for k in keywords)]
        else:
            raise ValueError(f"不支持的匹配方法: {match_method}")
    if must_contain:
        files = [i for i in files if all(m in i for m in must_contain)]

    files.sort(key=lambda x: os.path.getmtime(os.path.join(path, x)), reverse=True)
    if not files:
        st.error("not found files")
        st.stop()
        return None
    source_file = st.selectbox("选择数据源", files, key=key or f"select_file_{path}")
    return os.path.join(path, source_file)

def get_remote_ip() -> str:
    try:
        ctx = get_script_run_ctx()
        if ctx is None:
            return None
        session_info = runtime.get_instance().get_client(ctx.session_id)
        if session_info is None:
            return None
    except Exception as e:
        return None
    return session_info.request.remote_ip


def choose_item_from_list_by_select_idx(list_data, key="random", name=" "):
    idxs = list(range(len(list_data)))
    idx = choose_from_list(idxs, key=key, name=name)
    return list_data[idx]

def choose_key_from_collections(collection_dict, key='random', name=" "):
    keys = list(collection_dict.keys())
    key2count = {i: len(collection_dict[i]) for i in keys}
    keys.sort(key=lambda x: key2count[x], reverse=True)
    key = choose_from_list(keys, key=key, name=name, key2count=key2count)
    return key

def choose_from_list(list_data, key="random", name=" ", key2count = {}, default_val=None):
    if name.strip() and key == 'random':
        key = name
    # value 根据ip自动cache到224的redis上，key 是ip+key
    if not list_data:
        st.error("list data is empty")
        st.stop()
        return None
    
    old_list_data = list_data
    if isinstance(list_data, list) and key2count:
        new_list = []
        for idx, item in enumerate(list_data):
            new_list.append(f"[{idx}] [{key2count.get(item, 0)}] {item}")
        list_data = new_list

    ip = get_remote_ip()
    if not ip:
        ip = "not_found_ip"

    ll, rr, prev_but, rrr = st.columns((4,1,1, 1))
    session_key = f"{key}_select_val_{ip}"
    cached_label = default_val or get_val_history_choose(session_key)

    if not cached_label:
        default_idx = 0
    else:
        default_idx = cached_label

    if default_idx >= len(list_data):
        default_idx = 0
    st.session_state[session_key] = default_idx

    # 添加按钮样式
    st.markdown(
        """
        <style>
        div[data-testid="stButton"] button {
            background-color: #4CAF50;
            color: white;
            padding: 8px 16px;
            border-radius: 5px;
            border: none;
            box-shadow: 0 2px 5px rgba(0,0,0,0.2);
            transition: all 0.3s ease;
            height: 40px;
            line-height: 20px;
            margin-top: 25px;
        }
        div[data-testid="stButton"] button:hover {
            background-color: #45a049;
            box-shadow: 0 4px 8px rgba(0,0,0,0.2);
            transform: translateY(-2px);
        }
        </style>
        """,
        unsafe_allow_html=True
    )

    with rr:
        random_select = st.button("🎲随机", key=f"{key}_random_select")
        if random_select:
            idx = random.randint(0, len(list_data)-1)
            st.session_state[session_key] = idx

    with prev_but:
        prev_select = st.button("上一个", key=f"{key}_prev_select")
        if prev_select:
            idx = default_idx - 1 if default_idx > 0 else len(list_data)-1
            st.session_state[session_key] = idx

    with rrr:
        next_select = st.button("下一个", key=f"{key}_next_select")
        if next_select:
            idx = default_idx + 1 if default_idx < len(list_data)-1 else 0
            st.session_state[session_key] = idx

    with ll:
        if default_idx != st.session_state[session_key]:
            default_idx = st.session_state[session_key]

        select_val = st.selectbox("从列表中选择 【{}】, 数据数量: ".format(name)+str(len(list_data)), list_data, index=default_idx, key=f"{key}_select_box")
        idx = list_data.index(select_val)
        if idx != default_idx:
            st.session_state[session_key] = idx

    idx = st.session_state[session_key]
    if idx >= len(old_list_data):
        st.session_state[session_key] = 0
        return old_list_data[0]
    
    store_val_history_choose(session_key, idx)

    return old_list_data[idx]

def choose_idx(begin_idx, end_idx, key="random"):
    val = choose_from_list(range(begin_idx, end_idx), key=key)
    return val

def render_metrics_table(metrics):
    """
    将metrics数据渲染成表格形式
    Args:
        metrics (dict): 包含分类指标的字典
    """
    basic_metrics = {k: v for k, v in metrics.items() if isinstance(v, (int, float))}
    
    detailed_metrics = {k: v for k, v in metrics.items() if isinstance(v, dict)}
    metrics_data = []
    
    for category, scores in detailed_metrics.items():
        if category not in ['macro avg', 'weighted avg']:
            metrics_data.append({
                'Category': category,
                **scores
            })
    
    # 添加平均值指标
    # for avg_type in ['macro avg', 'weighted avg']:
    #     if avg_type in metrics:
    #         metrics_data.append({
    #             'Category': avg_type,
    #             **metrics[avg_type]
    #         })
    
    df = pd.DataFrame(metrics_data)
    st.table(df)
    
    if 'accuracy' in basic_metrics:
        st.write(f"准确率: {basic_metrics['accuracy']:.2%}")

def auto_zh(text, func, translate=True):
    text_zh = text
    if translate:
        text_zh = batch_translate(text, target="zh")[0]
    func(text+"\n\n"+text_zh)

def render_model_panel_results(result, text2zh={}):
    score = result['score']
    result_id = result['id']
    text = result['text']
    text_zh = text2zh.get(text, "")
    _render_result(result_id, score, text, text_zh, [result['reason']])

def _render_result(result_id, score, text, text_zh, reason_shows: List[str]):
    score2color = {
        1: "#a8e6cf",
        2: "#ffaaa5",
        3: "#fdffab" 
    }
    color = score2color.get(score, "#CCCCCC")  # 默认灰色
    score_show = {0: "?", 1: "P", 2: "N", 3: "M"}.get(score, "?")
    
    # 使用单个模板字符串构建HTML
    html = f"""
    <div>
        <div style='background-color: {color}; margin: 3px; padding: 10px; border-radius: 6px; position: relative;'>
            <div style='position: absolute; top: 5px; right: 10px; font-size: 0.8em; color: #666;'>
                ID: {result_id}, Score: {score_show}
            </div>
            <div style='margin-top: 15px; font-size: 1em;'>{text}</div>
            <div style='margin-top: 10px; font-size: 0.95em;'>{text_zh}</div>
            {''.join([f"<div style='margin-top: 10px; font-size: 0.7em;'>{eval}</div>" for eval in reason_shows])}
        </div>
    </div>
    """
    
    st.markdown(html, unsafe_allow_html=True)

def get_model_color(model_id):
    """
    根据model_id生成固定的颜色
    使用预定义的颜色列表，确保相同的model_id总是得到相同的颜色
    """
    colors = [
        "#FF9999", "#99FF99", "#9999FF", "#FFFF99", 
        "#FF99FF", "#99FFFF", "#FFB366", "#99CC99",
        "#9999CC", "#FFCC99", "#FF99CC", "#99CCFF"
    ]
    # 使用model_id作为索引来选择颜色，如果超出颜色列表范围则循环使用
    return colors[hash(str(model_id)) % len(colors)]

def render_elo_results_with_model_id(texts_with_score):
    """
    渲染带有模型ID的ELO评分结果
    Args:
        texts_with_score: [[text, score, model_id], ...]
    """
    model_stats = analyze_model_performance(texts_with_score)
    st.markdown("### 模型表现分析")
    # 计算需要多少列
    num_models = len(model_stats)
    cols = st.columns(num_models)
    
    # 为每个模型创建一列
    for idx, (model_id, stats) in enumerate(model_stats.items()):
        model_color = get_model_color(model_id)
        cols[idx].markdown(f"""
        <div style="padding: 10px; border-top: 5px solid {model_color}; border-radius: 5px; background-color: #f8f9fa; height: 100%;">
            <div style="text-align: center; margin-bottom: 10px;">
                <strong style="font-size: 1.1em;">Model {model_id}</strong>
            </div>
            <div style="font-size: 0.9em;">
                • 回复数量: {stats['count']}<br>
                • 平均分: {stats['avg_score']:.2f}<br>
                • 最高分: {stats['max_score']:.2f}<br>
                • Top-5占比: {stats['top_5_ratio']:.2%}<br>
                • Top-10占比: {stats['top_10_ratio']:.2%}<br>
                • Top-20占比: {stats['top_20_ratio']:.2%}<br>
                • Top-25%占比: {stats['top_25%_ratio']:.2%}<br>
                • Top-50%占比: {stats['top_50%_ratio']:.2%}<br>
            </div>
        </div>
        """, unsafe_allow_html=True)

    st.markdown("""
    <style>
    .elo-container {
        margin: 10px 0;
    }
    .elo-item {
        padding: 10px;
        border-radius: 5px;
        margin: 5px 0;
        background-color: #f5f5f5;
    }
    .elo-header {
        display: flex;
        justify-content: space-between;
        margin-bottom: 5px;
    }
    .model-tag {
        padding: 2px 8px;
        border-radius: 3px;
        font-size: 0.9em;
        color: white;
    }
    .elo-score {
        color: #666;
        font-weight: bold;
    }
    .elo-text {
        color: #333;
        font-size: 0.95em;
    }
    </style>
    """, unsafe_allow_html=True)
    
    for text, score, model_id in texts_with_score:
        model_color = get_model_color(model_id)
        st.markdown(f"""
        <div class="elo-container">
            <div class="elo-item">
                <div class="elo-header">
                    <span class="model-tag" style="background-color: {model_color};">Model {model_id}</span>
                    <span class="elo-score">{score:.2f}</span>
                </div>
                <div class="elo-text">{text}</div>
            </div>
        </div>
        """, unsafe_allow_html=True)

# @st.cache_data
def analyze_model_performance(texts_with_score):
    """
    分析模型表现优势
    """
    model_stats = {}
    total_items = len(texts_with_score)
    
    sorted_items = sorted(texts_with_score, key=lambda x: x[1], reverse=True)
    
    for text, score, model_id in texts_with_score:
        if model_id not in model_stats:
            model_stats[model_id] = {
                'scores': [],
                'count': 0,
                'top_5_count': 0,
                'top_10_count': 0,
                'top_20_count': 0,
                'top_25%_count': 0,
                'top_50%_count': 0,
            }
        model_stats[model_id]['scores'].append(score)
        model_stats[model_id]['count'] += 1
    
    # 统计Top-5和Top-10
    for i, (_, score, model_id) in enumerate(sorted_items):
        if i < 5:
            model_stats[model_id]['top_5_count'] += 1
        if i < 10:
            model_stats[model_id]['top_10_count'] += 1
        if i < 20:
            model_stats[model_id]['top_20_count'] += 1
        if i < len(sorted_items) * 0.25:
            model_stats[model_id]['top_25%_count'] += 1
        if i < len(sorted_items) * 0.5:
            model_stats[model_id]['top_50%_count'] += 1
    
    # 计算统计指标
    for model_id in model_stats:
        stats = model_stats[model_id]
        scores = stats['scores']
        stats['avg_score'] = sum(scores) / len(scores)
        stats['max_score'] = max(scores)
        stats['top_5_ratio'] = stats['top_5_count'] / 5
        stats['top_10_ratio'] = stats['top_10_count'] / 10
        stats['top_20_ratio'] = stats['top_20_count'] / 20
        stats['top_25%_ratio'] = stats['top_25%_count'] / len(sorted_items) * 0.25
        stats['top_50%_ratio'] = stats['top_50%_count'] / len(sorted_items) * 0.5
    
    return model_stats

def render_elo_results(texts_with_score):
    st.markdown("""
    <style>
    .elo-item {
        display: flex;
        justify-content: space-between;
        align-items: center;
        padding: 8px 0;
        border-bottom: 1px solid #eee;
    }
    .elo-text {
        flex: 1;
        margin-right: 15px;
    }
    .elo-score {
        color: #666;
        font-size: 0.9em;
        min-width: 60px;
        text-align: right;
    }
    .score-gap-warning {
        text-align: center;
        color: #ff4b4b;
        font-size: 0.85em;
        padding: 5px 0;
        font-style: italic;
        background-color: #fff8f8;
        border-radius: 4px;
        margin: 5px 0;
    }
    </style>
    """, unsafe_allow_html=True)
    
    score_gap = 50
    score_merge = 0
    ranks = texts_with_score
    if not ranks:
        return
    
    # 对所有结果进行分组，分差小于等于5分的归为一组
    score_groups = []
    current_group = [ranks[0]]
    
    for i in range(1, len(ranks)):
        prev_score = current_group[0][1]
        current_score = ranks[i][1]
        
        if prev_score - current_score <= score_merge:
            # 分数差不大，加入当前组
            current_group.append(ranks[i])
        else:
            # 分数差大，完成当前组并创建新组
            score_groups.append(current_group)
            current_group = [ranks[i]]
    
    # 添加最后一个组
    if current_group:
        score_groups.append(current_group)
    
    # 显示第一个组的第一个结果
    first_text, first_score, first_model_id = score_groups[0][0]
    st.markdown(f"""
    <div class="elo-item">
        <div class="elo-text">{first_text}</div>
        <div class="elo-score">[{first_model_id}] {round(first_score, 1)}</div>
    </div>
    """, unsafe_allow_html=True)
    
    # 处理第一组中的其余结果（如果有）
    if len(score_groups[0]) > 1:
        with st.expander(f"查看相似分数的其他结果 (共{len(score_groups[0])-1}项)"):
            for i in range(1, len(score_groups[0])):
                text, score, model_id = score_groups[0][i]
                st.markdown(f"""
                <div class="elo-item">
                    <div class="elo-text">{text}</div>
                    <div class="elo-score">[{model_id}] {round(score, 1)}</div>
                </div>
                """, unsafe_allow_html=True)
    
    # 处理其余组
    for group_idx, group in enumerate(score_groups[1:], 1):
        # 显示组间的分数差距警告
        prev_group_last_score = score_groups[group_idx-1][-1][1]
        current_group_first_score = group[0][1]
        score_diff = prev_group_last_score - current_group_first_score
        
        if score_diff > score_gap:
            st.markdown(f"""
            <div class="score-gap-warning">
                ⚠️ 分数差距较大 (相差{round(score_diff, 1)}分)
            </div>
            """, unsafe_allow_html=True)
        
        # 显示当前组的第一个结果
        text, score, model_id = group[0]
        st.markdown(f"""
        <div class="elo-item">
            <div class="elo-text">{text}</div>
            <div class="elo-score">[{model_id}] {round(score, 1)}</div>
        </div>
        """, unsafe_allow_html=True)
        
        # 处理当前组中的其余结果（如果有）
        if len(group) > 1:
            with st.expander(f"查看相似分数的其他结果 (共{len(group)-1}项)"):
                for i in range(1, len(group)):
                    text, score, model_id = group[i]
                    st.markdown(f"""
                    <div class="elo-item">
                        <div class="elo-text">{text}</div>
                        <div class="elo-score">[{model_id}] {round(score, 1)}</div>
                    </div>
                    """, unsafe_allow_html=True)

# @st.cache_data
def auto_render_msc_by_order_id(order_id, msg_idx=None):
    backend_base_url = "http://127.0.0.1:8031/"
    resp = requests.get(backend_base_url + f"/api/messages/{order_id}")
    rsp_json = resp.json()
    order_msg = rsp_json['result']
    # st.write(order_msg)
    if msg_idx:
        order_msg = order_msg[:msg_idx]
    render_msc_dict(order_msg, auto_translate=True)


def cache_input_by_ip(label, default_value=None):
    # label: 显示在前端的label名称
    ip = get_remote_ip()
    if not ip:
        st.warning("not get user ip")
    ip = str(ip)
    cache_label = str(label) + str(ip)
    default_val = default_value or get_val_history_choose(cache_label)
    val = st.text_input(label, value=default_val)
    if val != default_val:
        store_val_history_choose(cache_label, val)
    print("ip: {}, input: {}".format(ip, val))
    return val


def cache_text_area(**kwargs):
    label = kwargs.get("label", "")
    ip = get_remote_ip()
    if not ip:
        st.warning("not get user ip")
    ip = str(ip)

    cache_label = str(label) + str(ip)
    cache_val = get_val_history_choose(cache_label)
    if cache_val:
        kwargs["value"] = cache_val
    default_val = kwargs.get("value", cache_val)
    val = st.text_area(**kwargs)
    if val != cache_val:
        store_val_history_choose(cache_label, val)
    return val



def render_text_with_score(score, text):
    score = float(score)
    if score < 0.2:
        color = "#ffaaa5"  # 红色
    elif 0.2 <= score < 0.7:
        color = "#fdffab"  # 黄色
    else:
        color = "#a8e6cf"  # 绿色

    html = f"""
    <div>
        <div style='background-color: {color}; margin: 3px; padding: 10px; border-radius: 6px; position: relative;'>
            <div style='position: absolute; top: 5px; right: 10px; font-size: 0.8em; color: #666;'>{score:.4f}</div>
            <div style='margin-top: 15px; font-size: 1em;'>{text}</div>
        </div>
    </div>
    """

    st.markdown(html, unsafe_allow_html=True)


def render_text_by_rerank_resp(texts, ranked_idx, ranked_score):
    groups = []
    for ridx, rscore in zip(ranked_idx, ranked_score):
        groups.append((rscore, texts[int(ridx)]))
    groups.sort(key=lambda x: x[0], reverse=True)
    for rscore, rtetxt in groups:
        render_text_with_score(rscore, rtetxt)


def multiselect_with_cache(label, options, default, **kwargs):
    ip = get_remote_ip()
    if not ip:
        st.warning("not get user ip")
    ip = str(ip)
    options_sorted = sorted(options)
    cache_label = str(label) + str(ip) + str(options_sorted)
    cache_val = get_val_history_choose(cache_label)
    if not cache_val:
        cache_val = default
    val = st.multiselect(label, options, default=cache_val, **kwargs)
    if val != cache_val:
        store_val_history_choose(cache_label, val)
    return val

@st.cache_data
def get_order_msc_dict(order_id):
    backend_base_url = "http://127.0.0.1:8031/"
    resp = requests.get(backend_base_url + f"/api/messages/{order_id}")
    if resp.status_code == 404:
        st.error("订单不存在")
        st.stop()
    rsp_json = resp.json()
    msc_dict = rsp_json['result']
    return msc_dict

def render_custom_buttons(buttons, button_type="secondary"):
    """
    渲染符合 Streamlit 官方设计规范的自定义按钮组
    
    Args:
        buttons: 按钮列表，每个按钮为 dict，包含:
            - url: 链接地址
            - text: 按钮文本
            - icon: 可选图标 emoji
            - type: 可选按钮类型，覆盖全局设置 ("primary" | "secondary" | "tertiary")
        button_type: 默认按钮类型 ("primary" | "secondary" | "tertiary")
    
    Example:
        render_custom_buttons([
            {"url": "https://example.com", "text": "示例链接", "icon": "🔗", "type": "primary"},
            {"url": "https://docs.com", "text": "文档", "icon": "📋"}
        ])
    """
    if not buttons:
        return
    
    # 构建按钮HTML
    button_html = ""
    for button in buttons:
        url = button.get("url", "#")
        text = button.get("text", "按钮")
        icon = button.get("icon", "")
        btn_type = button.get("type", button_type)
        
        # 如果有图标，在文本前添加图标和空格
        display_text = f"{icon} {text}" if icon else text
        
        button_html += f'<a href="{url}" target="_blank" class="streamlit-button streamlit-button-{btn_type}">{display_text}</a>\n        '
    
    st.markdown(
        f"""
        <style>
        /* Streamlit 主题兼容的按钮样式 */
        .streamlit-button {{
            display: inline-block;
            margin-right: 12px;
            margin-bottom: 8px;
            text-decoration: none !important;
            padding: 0.375rem 1rem;
            font-family: var(--font, "Source Sans Pro", sans-serif);
            font-size: 0.875rem;
            font-weight: 400;
            line-height: 1.5;
            border-radius: var(--border-radius, 0.375rem);
            border: 1px solid;
            cursor: pointer;
            transition: all 0.15s ease-in-out;
            text-align: center;
            vertical-align: middle;
            white-space: nowrap;
            user-select: none;
        }}
        
        /* Primary 按钮样式 */
        .streamlit-button-primary {{
            background-color: var(--primary-color, #ff4b4b);
            border-color: var(--primary-color, #ff4b4b);
            color: white !important;
        }}
        .streamlit-button-primary:hover {{
            background-color: var(--primary-color-dark, #e03a3a);
            border-color: var(--primary-color-dark, #e03a3a);
            color: white !important;
            text-decoration: none !important;
            transform: translateY(-1px);
            box-shadow: 0 4px 8px rgba(255, 75, 75, 0.25);
        }}
        
        /* Secondary 按钮样式 */
        .streamlit-button-secondary {{
            background-color: var(--background-color, #ffffff);
            border-color: var(--border-color, #d1d5db);
            color: var(--text-color, #262730) !important;
        }}
        .streamlit-button-secondary:hover {{
            background-color: var(--secondary-background-color, #f8f9fa);
            border-color: var(--primary-color, #ff4b4b);
            color: var(--primary-color, #ff4b4b) !important;
            text-decoration: none !important;
            transform: translateY(-1px);
            box-shadow: 0 2px 4px rgba(0, 0, 0, 0.1);
        }}
        
        /* Tertiary 按钮样式 */
        .streamlit-button-tertiary {{
            background-color: transparent;
            border-color: transparent;
            color: var(--text-color, #262730) !important;
            padding: 0.375rem 0.75rem;
        }}
        .streamlit-button-tertiary:hover {{
            background-color: var(--secondary-background-color, #f8f9fa);
            border-color: transparent;
            color: var(--primary-color, #ff4b4b) !important;
            text-decoration: none !important;
        }}
        
        /* 链接状态重置 */
        .streamlit-button:link,
        .streamlit-button:visited {{
            text-decoration: none !important;
        }}
        
        .streamlit-button:active {{
            transform: translateY(0);
        }}
        
        /* 深色主题适配 */
        @media (prefers-color-scheme: dark) {{
            .streamlit-button-secondary {{
                background-color: var(--background-color, #0e1117);
                border-color: var(--border-color, #464853);
                color: var(--text-color, #fafafa) !important;
            }}
            .streamlit-button-secondary:hover {{
                background-color: var(--secondary-background-color, #262730);
            }}
            .streamlit-button-tertiary {{
                color: var(--text-color, #fafafa) !important;
            }}
            .streamlit-button-tertiary:hover {{
                background-color: var(--secondary-background-color, #262730);
            }}
        }}
        
        /* Streamlit 主题变量回退值设置 */
        :root {{
            --primary-color: #ff4b4b;
            --primary-color-dark: #e03a3a;
            --background-color: #ffffff;
            --secondary-background-color: #f8f9fa;
            --text-color: #262730;
            --border-color: #d1d5db;
            --border-radius: 0.375rem;
            --font: "Source Sans Pro", sans-serif;
        }}
        
        [data-theme="dark"] {{
            --background-color: #0e1117;
            --secondary-background-color: #262730;
            --text-color: #fafafa;
            --border-color: #464853;
        }}
        </style>

        {button_html}
        """,
        unsafe_allow_html=True
    )


if __name__ == "__main__":
    pass
    # data = json.load(open("/tmp/gpt_eval.json.tmp"))
    # render_gpt_eval(data[1]['gpt_eval']['gpt_detail'])
    # render_copy_to_clipboard("hello")
    # dd = {"a": {"b": {"c": 1}}}
    # print(get_value_by_dict_path(dd, "a.b"))
    # print(get_value_by_dict_path(dd, "a.c"))
    # print(get_value_by_dict_path(dd, "a.b.c"))
    # print(get_value_by_dict_path(dd, "a.b.c>0"))
    # print(get_value_by_dict_path(dd, "a.b.c<1"))
    # dd = {"a": 0.3}
    # print(get_value_by_dict_path_list(dd, "a"))
    # print(get_value_by_dict_path_list(dd, "a>0"))
    # print(get_value_by_dict_path_list(dd, "a<1"))
    # print(batch_translate_v2(["hello", "world"], from_lang="en", target="zh"))