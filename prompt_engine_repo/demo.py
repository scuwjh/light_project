import os
import copy
from httpx import stream
import streamlit as st
from pytools import streamlit_utils
from collections import Counter
import collections

st.set_page_config(layout="wide")



def first_strategy_is_ruq(item):
    ruq_labels = ['A2.5', 'A3.1', 'A3.2']
    all_labels = [i['strategy']['Secondary_label'] for i in item['strategys']]
    if any([i in ruq_labels for i in all_labels]):
        return item['strategys'][item['res'][0]['strategy_idx']-1]['strategy']['Secondary_label'] in ruq_labels
    return True

def check_rank_page():
    st.title("回应用户问题")
    st.write("predict 模型，回应用户问题ctx下的preidct 排序")
    path = "/data/shi/gen/reply_user_question_predict_vs.jsonl.done" #v1
    path = "/data/shi/gen/es_predict.ruq_rank_v2.jsonl.done" # v2
    data = streamlit_utils.load_data(path, max_size=1000)
    # only_first_is_ruq = st.radio("是否只看第一个策略是否是回应用户问题", ["是", "否", '全部'])
    # if only_first_is_ruq == "是":
    #     data = [item for item in data if first_strategy_is_ruq(item)]
    # elif only_first_is_ruq == "否":
    #     data = [item for item in data if not first_strategy_is_ruq(item)]

    default_idx = int(st.query_params.get("idx", 0))
    idx = streamlit_utils.choose_from_list(list(range(len(data))), default_val=default_idx, name='idx')
    st.query_params.idx = idx
    item = data[idx]
    st.query_params.path = path

    render_item(item, v2=True)

    
def check_top1_page():

    # data = streamlit_utils.load_data("/data/shi/gen/reply_user_question_predict_vs.jsonl.done", max_size=10000)
    st.write("top1 策略是否是回应用户问题 | 并且被归纳为直接回应")
    path = "/data/shi/gen/reply_user_question_predict_vs.jsonl.done" #v1
    path = "/data/shi/gen/es_predict.ruq_rank_v2.jsonl.done" # v2
    data = streamlit_utils.load_data(path, max_size=1000)
    top1_labels = []

    filter_data = []
    for item in data:
        #     good_case = [i for i in item['res'] if i['response_type'] == 'direct' and i['strategy_grade'] == 'good']
        if not item['res'][0]['response_type'] == 'direct':
            continue
        top1_label = item['strategys'][item['res'][0]['strategy_idx']-1]['strategy']['Secondary_label']
        top1_labels.append(top1_label)
        item['top1_label'] = top1_label
        filter_data.append(item)
    data = filter_data
    
    top1_labels = Counter(top1_labels)
    # st.write(top1_labels)
    target_label = streamlit_utils.choose_from_list(list(top1_labels.keys()), key2count=top1_labels, key='top1_label')
    temp_data = [i for i in data if i['top1_label'] == target_label]
    item = streamlit_utils.choose_item_from_list_by_select_idx(temp_data)
    render_item(item)

def render_item(item, v2=False):
    left, right, rr = st.columns(3)
    with left:
        streamlit_utils.render_msc_dict(item['msc_dict'])

    with right:
        st.subheader("策略排序(这是已经排序好之后的)")
        idxs = [i['strategy_idx'] for i in item['res']]
        strategys = [item['strategys'][i-1] for i in idxs]
        strategys = copy.deepcopy(strategys)
        all_grades = [i['strategy_grade'] for i in item['res']]
        st.write(f"所有策略的grade: {all_grades}")
        if v2:
            response_types = [i['response_type'] for i in item['res']]
            st.write(f"所有策略的回复类型: {response_types}")
        for idx, s in enumerate(strategys):
            del s['desc']
            st.write(f"{idx+1}. {item['res'][idx]['strategy_grade']} | {item['res'][idx]['response_type']}")
            st.write(s)
            st.divider()

    with rr:
        # st.write(item['res'])
        with st.expander("查看模型的think过程"):
            st.write(item['think'])

def strategy_contain_ruq_page():
    data = streamlit_utils.load_data("./tmp/check_not_user_q_ctx_but_ruq_strategy.jsonl")
    val = st.radio("是否只看策略输出了回应用户问题标签但是上下文不是回应用户问题的", ["是", "否", '全部'])
    if val == "是":
        data = [item for item in data if item['is_user_q_ctx']]
    elif val == "否":
        data = [item for item in data if not item['is_user_q_ctx']]
    item = streamlit_utils.choose_item_from_list_by_select_idx(data)
    left, right = st.columns(2)
    with left:
        streamlit_utils.render_msc_dict(item['msc_dict'])

    with right:
        st.subheader("所有的策略")
        for idx, s in enumerate(item['multi_res']):
            st.write(s)
            st.divider()

