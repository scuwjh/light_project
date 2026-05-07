import os
import streamlit as st
import collections
import json

from pytools import streamlit_utils
st.set_page_config(layout="wide")

st.title("Check empathy sentence")

ll, rr = st.columns(2)

data = streamlit_utils.load_data("./tmp/find_empathy_sentence_with_context.jsonl.0423")

idx = st.selectbox("idx", options=range(len(data)), index=0)

st.divider()
item = data[idx]
left, right = st.columns(2)
with left:
    streamlit_utils.render_msc_dict(item['msc_dict'], auto_translate=True, show_idx=True)

with right:
    st.write(item['res'][0])
    with st.expander("thinking"):
        st.write(item['res'][1])