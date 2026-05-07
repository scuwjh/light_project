import logging
import backoff
import random
import requests

import collections

from pytools import tools
from pytools.tools import cprint
from pytools.node_selector import NodeSelector


node_selector = NodeSelector()


@backoff.on_exception(backoff.expo, Exception, max_time=60, max_tries=2)
def req_vllm_api_pipeline(
        item, check_func, urls, system_prompt="", temperature=0.7, 
        return_muitl_resp=False, endpoint="/chat/completions", 
        **kwargs
    ):
    # if isinstance(item, dict) and 'idx' in item:
    #     base_url = urls[item['idx'] % len(urls)]
    # else:
    #     base_url = random.choice(urls)

    base_url = node_selector.select_best_node(urls, "min_load")
    
    if "idx" in item:
        del item['idx']

    model_info = tools.vllm_model_info(base_url)
    url = base_url + endpoint # 默认是 /chat/completions, /completions
    user_prompt = item['prompt']
    data = {
        "model": model_info,
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt.strip()}
        ],
        "temperature": temperature,
        **kwargs
    }
    if "n" in kwargs and kwargs['n'] != 1:
        return_muitl_resp = True
    if endpoint == "/completions":
        data['prompt'] = user_prompt
    try:
        res = requests.post(url, json=data, verify=False)
        if res.status_code != 200:
            cprint("vllm response status code not 200, text: ", res.text)
        val = res.json()['choices'][0]['message']['content']
        finish_reasons = [i['finish_reason'] for i in res.json()['choices']]
        if "length" in finish_reasons:
            logging.warning(f"length limit reached, res: {finish_reasons}")
        if return_muitl_resp:
            vals = [i['message']['content'] for i in res.json()['choices']]
            item['res'] = vals
            return item

    except Exception as e:
        raise e

    if "</think>" in val:
        think_part = val.split("</think>")[0]
        item['think'] = think_part

    if check_func:
        item['res'] = check_func(item, val)
    else:
        item['res'] = val
    item['model_info'] = model_info
    return item


def shuffle_text2group(outputs, repeat=3, max_batch_size=5, min_batch_size=3):
    repeated_outputs = []
    for text in outputs:
        repeated_outputs.extend([text] * repeat)
    
    # 随机打乱
    random.shuffle(repeated_outputs)
    
    # 按batch_size分组,确保每组内不重复
    groups = []
    used_texts = set()
    current_group = []
    
    for text in repeated_outputs:
        # 如果当前组已满或text已在当前组中,则开始新组
        if len(current_group) >= max_batch_size or text in used_texts:
            if current_group and len(current_group) >= min_batch_size:
                groups.append(current_group)
                used_texts.clear()
                current_group = []
        
        if text not in used_texts:
            current_group.append(text)
            used_texts.add(text)
    
    if current_group and len(current_group) >= min_batch_size:
        groups.append(current_group)

    # 过滤一层，确保每一个组之间的回复不重复
    exist_groups = set()
    not_repeat_groups = []
    for i in groups:
        k = tuple(sorted(i))
        if k in exist_groups:
            continue
        exist_groups.add(k)
        not_repeat_groups.append(i)
    return not_repeat_groups

from copy import deepcopy
import json

def get_summary_desc(msg_idx, summaries):
    if not summaries:
        return "This is a new conversation, no summary."
    target_summary = None
    for s in summaries:
        # if s['start_idx'] <= msg_idx <= s['end_idx']:
        if msg_idx >= s['end_idx']:
            target_summary = s
    if not target_summary:
        return "This is a new conversation, no summary."
    sum = deepcopy(target_summary['summary'])
    for i in sum['others_profiles']:
        del i['idx']
    sum['overall_summary'] = sum['level_summary']['overall_detail_summary']
    save_keys = ['user_profile', 'others_profiles', 'user_summary', 'overall_summary']
    final_sum = {k: sum[k] for k in save_keys}
    return json.dumps(final_sum, ensure_ascii=False, indent=4)

def format_ts_ms_for_train(ts_ms):
    import datetime

    dt_object = datetime.datetime.fromtimestamp(ts_ms / 1e3)
    format_str = dt_object.strftime("%Y-%m-%d %H:%M:%S")
    return format_str


