import streamlit as st

from pytools import streamlit_utils
st.set_page_config(layout="wide")

st.header("predict rank 不同模型对比")

st.code("""
对比模型A和模型B在不同回复下的差异
1. 评级差异: 某个模型在某一个策略上评级完全相反，看哪个模型对。
2. TOP 1 差异：某个模型在TOP 1 上的策略idx不同，看哪个模型对。
结果需要手动统计一下。
同时记录一下当前是否有某些策略思路有没有覆盖到。
""")

data = streamlit_utils.load_data("./tmp/es_predict_diff_llm_rank.infos.jsonl")
item = streamlit_utils.choose_item_from_list_by_select_idx(data, key='select_idx')


left, mid, right = st.columns(3)

with left:
    streamlit_utils.render_msc_dict(item['msc_dict'], show_idx=True)
    with st.expander("msc_dict"):
        st.code(item['msc_dict'])

with mid:
    st.subheader("多个回复策略")
    for idx, i in enumerate(item['strategy_lines']):
        if "next_strategy" in i:
            del i['next_strategy']
        st.write(f"{idx}")
        st.write(i)
        st.divider()


with right:
    for i in item['infos']:
        st.write(i)
        st.divider()
    
    with st.expander("模型A B 原始输出"):
        st.write("### 模型A 原始输出")
        st.write(item['res'])
        st.write("### 模型B 原始输出")
        st.write(item['oss_res'])

