import streamlit as st
import collections

from pytools import streamlit_utils
st.set_page_config(layout="wide")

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
    import datetime
    delta = datetime.timedelta(milliseconds=duration_ms)
    return format_timedelta(delta)

st.title("Check Is AI")

ll, rr = st.columns(2)

with ll:

    file = st.selectbox("file", options=["216", "217"], index=0)
    if file == "216":
        data = streamlit_utils.load_data("./data/is_ai_data_step5_216.jsonl", type="jsonl")
    else:
        data = streamlit_utils.load_data("./data/is_ai_data_step5_217.jsonl", type="jsonl")
    idx = st.selectbox("idx", options=range(len(data)), index=0)

if 'global_idx2ok' not in st.session_state:
    st.session_state.global_idx2ok = {}
global_idx2ok = st.session_state.global_idx2ok
with rr:
    st.write("统计情况")
    st.success("正确数量: " + str(len([k for k, v in global_idx2ok.items() if v])))
    st.error("错误数量: " + str(len([k for k, v in global_idx2ok.items() if not v])))


st.divider()
item = data[idx]
left, right = st.columns(2)
with left:
    streamlit_utils.render_msc(item['context_msc'], auto_translate=True)
    st.info("passed: " + format_duration(item['info']['duration_ms']))

with right:
    for pair_idx, pair in enumerate(item['dpo_pairs']):
        st.write("chosen")
        st.success(pair['chosen'])
        st.write("reject")
        st.error(pair['reject'])
        global_idx = f"{idx}_{pair_idx}"

        col1, col2 = st.columns(2)
        with col1:
            correct_btn = st.button("正确", key=f"{global_idx}_correct")
        with col2:
            incorrect_btn = st.button("错误", key=f"{global_idx}_incorrect")

        status = global_idx2ok.get(global_idx, '未标记')
        if status is True:
            st.success(f"当前状态: {status}")
        elif status is False:
            st.error(f"当前状态: {status}")
        else:
            st.info(f"当前状态: {status}")
            
        if correct_btn:
            global_idx2ok[global_idx] = True
        elif incorrect_btn:
            global_idx2ok[global_idx] = False
        st.divider()