url2model_info = {}

# 走 /completions 的接口, 提前把数据拼好
@backoff.on_exception(backoff.expo, Exception, max_time=60, max_tries=2)
def req_lmdeploy_completion_api(
        item, check_func, urls, system_prompt="", temperature=0.7, 
        return_muitl_resp=False, endpoint="/completions", 
        **kwargs
    ):
    if isinstance(item, dict) and 'idx' in item:
        base_url = urls[item['idx'] % len(urls)]
    else:
        base_url = random.choice(urls)
    
    if "idx" in item:
        del item['idx']
    
    global url2model_info
    if base_url not in url2model_info:
        url2model_info[base_url] = tools.vllm_model_info(base_url)
    model_info = url2model_info[base_url]
    url = base_url + endpoint # 默认是 /chat/completions, /completions
    user_prompt = item['format_prompt']
    data = {
        "model": model_info,
        "prompt": user_prompt,
        "temperature": temperature,
        **kwargs
    }
    try:
        res = requests.post(url, json=data, verify=False)
        if res.status_code != 200:
            cprint("vllm response status code not 200, text: ", res.text)
        val = res.json()['choices'][0]['text']
        finish_reasons = [i['finish_reason'] for i in res.json()['choices']]
        if "length" in finish_reasons:
            logging.warning(f"length limit reached, res: {finish_reasons}")
        # vals = [i['text'] for i in res.json()['choices']]
        if return_muitl_resp or kwargs.get("n", 1) > 1:
            vals = [i['text'] for i in res.json()['choices'] if i['finish_reason'] != "length"]
        else:
            vals = []

    except Exception as e:
        raise e

    if "</think>" in val:
        think_part = val.split("</think>")[0]
        item['think'] = think_part

    if vals and check_func:
        ok_res = []
        for i in vals:
            try:
                parse_res = check_func(item, i)
                ok_res.append(parse_res)
            except Exception as e:
                continue
        if not ok_res:
            raise ValueError(f"no valid response")
        item['multi_res'] = ok_res
        item['res'] = ok_res[0]
    elif check_func:
        item['res'] = check_func(item, val)
    else:
        item['res'] = val

    item['model_info'] = model_info
    return item

def load_pair_id2summary(debug=False):
    path = "/data3/public/data/pair_msgs_data.all_order.sum.fixxed.jsonl"
    datas = tools.load_jsonl(path, max_size=1000 if debug else None)
    pair_id2standard_summary = {}
    for item_list in datas:
        pair_id = item_list['unique_id']
        summary_list = item_list['summaries']
        standard_summary_list = []
        for s_idx, _, e_idx, item in summary_list:
            # start_index, previous_index, end_index
            standard_summary_list.append(
                {
                    "start_idx": s_idx,
                    "end_idx": e_idx,
                    "last_text": "",
                    "summary": {
                        "user_profile": item['user_profile'],
                        "others_profiles": item['others_profiles'],
                        "level_summary": item['level_summary'],
                        "user_summary": item['user_summary']
                    }
                }
            )
        pair_id2standard_summary[pair_id] = standard_summary_list
    return pair_id2standard_summary


def check_dict_values(item, require_keys, key2vaild_values={}):
    not_found_key = [i for i in require_keys if i not in item]
    if not_found_key:
        raise ValueError(f"not found key: {not_found_key}")
    for k, ok_values in key2vaild_values.items():
        if k not in require_keys:
            continue
        if item[k] not in ok_values:
            raise ValueError(f"value {item[k]} not in {ok_values}")
    return True

tokenzier_path2tokenizer = {}
model_type2chat_template = {
    "llama3": "{% set loop_messages = messages %}{% for message in loop_messages %}{% set content = '<|start_header_id|>' + message['role'] + '<|end_header_id|>\n\n'+ message['content'] | trim + '<|eot_id|>' %}{% if loop.index0 == 0 %}{% set content = bos_token + content %}{% endif %}{{ content }}{% endfor %}{{ '<|start_header_id|>assistant<|end_header_id|>\n\n' }}"
}

