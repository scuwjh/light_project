import streamlit as st
import pandas as pd
import os

from pytools import streamlit_utils
from easydict import EasyDict as edict
import logging

import json
import collections
import datetime
import requests
backend_base_url = "http://127.0.0.1:8031/"

from pytools import psychic_tool

st.set_page_config(layout="wide")

if "is_login" not in st.session_state:
    st.session_state['is_login'] = False

def login():
    if "user" not in st.session_state:
        name = st.text_input("输入用户名")
        if name :
            st.session_state['user'] = name
            st.session_state['is_login'] = True

    if "user" in st.session_state:
        st.write("当前用户", st.session_state['user'])
    else:
        st.write("请先登录")

@st.cache_data(ttl=60)
def reload_filter_sql(conds, begin_time, end_time, cond2val, textsearch, textsearch_area):
    req = dict(
        user=st.session_state.get('user', ''),
        conds=conds,
        begin_time=begin_time,
        end_time=end_time,
        cond2val=cond2val,
        textsearch=textsearch,
        textsearch_area=textsearch_area,
    )
    print(f"reload_filter_sql: {req}")
    resp = requests.post(backend_base_url + "condition", json=req)
    if resp.status_code != 200:
        st.error(f"获取条件失败: {resp.text}")
    return resp.json()

def check_healthy():
    try:
        resp = requests.get(backend_base_url + "healthy")
        if resp.status_code != 200:
            st.error("数据服务器可能在重启，稍等一会就好")
            st.stop()
    except Exception as e:
        st.error("数据服务器可能在重启，稍等一会就好")
        st.stop()

def render_metrics(order_ids):
    
    group_size = st.radio("选择时间粒度", ["day", "week", "month", "all"])
    show_diff = st.radio("展示真人机器人差距", [False, True])
    res = requests.post(backend_base_url + "metrics", json=dict(order_ids=order_ids, group_size=group_size))
    if res.status_code != 200:
        st.error("获取指标失败")
        st.stop()
    metrics = res.json()
    human_date2metrics, ai_date2metrics = metrics['human_date2metrics'], metrics['ai_date2metrics']
    st.header("Metrics Table")
    metrics_data = []

    # Prepare data for human and AI metrics
    dates = sorted(human_date2metrics.keys(), reverse=True)
    for metric in ai_date2metrics[next(iter(ai_date2metrics))]:
        human_row = ["顾问", metric]
        ai_row = ["机器人", metric]
        diff_row = ["差距", metric]
        for date in dates:
            human_value = human_date2metrics[date].get(metric, 0)
            ai_value = ai_date2metrics[date].get(metric, 0)
            diff_value = ai_value - human_value

            if human_value < 1:
                human_value = f"{human_value:.2%}"
            if ai_value < 1:
                ai_value = f"{ai_value:.2%}"
            if abs(diff_value) < 1:
                diff_value = f"{diff_value:.2%}"

            human_row.append(human_value)
            ai_row.append(ai_value)
            diff_row.append(diff_value)

        metrics_data.append(human_row)
        metrics_data.append(ai_row)
        if show_diff:
            metrics_data.append(diff_row)

    # Define column headers
    columns = ["Role", "Metric"] + dates

    # Create DataFrame and set styles
    df = pd.DataFrame(metrics_data, columns=columns)
    base = 3 if show_diff else 2
    df_style = df.style.apply(
        lambda x: [
            "background-color: #b1d1e1; color: #2b2d37"
            if x.name % base == 0
            else "background-color: #a9e789; color: #2b2d37"
            if x.name % base == 1
            else "background-color: #f0c02c; color: #2b2d37"
        ]
        * len(x),
        axis=1,
    )

    st.dataframe(df_style.hide(axis='index'))

    # Add line charts for each metric
    st.header("Metrics Line Charts")
    st.divider()

    colors = [['#2d7cec', '#e08306'], ['#58a548', '#2d7cec'], ['#e08306', '#58a548']]

    cols = st.columns(3)  # Create three columns for layout
    for idx, metric in enumerate(ai_date2metrics[next(iter(ai_date2metrics))]):
        with cols[idx % 3]:  # Place each chart in one of the three columns
            st.subheader(f"{metric}")
            human_values = [human_date2metrics[date].get(metric, 0) for date in dates]
            ai_values = [ai_date2metrics[date].get(metric, 0) for date in dates]
            
            # Create a DataFrame for the line chart
            line_chart_data = pd.DataFrame({
                'Date': dates,
                '顾问': human_values,
                '机器人': ai_values
            })
            
            # Plot line chart
            st.line_chart(line_chart_data.set_index('Date'), use_container_width=True, color=colors[idx % len(colors)])
        
        # Add a horizontal line after every third chart
        if (idx + 1) % 3 == 0:
            st.markdown("---")

    st.stop()