def check_dpo_v1_data_not_ruq_ctx_page():
    st.write("检查dpo v1 数据中ctx不是回应用户问题的部分, 看选择是否合理")
    data = streamlit_utils.load_data("./tmp/predict_dpo_v1.check_not_ruq_ctx.jsonl")
    default_idx = int(st.query_params.get("idx", 0))
    idx = streamlit_utils.choose_from_list(list(range(len(data))), default_val=default_idx, name='idx')
    st.query_params.idx = idx
    item = data[idx]

    left, right = st.columns(2)
    with left:
        with st.container(height=1200):
            streamlit_utils.render_msc_dict(item['msc_dict'])

    with right:
        st.markdown("#### 所有的策略 | 已经根据模型输出排序过了")
        for _, s in enumerate(item['res']):
            idx = s['strategy_idx']
            st.write(item['lines'][idx])
            del s['strategy_idx']
            st.write(s)
            st.divider()

def check_dpo_v2_ruq_rank():
    st.write("dpo v2 回应用户问题专项数据（自有蒸馏模型排序出来的）")
    data = streamlit_utils.load_data("./tmp/es_predict_v2.ruq.ranked_pairs.jsonl", max_size=1000)
    default_idx = int(st.query_params.get("idx", 0))
    idx = streamlit_utils.choose_from_list(list(range(len(data))), default_val=default_idx, name='idx')
    st.query_params.idx = idx
    item = data[idx]
    left, r = st.columns(2)
    with left:
        streamlit_utils.render_msc_dict(item['msc_dict'])

    with r:
        st.subheader("pair 策略排序 (这是已经组好之后的)")
        for idx, i in enumerate(item['pairs'], 1):
            show_keys = ['strategy', 'strategy_output', 'next_strategy']
            with st.expander(f'第{idx}组'):
                st.write("#### chosen 策略")
                for k in show_keys:
                    st.write(i['chosen_ss'][k])
                st.write("#### reject 策略")
                for k in show_keys:
                    st.write(i['reject_ss'][k])
                st.divider()

def check_dpo_v2_ruq_rank_func2():
    st.write("dpo v2 回应用户问题专项数据（自有蒸馏模型排序出来的）")
    data = streamlit_utils.load_data("./tmp/es_predict_v2.ruq.ranked_pairs.jsonl")
    labels = ['A1.4', 'A2.1', 'A2.2', 'A2.3', 'A2.4', 'A2.5', 'A3.1', 'A3.2', 'A4.1', 'A4.2', 'A5.1']
    default_label_idx = int(st.query_params.get("label", 0))
    label = st.selectbox("选择标签", labels, index=default_label_idx)
    label_idx = labels.index(label)
    st.write(label_idx)
    st.query_params.label_idx = label_idx

    filterd_data = []
    for i in data:
        contain_label = any(label in i['chosen_ss']['strategy'] for i in i['pairs'])
        if contain_label:
            filterd_data.append(i)

    default_idx = int(st.query_params.get("idx", 0))
    idx = streamlit_utils.choose_from_list(list(range(len(filterd_data))), default_val=default_idx, name='idx')
    st.query_params.idx = idx
    item = filterd_data[idx]
    left, r = st.columns(2)
    with left:
        streamlit_utils.render_msc_dict(item['msc_dict'])

    with r:
        st.subheader("pair 策略排序 (这是已经组好之后的)")
        for idx, i in enumerate(item['pairs'], 1):
            show_keys = ['strategy', 'strategy_output', 'next_strategy']
            if label not in i['chosen_ss']['strategy']:
                continue
            with st.expander(f'第{idx}组'):
                st.write("#### chosen 策略")
                for k in show_keys:
                    st.write(i['chosen_ss'][k])
                st.write("#### reject 策略")
                for k in show_keys:
                    st.write(i['reject_ss'][k])
                st.divider()