def gen_formated_prompt(user_prompt, system_prompt, tokenizer_path, model_type):
    from transformers import AutoTokenizer
    global tokenzier_path2tokenizer
    if tokenizer_path not in tokenzier_path2tokenizer:
        print("start load tokenizer")
        tokenzier_path2tokenizer[tokenizer_path] = AutoTokenizer.from_pretrained(tokenizer_path)
    tokenizer = tokenzier_path2tokenizer[tokenizer_path]

    return tokenizer.apply_chat_template(
        [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": user_prompt}
        ],
        tokenize=False,
        add_generation_prompt=True,
        chat_template=model_type2chat_template[model_type]
    )

def check_func_by_gen_config(item, val, gen_config, **kwargs):
    if gen_config['gen_type'].lower() == "str":
        return val
    if not gen_config['gen_type'] or gen_config['gen_type'].lower() == "none":
        return val
    if val == '[]':
        return []
    require_keys = gen_config['require_keys']
    val_json = tools.extract_json_from_response(val)
    if val_json is None:
        tools.append2jsonl([dict(prompt=item['prompt'], res=val, **kwargs)], "/tmp/debug.jsonl")
        raise ValueError(f"respones is not json format")
    if "key2vaild_values" not in gen_config:
        return val_json
    if gen_config['gen_type'].lower() == "dict":
        check_dict_values(val_json, require_keys, gen_config['key2vaild_values'])
    elif gen_config['gen_type'].lower() == "list_of_dict":
        for i in val_json:
            check_dict_values(i, require_keys, gen_config['key2vaild_values'])
    return val_json

def resample_dpo_pairs(dpo_pairs, max_type_size=2, max_text_size=2):
    # chosen, reject texts最多出现2次
    max_size = max_text_size if len(dpo_pairs) >= 4 else 1
    random.shuffle(dpo_pairs)
    counter = collections.Counter()
    sampled_pairs = []
    type_max_size = max_type_size

    for i in dpo_pairs:
        if counter[i['pair_type']] >= type_max_size:
            continue
        if counter[i['chosen']] >= max_size or counter[i['rejected']] >= max_size:
            continue
        sampled_pairs.append(i)
        counter[i['chosen']] += 1
        counter[i['rejected']] += 1
        counter[i['pair_type']] += 1
    return sampled_pairs


def gen_chat_suggest_reply(msc_dict, url='http://192.168.12.225:8099/api/v2/chat_suggest/'):
    req_dict = {
        'user_id': 'test_user_id',
        'star_id': 'test_star',
        'order_id': 'test_user_1745245021023',
        'engine': '',
        'msgs': msc_dict,
    }
    res = requests.post(url, json=req_dict)
    msgs = [i['text'] for i in res.json()['msgs']]
    return msgs

def rerank_reply_texts(msc_dict, reply_texts, url='http://192.168.12.225:52675/api/v0/chat_rerank/', conversation_stage=0):
    req_dict = {
        'user_id': 'test_user_id',
        'star_id': 'test_star',
        'order_id': 'test_user_1745245021023',
        'engine': '',
        'history': msc_dict,
        'candidate': reply_texts,
        'conversation_stage': conversation_stage,
    }
    res = requests.post(url, json=req_dict)
    resp = res.json()
    ranked_idx = resp['ranked_idx']
    ranked_texts = [reply_texts[i] for i in ranked_idx]
    return ranked_texts

def judge_msc_dict_into_reading_msg_idx(
    msc_dict,
    url = 'http://192.168.12.226:8701/api/v0/psy_clf/conversation_stage/clf/'
):
    """
    判断消息进入解读阶段的消息idx
    """
    msg_idxs = [idx for (idx,i) in enumerate(msc_dict) if not i['from_user'] and idx != 0]
    for msg_idx in msg_idxs:
        req = dict(
            history=msc_dict,
            msg_idx=-1
        )
        res = requests.post(url, json=req)
        if res.status_code != 200:
            raise ValueError(f"req_energy_connect_tag failed: {res.text}")
        if res.json()['predict_label'] == 1:
            return msg_idx
    return 0

if __name__ == "__main__":  
    load_pair_id2summary(debug=True)