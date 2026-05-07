import collections
import streamlit as st
from pytools import streamlit_utils

st.set_page_config(page_title="Router Results Demo", layout="wide")



def page1():
    file_path = streamlit_utils.select_file_from_path("./tmp", 'router_results')

    data = streamlit_utils.load_data(file_path)

    item = streamlit_utils.choose_item_from_list_by_select_idx(data)
    left, right = st.columns(2)

    def build_msc_prompt(item):
        msc = ""
        for msg in item['history']:
            role = 'User' if msg['from_user'] else 'Advisor'
            msc += f"{role}: {msg['text']}\n"
        msc += '-'*10 + '\n'
        msc += 'model output: ' + item['final_response']
        return msc

    with left:
        streamlit_utils.render_msc_dict(item['history'])

    show_key = ['selected_expert', 'router_output', 'is_forced_routing', 'order_id', 'final_response', 'expected_output']

    with right:
        for key in show_key:
            if key in item:
                st.write(f"{key}: {item[key]}")
        with st.expander("show raw history"):
            st.code(build_msc_prompt(item))

def page2():
    file_path = "./tmp/prompt_compare.jsonl"
    data = streamlit_utils.load_data(file_path)
    key2items = collections.defaultdict(list)
    for item in data:
        key = str(item['history'])
        key2items[key].append(item)
    idx = streamlit_utils.choose_from_list(list(range(len(key2items))))
    key = list(key2items.keys())[idx]

    def build_msc_prompt(items):
        msc = ""
        for msg in items[0]['history']:
            role = 'User' if msg['from_user'] else 'Advisor'
            msc += f"{role}: {msg['text']}\n"
        msc += '-'*10 + '\n'
        for item in items:
            msc += 'model output: ' + item['final_response']
        return msc

    items = key2items[key]
    left, right = st.columns(2)
    with left:
        streamlit_utils.render_msc_dict(items[0]['history'])
        st.code(f"{items[0]['order_id']}")
        with st.expander("show raw history"):
            st.code(build_msc_prompt(items))

    show_key = ['selected_expert', 'router_output', 'final_response',]

    with right:
        for item in items:
            for key in show_key:
                if key not in item:
                    continue
                if key != 'final_response123':
                    st.write(f"{key}: {item[key]}")
                else:
                    st.code(item[key])
            st.divider()

navi = st.navigation([
    st.Page(page1, title="Router Results"),
    st.Page(page2, title="Prompt Compare"),
])


if __name__ == '__main__':
    navi.run()