def check_es_ruq_ctx_reply_lines_page():
    st.write("检查用户提问的ctx，跑完整的es回复流, 看会不会存在A3.1后置之后策略重复回复的情况")
    data = streamlit_utils.load_data("./tmp/robot_ruq_ctx_es_reply_lines.jsonl.A3.1")
    default_idx = int(st.query_params.get("idx", 0))
    idx = streamlit_utils.choose_from_list(list(range(len(data))), default_val=default_idx, name='idx')
    st.query_params.idx = idx
    item = data[idx]
    left, r = st.columns(2)
    with left:
        streamlit_utils.render_msc_dict(item['msc_dict'])

    with r:
        st.subheader("es 回复流 | 模拟多个策略连续回复的情况")
        for idx, i in enumerate(item['group']['replys'], 1):
            st.write("### 策略")
            st.write(i['predict_line'])
            st.write("### 回复 (reward 选出来的TOP1)")
            st.write(i['texts'][0])
            with st.expander("当前策略下的所有回复"):
                st.write(i['texts'])
            st.divider()

def check_es_ruq_ctx_reply_lines_page_diy1():
    st.write("检查用户[反复提问]的ctx，跑完整的es回复流, 看会不会存在A3.1后置之后策略重复回复的情况")
    data = streamlit_utils.load_data("./tmp/robot_ruq_ctx_es_reply_lines.jsonl.user_repeat_question")
    data = [i for i in data if i['user_repeat_require']]
    default_idx = int(st.query_params.get("idx", 0))
    idx = streamlit_utils.choose_from_list(list(range(len(data))), default_val=default_idx, name='idx')
    st.query_params.idx = idx
    item = data[idx]
    left, r = st.columns(2)
    with left:
        streamlit_utils.render_msc_dict(item['msc_dict'])

    with r:
        st.subheader("es 回复流 | 模拟多个策略连续回复的情况")
        for idx, i in enumerate(item['group']['replys'], 1):
            st.write("### 策略")
            st.write(i['predict_line'])
            st.write("### 回复 (reward 选出来的TOP1)")
            st.write(i['texts'][0])
            with st.expander("当前策略下的所有回复"):
                st.write(i['texts'])
            st.divider()

def check_repeat_detect_result():
    st.write("检查重复回复的筛选情况")
    path = './tmp/es_reply_robot_add_time_ctx.multi_task_filter_repeat.jsonl'
    data = streamlit_utils.load_data(path)
    data.sort(key=lambda x: x['similarity_scores']['entity_behavior_consistency'], reverse=True)
    data = [i for i in data if i['similarity_scores']['entity_behavior_consistency'] > 0.9]
    default_idx = int(st.query_params.get("idx", 0))
    idx = streamlit_utils.choose_from_list(list(range(len(data))), default_val=default_idx, name='idx')
    st.query_params.idx = idx
    item = data[idx]
    left, r = st.columns(2)
    with left:
        streamlit_utils.render_msc_dict(item['msc_dict'])
    with r:
        st.subheader("es 回复流 | 模拟多个策略连续回复的情况")
        st.write("sim val", item['similarity_scores'])
        for idx, i in enumerate(item['group']['replys'], 1):
            st.write("### 策略")
            st.write(i['predict_line'])
            st.write("### 回复 (reward 选出来的TOP1)")
            st.write(i['texts'][0])
            with st.expander("当前策略下的所有回复"):
                st.write(i['texts'])
            st.divider()

def check_predict_rw_3_1():
    st.subheader("ES predict rewrite A3.1 数据")
    path = "/data/shi/gen/es_predict.rewrite_A3.1.jsonl.done"
    data = streamlit_utils.load_data(path)

    if_rep = st.radio("是否筛选重复回复", ["是", "否"]) == '是'
    if_obc = st.radio("是否筛选obc回复", ["是", "否"]) == '是'
    if_new = st.radio("是否筛选new回复", ["是", "否"]) == '是'
    data = [i for i in data if i['res']['if_rep'] == if_rep and i['res']['if_obc'] == if_obc and i['res']['if_new'] == if_new]

    idx = streamlit_utils.choose_from_list(list(range(len(data))), name='idx')
    item = data[idx]
    left, right = st.columns(2)
    with left:
        streamlit_utils.render_msc_dict(item['msc_dict'])
    with right:
        st.write(item['now_predict'])
        st.divider()
        st.write(item['res'])
    