def appear_msg_in_time_interval(msc_dict, time_begin, time_end):
    for i in msc_dict:
        if i['ts_ms'] >= time_begin and i['ts_ms'] <= time_end:
            return True
    return False

def show_order():

    st.title("订单筛选")
    check_healthy()
    st.info("更新: 只支持查看最近1个月的订单")

    be_left, be_right = st.columns((4,4))
    if "filter_sql" not in st.session_state:
        st.session_state["filter_sql"] = ""

    with be_left:
        text = streamlit_utils.cache_input_by_ip("输入筛选项")
        if text:
            st.session_state['filter_sql'] = text


        # use_utc_0 = st.radio("选择时间范围", ["本地时间", "UTC时间"]) == "UTC时间"
        begin_time, end_time = streamlit_utils.choose_time(use_utc_0=True)
        if begin_time and end_time:
            begin_time_ms = int(begin_time.timestamp()) * 1000
            end_time_ms = int(end_time.timestamp()) * 1000
        else:
            begin_time_ms = 0
            end_time_ms = 0

        spec_order_id = st.text_input("直接输入order_id")
        st.session_state['spec_order_id'] = spec_order_id

        lll,rrr = st.columns((6,4))
        if "text_search" not in st.session_state:
            st.session_state['text_search'] = ""
        if "text_search_area" not in st.session_state:
            st.session_state['text_search_area'] = "all"

        with lll:
            text_search = st.text_input("输入搜索关键词")
            st.session_state['text_search'] = text_search
        with rrr:
            ares = st.radio("搜索范围", ["all", "easy", "order"])
            st.session_state['text_search_area'] = ares

    with be_right:
        if "choose_items" not in st.session_state:
            st.session_state['choose_items'] = []

        choose_items = []
        if "cond2val" not in st.session_state:
            st.session_state['cond2val'] = {}

        filter_sql = st.session_state.get("filter_sql", "")

        filter_resp = reload_filter_sql(filter_sql, begin_time_ms, end_time_ms, st.session_state['cond2val'], st.session_state['text_search'], st.session_state['text_search_area'])
        cond2val = {}
        for choice_item in filter_resp['condition']:
            choice_item = edict(choice_item)
            values = [f"{i.val} [{i.count} / {i.precent:.2%}]" for i in choice_item.items]
            has_score_sum = 0
            for k in choice_item.items:
                if k.val != "?":
                    has_score_sum += k.count

            val = st.selectbox(f"选择 {choice_item.name} 的值, 共 {len(values)} 类, 非空值总样本: {has_score_sum}", values)
            choose_items.append(dict(name=choice_item.name, val=val.split("[")[0].strip()))
            cond2val[choose_items[-1]['name']] = choose_items[-1]['val']

        if choose_items != st.session_state['choose_items']:
            st.session_state['choose_items'] = choose_items

        if cond2val != st.session_state['cond2val']:
            st.session_state['cond2val'] = cond2val
            st.rerun()

    streamlit_utils.render_custom_buttons([
        {"url": "https://lightweight.feishu.cn/wiki/HdRgw52jFiYqCbkddg4cqqG6ntf", "text": "支持的搜索项", "icon": "📋"},
        {"url": "http://192.168.12.226:8922/", "text": "数据对比分析", "icon": "📊"}
    ])

    if "all_keys" not in st.session_state:
        st.session_state['all_keys'] = []

    all_keys = filter_resp['order_ids']
    st.session_state['all_keys'] = all_keys

    if "spec_order_id" in st.session_state and st.session_state['spec_order_id']:
        all_keys = [st.session_state['spec_order_id']]
    else:
        all_keys = st.session_state['all_keys']

    if not all_keys:
        st.header("未查询到订单")
        st.stop()

    all_keys.sort(key=lambda x: int(x.split("_")[-1]), reverse=True)
    with st.expander("查看当前筛选出的所有订单ID (前200个)"):
        st.code(all_keys[:200])

    # all_user_ids = list(set([i.split("_")[0] for i in all_keys]))
    # with st.expander(f"查看当前筛选出的所有用户ID ({len(all_user_ids)} 个)"):
    #     st.code(all_user_ids[:200])

    def ts_ms2str(ts_ms):
        return datetime.datetime.fromtimestamp(ts_ms / 1000).strftime("%Y-%m-%d %H:%M:%S")

    all_keys = [f"[{idx}] | {ts_ms2str(int(i.split('_')[-1]))} | {i}" for idx, i in enumerate(all_keys)]

    # show_metrice = st.toggle("显示指标数据")
    # if show_metrice:
    #     render_metrics(filter_resp["order_ids"])
    #     st.stop()

    # order_id = st.selectbox(f"选择order_id, 可选数量: {len(all_keys)}", all_keys)
    order_id = streamlit_utils.choose_from_list(all_keys, key="order_id", name='order_id')
    order_id = (order_id.split("|")[-1] if "|" in order_id else order_id).strip()
    st.query_params.order_id = order_id


    left, right = st.columns(2)

    with left:
        order_attr = requests.get(backend_base_url + f"order_attrs/{order_id}").json()
        resp = requests.get(backend_base_url + f"/api/messages/{order_id}")
        if resp.status_code == 404:
            st.error("订单不存在")
            st.stop()

        rsp_json = resp.json()
        order_msg = rsp_json['result']
        is_last_order = rsp_json['is_last_order']
        if is_last_order and len(rsp_json['order_ids']) > 1:
            st.error("这不是用户的最后一个订单!")
            with st.expander("查看用户的其他订单"):
                st.write(rsp_json['order_ids'])


        order_msc = [[i['from_user'], i['text'], i['ts_ms']] for i in order_msg if not i['is_easy']]
        easy_msc = [[i['from_user'], i['text'], i['ts_ms']] for i in order_msg if i['is_easy']]
        if not order_msc:
            st.write("订单没有任何订单消息")
            st.stop()


        st.write("下面的时间都是 UTC+0 时区的时间, 与grafana一致")
        st.code(order_id)

        if "timelines" in order_attr:
            time_lines = sorted([i for i in order_attr['timelines'] if i['ts_ms']], key=lambda x: x['ts_ms'])
        else:
            time_lines = []

        exteral_msg_in_order = []
        exteral_msg_in_easy = []


        for idx, i in enumerate(order_attr['purchase_record']):
            msg = "首次充值(消息可能截止到这里)" if idx == 0 else "充值"
            event_ts_ms = i['created_at']
            if i.get("is_refund", 0) != 0:
                msg += " [已退款]"
            threshold = max(order_msc[-1][-1], time_lines[-1]['ts_ms']) if time_lines else order_msc[-1][-1]
            if event_ts_ms <= threshold:
                target_msg_list = exteral_msg_in_order
            else:
                target_msg_list = exteral_msg_in_easy

            time_end, time_begin = event_ts_ms, target_msg_list[-1][1] if target_msg_list else event_ts_ms
            if not target_msg_list:
                target_msg_list.append([msg, event_ts_ms])
            elif msg == target_msg_list[-1][0].split(" X", 1)[0] and not appear_msg_in_time_interval(order_msg, time_begin, time_end):
                raw_msg = target_msg_list[-1][0].split(" X", 1)[0]
                try:
                    count = int(target_msg_list[-1][0].split(" X", 1)[1])
                except:
                    count = 1
                target_msg_list[-1][0] = f"{raw_msg} X {count+1}"
            else:
                target_msg_list.append([msg, event_ts_ms])
        
        for i in time_lines:
            if not i['ts_ms']:
                continue
            exteral_msg_in_order.append([i['text'], i['ts_ms']])
        
        if order_msc[-1][-1] - order_msc[0][-1] > 1000 * 60 * 3:
            exteral_msg_in_order.append(["订单达到3分钟", order_msc[0][-1] + 1000 * 60 * 3])
        sentence2label = order_attr['sentence2label']
        for idx, i in enumerate(order_msc):
            if i[1] not in sentence2label:
                sentence2label[i[1]] = f"{idx}"
            else:
                sentence2label[i[1]]+= (f", {idx}")

        for text, model_id in order_attr.get('text_events', {}).items():
            if text in sentence2label:
                sentence2label[text] += f", [{model_id}]"
            else:
                sentence2label[text] = f"[{model_id}]"

        st.subheader("order msc")
        streamlit_utils.render_msc(order_msc, auto_translate=True, exteral_msg=exteral_msg_in_order, text2note=sentence2label)
        st.subheader("easy msc")
        ai_easy2tags = {i['text']: i.get('role', '') for i in order_msg if i['is_easy'] and 'role' in i}
        streamlit_utils.render_msc(easy_msc, auto_translate=True, exteral_msg=exteral_msg_in_easy, text2note=ai_easy2tags)

    log_gpt_map = {
        "psy-l3.1-8b.full.dpo.v6.3.b.08.e1": "371",
        "psy-l3.1-8b.full.dpo.b.05.v5.3.llama8b.ft255.0224.lr2.e2.W8A8-Dynamic-Per-Token": "278",
        "psy-l3.1-8b.full.dpo.v8.3.m411.e1": "422",
    }
    with right:
        attr = order_attr
        keys = ['ai', 'product', 'ticktime', 
                'total_cost', 'ord_type', 'order_price',
                'gpt_score', 'country', 'channel'
                ]
        metrics = []
        for key in keys:
            val = streamlit_utils.get_value_by_dict_path(attr, key)
            if key in ['total_cost']:
                val = round(float(val), 1)
            if key == "log.gpt":
                val = log_gpt_map.get(val, val)
            metrics.append([key, val])
        streamlit_utils.render_metrics_auto(metrics)

        st.write("### ab_test")
        ab_test_values = attr.get("ab_test", {})
        metrics = []
        for key in ab_test_values:
            val = ab_test_values[key]
            metrics.append([key, val])
        streamlit_utils.render_metrics_auto(metrics)

        gpt_detail = eval(order_attr.get("gpt_eval", "{}")).get("gpt_detail", {})
        if gpt_detail:
            streamlit_utils.render_gpt_eval(gpt_detail)
        else:
            st.write("未查询到gpt打分")

        gpt_add_detail = order_attr.get("gpt_add_results", [])
        if gpt_add_detail:
            with st.expander("gpt 补充打分"):
                for i in gpt_add_detail:
                    st.write(i)

        with st.expander("order attr"):
            st.write(order_attr)

        with st.expander("msc_dict"):
            st.write(order_msg)

        with st.expander("msc_prompt"):
            prompt = psychic_tool.build_xml_prompt_by_msc_dict(order_msg)
            st.code(prompt)

        with st.expander("show_summary"):
            resp = requests.get(backend_base_url + f"summary/{order_id}")
            if resp.status_code == 404:
                st.error("订单summary不存在")
            else:
                summary_resp = resp.json()
                st.write("### problem")
                st.write(summary_resp['user_profile']['problem'])
                st.write("### 完整summary")
                st.write(summary_resp)

        if "ruq_score" in filter_sql:
            with st.expander("pi reply_user_question think", expanded=True):
                st.write(order_attr.get("ruq_think", {}))

        if "before_reading_score" in filter_sql:
            with st.expander("before_reading_think", expanded=True):
                st.write(order_attr.get("before_reading_think", {}))
        
        if 'ruq_v2' in filter_sql:
            with st.expander("ruq_v2_results", expanded=True):
                st.write(order_attr.get("ruq_v2_raw", {}))
                st.write(order_attr.get("ruq_v2_think", {}))


pg = st.navigation([
    # st.Page(gpt_eval_page, title="gpt自动评分"),
    st.Page(show_order, title="订单筛选"),
    # st.Page(login, title="登录" if not st.session_state['is_login'] else f"已登录 : {st.session_state['user']}"),
])

if __name__ == "__main__":
    pg.run()