def fast_check_llm_done():
    st.write("快速查看大模型跑的结果")
    # paths = [i for i in os.listdir("/data/shi/gen/") if '.done' in i]
    # path = streamlit_utils.choose_from_list(paths, name='path')
    path = "judge_filter_yes_begin_sentence.jsonl.1120.done"
    path = "/data/shi/gen/judge_filter_yes_begin_sentence.jsonl.1120.done.doubao-seed-1-6-lite-251015"
    data = streamlit_utils.load_data(path)

    data = [i for i in data if i['res']['label'] == 'FILTER']

    default_idx = int(st.query_params.get("idx", 0))
    idx = streamlit_utils.choose_from_list(list(range(len(data))), default_val=default_idx, name='idx')
    st.query_params.idx = idx
    item = data[idx]

    left, right = st.columns(2)
    with left:
        streamlit_utils.render_msc_dict(item['msc_dict'])
    with right:
        st.write("这是其他chosen回复")
        st.write(item['other_texts'])
        st.write(item['strategy'])
        st.divider()
        st.write("被判定为badcase的回复")
        st.write(item['text'])
        st.divider()
        st.write(item['res'])
    
def check_repeat_text_detect():
    path = "/data/shi/gen/es_dpo_repeat_text_detect.jsonl.1120.done"
    data = streamlit_utils.load_data(path)
    default_idx = int(st.query_params.get("idx", 0))
    idx = streamlit_utils.choose_from_list(list(range(len(data))), default_val=default_idx, name='idx')
    st.query_params.idx = idx
    item = data[idx]
    left, right, rr = st.columns(3)
    with left:
        streamlit_utils.render_msc_dict(item['msc_dict'])
    for i in item['res']:
        if i['is_repeat']:
            with right:
                st.write(i)
        else:
            with rr:
                st.write(i)

def check_es_sft_repeat_text():
    path = "/data/shi/gen/es_sft_repeat_text_detect.jsonl.1210.done"


def check_es_train_data():
    # path = './label_tmp/es_predict.sft.v2.3.jsonl.for_label'
    path = './label_tmp/es_predict.sft.v2.2.1.jsonl.for_label'
    data = streamlit_utils.load_data(path)
    all_keys = set()
    for i in data:
        all_keys.add(i['label'])
    target_label = streamlit_utils.choose_from_list(list(all_keys), name='target_label')
    data = [i for i in data if i['label'] == target_label]
    idx = streamlit_utils.choose_from_list(list(range(len(data))), name='target_item')
    target_item = data[idx]

    left, right = st.columns(2)
    with left:
        streamlit_utils.render_msc_dict(target_item['msc_dict'])
    with right:
        st.write(target_item['strategys'])

def check_report():
    st.subheader("查看ES训练数据以及评估数据的统计分布")
    vs_num = st.number_input("对比评估几个?", value=2)
    cols = st.columns(vs_num)
    for idx, col in enumerate(cols):
        with col:
            _check_report(key=f'left_col_{idx}')


def _check_report(key=None):
    path = streamlit_utils.select_file_from_path("./data/reports/", ['.reports.json'], key=key)
    reports_dict = streamlit_utils.load_data(path, type='json')
    ss = ""
    ss += (f"查看 {path} 中的报告")
    # ss += ("\n训练数据地址: " + reports_dict['path'])
    # ss += ("\n评估数据地址: " + reports_dict['eval_path'])
    st.info(ss)
    all_report_keys = list(reports_dict['report'].keys())
    all_report_keys.sort()
    # for k, v in reports_dict['report'].items():
    for k in all_report_keys:
        v = reports_dict['report'][k]
        with st.expander(k):
            st.write(os.path.basename(path))
            st.markdown(v)

def check_repeat_detect_by_diff_model():
    # doubao-flash 和 doubao-lite 对重复策略识别的效果对比
    paths = [
        '/data/shi/gen/detect_es_A3_1_repeat_strategy.jsonl.done.doubao-seed-1-6-flash-250715',
        '/data/shi/gen/detect_es_A3_1_repeat_strategy.jsonl.done',
    ]
    prompt2items = collections.defaultdict(list)
    for path in paths:
        data = streamlit_utils.load_data(path)
        for item in data:
            item['path'] = path
            prompt2items[item['prompt']].append(item)
    
    default_idx = int(st.query_params.get("idx", 0))
    idx = streamlit_utils.choose_from_list(list(range(len(prompt2items))), default_val=default_idx, name='idx')
    st.query_params.idx = idx
    prompt = list(prompt2items.keys())[idx]
    items = prompt2items[prompt]

    left, right = st.columns(2)
    with left:
        streamlit_utils.render_msc_dict(items[0]['msc_dict'])
        st.write(items[0]['now_predict'])
        st.write(items[0]['reply'])
    with right:
        all_res = [i['res'] for i in items]
        if len(set(all_res)) > 1:
            st.error("不同模型对相同prompt的回复不同")
        else:
            st.success("判断结果一致")
        for item in items:
            st.write(item['res'])
            with st.expander(f"{item['path']} 模型思考过程"):
                st.write(item['think'])
            st.divider()

def check_predict_v2_4_long_msg():
    path = './tmp/parse_predict_v2_4_sft.need_to_check.jsonl'
    data = streamlit_utils.load_data(path)
    default_idx = int(st.query_params.get("idx", 0))
    idx = streamlit_utils.choose_from_list(list(range(len(data))), default_val=default_idx, name='idx')
    st.query_params.idx = idx
    item = data[idx]

    left, right = st.columns(2)
    with left:
        begin = max(item['predict']['msg_idx_interval'][0] - 10, 0)
        streamlit_utils.render_msc_dict(item['msc_dict'][begin:begin+23], show_idx=True, idx_begin=begin)
    with right:
        st.write(item['predict'])
        with st.expander("info"):
            st.write(item['info'])

def check_predict_before_reading_metrics():
    dir = '/data/shi/gen/es_predict_test/done'
    paths = [i for i in os.listdir(dir) if '_metrics' in i]

    default_path = st.query_params.get("path", paths[0])
    path = streamlit_utils.choose_from_list(list(paths), default_val=default_path, name='path')
    st.query_params.path = path

    metrics_data = streamlit_utils.load_data(os.path.join(dir, path), type='json')
    data = metrics_data['testcases']
    with st.expander("查看metrics"):
        metrics = copy.deepcopy(metrics_data['metrics'])
        del metrics['bad_types']
        st.write(metrics)
    
    all_bad_types = [i[0] for i in metrics_data['metrics']['bad_types']]
    key2cnt = {i[0]: i[1] for i in metrics_data['metrics']['bad_types']}
    default_bad_type = st.query_params.get("bad_type", all_bad_types[0])
    target_bad_type = streamlit_utils.choose_from_list(all_bad_types, key2count=key2cnt, default_val=default_bad_type, name='target_bad_type')
    data = [i for i in data if target_bad_type in i['bad_types']]

    default_idx = int(st.query_params.get("idx", 0))
    idx = streamlit_utils.choose_from_list(list(range(len(data))), default_val=default_idx, name='idx')
    st.query_params.idx = idx
    item = data[idx]

    left, right = st.columns(2)
    with left:
        streamlit_utils.render_msc_dict(item['msc_dict'])
        st.write("预期正确策略标签: ", item['right_labels'])
    with right:
        st.write("pass1: ", item['pass1'])
        st.write("pass5: ", item['pass5'])
        for label, candidates  in item['label2candidates'].items():
            st.write(f"## label: {label}")
            st.write(candidates)

pg = st.navigation([
    st.Page(check_rank_page, title="检查排序结果"),
    st.Page(check_top1_page, title="检查top1结果"),
    st.Page(strategy_contain_ruq_page, title="策略输出了回应用户问题标签但是上下文不是回应用户问题的"),
    st.Page(check_dpo_v1_data_not_ruq_ctx_page, title="check_dpo_v1_data"),
    st.Page(check_dpo_v2_ruq_rank, title="check_dpo_v2_ruq_rank | 随机检查"),
    st.Page(check_dpo_v2_ruq_rank_func2, title="check_dpo_v2_ruq_rank | 按chosen标签检查"),
    st.Page(check_es_ruq_ctx_reply_lines_page, title='检查A3.1后置的情况'),
    st.Page(check_es_ruq_ctx_reply_lines_page_diy1, title='用户逼问 es 回复流'),
    st.Page(check_repeat_detect_result, title='检查重复回复的筛选情况'), 
    st.Page(check_predict_rw_3_1, title='es predict | 检查A3.1 改写后的数据'),
    st.Page(fast_check_llm_done, title='快速查看大模型跑的结果'),
    st.Page(check_repeat_text_detect, title='查看重复回复的筛选情况'),
    st.Page(check_es_train_data, title='查看es训练数据'),
    st.Page(check_report, title='查看报告'),
    st.Page(check_repeat_detect_by_diff_model, title='对比 doubao-flash 和 doubao-lite 对重复策略识别的效果'),
    st.Page(check_predict_v2_4_long_msg, title='检查 v2.4 长回复数据'),
    st.Page(check_predict_before_reading_metrics, title='check predict before metrics')
])

if __name__ == "__main__":
    pg.run()