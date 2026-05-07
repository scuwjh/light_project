import os
import pdb
import time
import click
from collections import Counter
import random
import logging
import collections
from functools import partial
from copy import deepcopy

from numpy.ma import count
from tqdm import tqdm, trange
import requests
import backoff


from batch_official_script import gen_jobs_data, extract_json_from_response
from pytools.tools import cprint, yield_jsonl
from pytools.cli import script, time_decorator
from pytools import tools, psychic_tool, gpt_api_provider
from pytools.psychic_tool import sentiment_clf
import template.empathy_prompt as prompt_template

random.seed("74751")

# dpo, sft step1 找ctx 
@script.command("dpo1_empathy_ctx_step1")
@click.option("--debug", default=False)
@time_decorator
def dpo1_empathy_ctx_step1(debug):
    from transformers import pipeline, AutoTokenizer
    model_path = "/data2/public/models/twitter-roberta-base-sentiment-latest"
    sentiment_task = pipeline("sentiment-analysis", model=model_path, tokenizer=model_path, device="cuda:0")
    tokenizer = AutoTokenizer.from_pretrained(model_path)

    base_corpus = tools.load_jsonl("/data2/public/data/corpus_merge_data.jsonl.0426", max_size=100 if debug else None)
    user_msgs = []
    for item in tqdm(base_corpus, desc='process corpus'):
        user_msgs.extend(
            [
                i["text"]
                for i in item['conversation']
                if i["from_user"]
                and len(i["text"].split()) > 5
            ]
        )

    cprint("len(user_msgs)", len(user_msgs))
    token_lens = [len(tokenizer.encode(i)) for i in tqdm(user_msgs, desc='process token')]
    user_msgs = [i for idx, i in enumerate(user_msgs) if token_lens[idx] < 512]
    user_msg_sentiment = []
    batch_size = 16
    # print("start process sentiment")
    for idx in trange(0, len(user_msgs), batch_size, desc='process sentiment'):
        batch_user_msgs = user_msgs[idx:idx+batch_size]
        batch_user_msg_sentiment = sentiment_task(batch_user_msgs, batch_size=batch_size)
        user_msg_sentiment.extend(batch_user_msg_sentiment)

    user_msg2sentiment = {}
    for text, i in zip(user_msgs, user_msg_sentiment):
        user_msg2sentiment[text] = i['label']

    counter = collections.Counter()
    filter_conv = []
    filter_by_pt = False
    for item in base_corpus:
        all_ok_idxs = []
        if "pt_samples" not in item:
            all_ok_idxs = list(range(len(item['conversation'])))
        else:
            for k in item['pt_samples']:
                all_ok_idxs.extend(list(range(k['msg_idx_range'][0], k['msg_idx_range'][1])))

        negative_chunks = []
        for idx, i in enumerate(item['conversation']):
            if not i['from_user'] or not user_msg2sentiment.get(i['text'], "unknown") == "negative":
                continue
            if idx not in all_ok_idxs and filter_by_pt:
                counter['not in pt_samples'] += 1
                continue
            negative_chunks.append(i)

        counter['all_ok_idxs'] += len(all_ok_idxs)
        counter['negative_chunks'] += len(negative_chunks)

        item['negative_chunks'] = negative_chunks
        if item['negative_chunks']:
            filter_conv.append(item)
    cprint(counter)
    tools.save2jsonl(filter_conv, "./tmp/dpo1_empathy_ctx_step1_by_sentence.jsonl", time_str="%m%d")

# sft step1: 从base语料里面跑了ctx的rank排序
# 在这里面筛选出用户高优先级共情的ctx
# 然后对ctx后面的句子做一个共情句子筛选
@script.command("sft_empathy_ctx")
# @click.option("--only_high_level", default=True)
def sft_empathy_ctx():
    path = tools.path_choose("data", ["empathy_ctx_vs_todo"])
    data = tools.load_jsonl(path)
    user_ctx_id2emotional_level = collections.defaultdict(list)
    counter = collections.Counter()
    msg_idxs = []
    level2user_ctx_ids = collections.defaultdict(list)
    for i in data:
        for j in i['res']:
            item = i['batch_tasks'][j['conversation_idx']]
            user_ctx_id = item['pair_id'] +"_"+ str(item['origin_msg_idx'])
            msg_idxs.append(item['origin_msg_idx'])
            user_ctx_id2emotional_level[user_ctx_id].append(j['emotion_priority'])
            counter[j['emotion_priority']] += 1

    tools.display_distribution(msg_idxs)
    cprint(counter)
    ok_user_ctxs = []
    for user_ctx_id, emotional_levels in user_ctx_id2emotional_level.items():
        levels = [i[0] for i in emotional_levels]
        most_level = tools.get_list_most_item(levels)
        if most_level.lower() not in ['高', '中']:
            continue
        ok_user_ctxs.append(user_ctx_id)
        level2user_ctx_ids[most_level[0]].append(user_ctx_id)

    # 0423 sft v8
    tools.save2jsonl(ok_user_ctxs, "./tmp/user_need_empathy_ctx.jsonl", time_str="%m%d")
    tools.save2json(level2user_ctx_ids, "./tmp/level2user_ctx_ids.json", time_str="%m%d")

@backoff.on_exception(backoff.expo, Exception, max_time=60, max_tries=5)
def find_empathy_api_pipeline(item):
    from template.empathy_prompt import empathy_sense_for_train
    base_url = random.choice(
        [
            "http://shiluan.space:18300/v1",
            "http://shiluan.space:18301/v1",
            "http://shiluan.space:18302/v1",
            "http://shiluan.space:18303/v1",
            "http://shiluan.space:18304/v1",
            "http://shiluan.space:18305/v1",
        ]
    )
    model_info = tools.vllm_model_info(base_url)
    assert "find_empathy_ss.lora.think" in model_info, "model_info: %s" % model_info
    url = base_url + "/chat/completions"
    data = {
        "model": model_info,
        "messages": [
            {"role": "system", "content": empathy_sense_for_train},
            {"role": "user", "content": item['prompt'].strip()}
        ],
        "temperature": 0.7,
    }
    res = requests.post(url, json=data, verify=False)
    val = res.json()['choices'][0]['message']['content']
    reason = val.split("</think>")[0]
    val_res = val.split("</think>")[-1]
    res = extract_json_from_response(val_res)
    if res is None:
        raise ValueError("extract_json_from_response error: {}".format(val_res))
    if not isinstance(res, list):
        raise ValueError("res is not list: {}".format(res))
    item['res'] = res
    item['reason'] = reason
    del item['prompt']
    return item

# sft step2 : 找顾问共情的句子, 从sft筛选出来的ctx中找
@script.command("find_empathy_sentence")
@click.option("--debug", default=True)
@time_decorator
def find_empathy_sentence(debug):
    from template.empathy_prompt import judeg_advisor_reply_is_empathy_prompt, sentence_clf_prompt_v3, empathy_sense_for_train
    path = tools.path_choose("./tmp", ["user_need_empathy_ctx"])
    usre_need_empath_ctx_ids = tools.load_jsonl(path)
    # corpus = tools.load_jsonl("/data2/public/data/gpt_score_filtered_base_data.20250501.jsonl")
    corpus = tools.load_jsonl("/data2/public/data/corpus_merge_data.jsonl.0426")
    pair_id2corpus = {i['info']['pair_id']: i for i in corpus}
    tasks = []
    counter = collections.Counter()
    for k in usre_need_empath_ctx_ids:
        pair_id, msg_idx = k.split("_")
        msg_idx = int(msg_idx)
        pair_msgs = pair_id2corpus[pair_id]['conversation']
        context = pair_msgs[max(0, msg_idx-15):msg_idx+1]
        judge_part = pair_msgs[msg_idx+1:msg_idx+6]
        contain_advisor_part = any([not i['from_user'] for i in judge_part])
        if not contain_advisor_part:
            counter['no advisor part'] += 1
            continue
        msc_prompt = psychic_tool.build_xml_prompt_by_msc_dict(context)
        judge_part_prompt = psychic_tool.build_xml_prompt_by_msc_dict(judge_part, idx_begin=len(context)+1)
        prompt = judeg_advisor_reply_is_empathy_prompt.format(msc_prompt=msc_prompt, next_msc_prompt=judge_part_prompt)
        tasks.append(dict(prompt=prompt, pair_id=pair_id, msg_idx=msg_idx))
        if debug and len(tasks) > 10:
            break

    batch_size = 1000000
    res = []
    for k in trange(0, len(tasks), batch_size):
        batch_tasks = tasks[k:k+batch_size]
        batch_res = tools.execute_tasks_concurrently_for_item(
            batch_tasks, func=find_empathy_api_pipeline, timeout=120, max_workers=200,
            append_path="/tmp/find_empathy_ss.jsonl.add"
        )
        res.extend(batch_res)
        tools.save2jsonl(res, "./tmp/find_empathy_sentence_with_context.bylight.jsonl", time_str="%m%d")
    return 
    print("len(tasks)", len(tasks))
    random.shuffle(tasks)
    input("check")
    batch_size = 5000
    func = partial(gpt_api_provider.request_qwq_qwen, timeout=300, system_prompt=sentence_clf_prompt_v3, temperature=0.7, max_tokens=4096)
    res = []
    for k in trange(0, len(tasks), batch_size):
        batch_tasks = tasks[k:k+batch_size]
        batch_res = tools.execute_tasks_concurrently(batch_tasks, 'prompt', func, result_key='res', max_workers=20, timeout=360)
        res.extend(batch_res)
        tools.save2jsonl(res, "./tmp/find_empathy_sentence_with_context.jsonl", time_str="%m%d")

# sft step3: 根据筛选结果把最终结果合成sft格式的数据
@script.command("merge_empathy_sft")
def merge_empathy_sft():
    path = tools.path_choose("./tmp", ["find_empathy_sentence_with_context"])
    level_path = tools.path_choose("./tmp", ["level2user_ctx_ids"])
    data = tools.load_jsonl(path)
    counter = collections.Counter()
    level2user_ctx_ids = tools.load_json(level_path)
    corpus = tools.load_jsonl("/data2/public/data/corpus_merge_data.jsonl.0426")
    user_ctx_id2level = {i: k.replace("高", "high").replace("中", "middle") for k, v in level2user_ctx_ids.items() for i in v}
    pair_id2corpus = {i['info']['pair_id']: i for i in corpus}
    pair_id2samples = collections.defaultdict(list)

    all_recall_user_ctx_ids = set()
    for item in tqdm(data):
        pair_id = item['pair_id']
        msg_idx = item['msg_idx']
        pair_msgs = pair_id2corpus[pair_id]['conversation']
        # 反向推导用的
        context = pair_msgs[max(0, msg_idx-15):msg_idx+1]
        parsed_res = item['res']
        if len(parsed_res) == 0:
            counter['not found empathy sentence'] += 1
            continue
        for idx in parsed_res:
            try:
                idx = int(idx)
            except:
                counter['idx not int'] += 1
                continue
            try:
                conv_msg_idx = msg_idx + idx - len(context)
                assert pair_msgs[conv_msg_idx]['from_user'] == False
            except:
                counter['conv_msg_idx is not advisor'] += 1
                continue
            
            user_ctx_id = pair_id + "_" + str(msg_idx)
            level = user_ctx_id2level.get(user_ctx_id, "")
            all_recall_user_ctx_ids.add(user_ctx_id)
            # 按照低优先级共情和高优先级共情来分sample_reason
            if len(pair_msgs[conv_msg_idx]['text'].split()) < 4:
                counter['advisor_reply_len < 4'] += 1
                continue
            if len(pair_msgs[conv_msg_idx]['text'].split()) < 8 and random.random() < 0.2:
                counter['advisor_reply_len < 8'] += 1
                continue
            if len(pair_msgs[conv_msg_idx]['text'].split()) > 30:
                counter['advisor_reply_len > 30'] += 1
                continue
            pair_id2samples[pair_id].append(dict(
                msg_idx=conv_msg_idx,
                origin_text=pair_msgs[conv_msg_idx]['text'],
                rw_text="",
                rw_type="",
                sample_reason=f'{level}_empathy_ctx_reply',
                judge_reason=item['reason'], # for debug check
            ))
            counter[f'level: {level}'] += 1

    print(counter)
    final_res = []
    for pair_id, samples in pair_id2samples.items():
        appended_msg_idxs = set()
        samples.sort(key=lambda x: x['msg_idx'])
        dedup_samples = []
        for i in samples:
            if i['msg_idx'] in appended_msg_idxs:
                continue
            dedup_samples.append(i)
            appended_msg_idxs.add(i['msg_idx'])
        pair_id2corpus[pair_id]['sft_samples'] = dedup_samples
        # del pair_id2corpus[pair_id]['first_order_msc_dict']
        final_res.append(pair_id2corpus[pair_id])
    cprint(f"pairs: {len(final_res)}, samples: {sum([len(i['sft_samples']) for i in final_res])}")
    tools.save2jsonl(final_res, "./tmp/empathy_sft_data.jsonl", time_str="%m%d")

# sft step4: 最后过滤高频短共情
@script.command("final_filter_empathy_sft")
def final_filter_empathy_sft():
    random.seed(8484)
    def filter_by_words(ss):
        if 'sorry' in ss.lower().split():
            return random.random() > 0.2
        if 'understand' in ss.lower().split():
            return random.random() > 0.3
        return False
    path = tools.path_choose("./tmp", ["empathy_sft_data"])
    data = tools.load_jsonl(path)
    cprint(f"pairs: {len(data)}, samples: {sum([len(i['sft_samples']) for i in data])}")
    all_setences = []
    for item in tqdm(data):
        for i in item['sft_samples']:
            all_setences.append(i['origin_text'])
    cprint("len(all_setences)", len(all_setences))
    words_counter = collections.Counter()
    for k in all_setences:
        words_counter.update(k.lower().split())
    cprint("origin words counter")
    cprint(words_counter.most_common(30))
    filtered_sentences = set([i for i in all_setences if not filter_by_words(i)])
    words_counter = collections.Counter()
    for k in filtered_sentences:
        words_counter.update(k.lower().split())
    cprint("filtered words counter")
    filter_counter = collections.Counter()
    for item in data:
        item['sft_samples'] = [i for i in item['sft_samples'] if i['origin_text'] in filtered_sentences]
        # 连续共情抑制
        all_sft_samples = item['sft_samples']
        filter_sft_samples = []
        for k in all_sft_samples:
            if filter_sft_samples and k['msg_idx'] - filter_sft_samples[-1]['msg_idx'] <= 5:
                filter_counter['连续共情抑制'] += 1
                continue
            filter_sft_samples.append(k)
        item['sft_samples'] = filter_sft_samples

    cprint("after filter")
    cprint(words_counter.most_common(30))
    cprint(f"pairs: {len(data)}, samples: {sum([len(i['sft_samples']) for i in data])}")
    cprint(filter_counter)
    ss_lens = [len(i.split()) for i in filtered_sentences]
    tools.display_distribution(ss_lens, title="共情回复长度分布")
    tools.save2jsonl(data, path.replace(".jsonl", ".f.jsonl"))

def filter_empathy_sentence(ss):
    must_contain = ['you', 'your']
    forbid_contain = ["join", "rejoin", "coupon", "please", "share"]
    forbid_char = ["?", "?"]
    # forbid_char = []
    if not any(i in ss.lower().split() for i in must_contain):
        return True
    if any(i in ss.lower().split() for i in forbid_contain):
        return True
    if any(i in ss for i in forbid_char):
        return True
    return False

def filter_sentence(ss):
    keys =  ["System Note", "Coupon Arrival!", "[Coupon]", "[Automatic Message]"]
    if any(i in ss for i in keys):
        return True
    return False

def split_msc_by_time(msc_dict, interval=60*1000):
    # msc_dict[ts_ms=]
    begin_ts = msc_dict[0]['ts_ms']
    chunks = []
    now_chunks = []
    for i in msc_dict:
        if not now_chunks:
            now_chunks.append(i)
        if i['ts_ms'] - begin_ts < interval:
            now_chunks.append(i)
        else:
            chunks.append(now_chunks)
            now_chunks = [i]
            begin_ts = i['ts_ms']
    if now_chunks:
        chunks.append(now_chunks)
    return chunks

empathy_prod_url = [
    "http://shiluan.space:18300/v1",
    "http://shiluan.space:18301/v1",
    "http://shiluan.space:18302/v1",
    "http://shiluan.space:18303/v1",
]

@backoff.on_exception(backoff.expo, Exception, max_time=60, max_tries=5)
def req_ctx_vs_pipeline(item):
    from template.empathy_prompt import ctx_vs_prompt, system_template
    while True:
        try:
            base_url = random.choice(empathy_prod_url)
            model_info = vllm_model_info(base_url)
            assert "qwen3b.empathy.lora.0331" in model_info
        except:
            logging.error("base_url %s error", base_url)
            time.sleep(random.randint(5, 20))
            continue
        break
    url = base_url + "/chat/completions"
    data = {
        "model": model_info,
        "messages": [
            {"role": "system", "content": system_template},
            {"role": "user", "content": item['prompt'].strip()}
        ],
        "temperature": 0.7,
    }
    try:
        res = requests.post(url, json=data, verify=False)
        val = res.json()['choices'][0]['message']['content']
    except Exception as e:
        raise ValueError("vllm server req_eval_pipeline error: %s", e)
    
    try:
        val = extract_json_from_response(val)
    except Exception as e:
        raise ValueError("extract_json_from_response error: %s", e)

    if not val:
        raise ValueError("extract_json_from_response error: %s", val)

    if len(item['batch_tasks']) != len(val):
        raise ValueError("len(item['batch_tasks']) != len(val)")
    for i in val:
        if i['conversation_idx'] >= len(item['batch_tasks']):
            raise ValueError("conversation_idx >= len(item['batch_tasks'])")

    # val['model_info'] = model_info
    item['res'] = val
    return item

# sft gen rewrite reply step1
@script.command("find_rewrite_reply_ctx")
@click.option("--only_first_order", default=True)
def find_rewrite_reply_ctx(only_first_order):
    from template.empathy_prompt import generate_empathy_prompt_en, generate_empathy_prompt2_en, generate_empathy_prompt3_en 
    path = tools.path_choose("./tmp", ["user_need_empathy_ctx"])
    user_need_empath_ctx_ids = tools.load_jsonl(path)
    corpus = tools.load_jsonl("/data2/public/data/corpus_merge_data.jsonl.0426")
    pair_id2corpus = {i['info']['pair_id']: i for i in corpus}
    tasks = []
    for i in user_need_empath_ctx_ids:
        pair_id, msg_idx = i.split("_")
        msg_idx = int(msg_idx)
        pair_msgs = pair_id2corpus[pair_id]['conversation']
        if msg_idx < 5:
            continue
        if msg_idx < 10 and random.random() < 10:
            continue
        if msg_idx > 100 and only_first_order:
            continue
        pair_first_order_id = None
        for j in pair_msgs:
            if j['order_id']:
                pair_first_order_id = j['order_id']
                break
        if pair_msgs[msg_idx]['order_id'] != pair_first_order_id and only_first_order:
            continue
        msc_dict = pair_msgs[max(0, msg_idx-23):msg_idx+1]
        msc_prompt = psychic_tool.build_msc_prompt_by_msc_dict(msc_dict)
        # template = generate_empathy_prompt_en if random.random() < 0.5 else generate_empathy_prompt2_en
        template = generate_empathy_prompt3_en
        prompt = template.format(msc_prompt=msc_prompt)
        tasks.append(dict(
            pair_id=pair_id,
            msg_idx=msg_idx,
            prompt=prompt,
        ))
    
    random.shuffle(tasks)
    tasks = tasks[20000:30000]
    tools.display_distribution([i['msg_idx'] for i in tasks], title="用户共情ctx踩点分布")
    tools.save2jsonl(tasks, "/tmp/empathy_gen_rewrite_reply.p2.jsonl", time_str="%m%d")

# sft gen rewrite reply step2 干
@script.command("gen_rewrite_reply")
@click.option("--check_count", default=3)
def gen_rewrite_reply(check_count):
    path = tools.path_choose("/tmp", ["empathy_gen_rewrite_reply"])
    tasks = tools.load_jsonl(path)
    func = partial(gpt_api_provider.request_qwen_max, temperature=0.9)
    def warp_func(item):
        res = func(item['prompt'])
        item['rewrite_reply'] = res
        return item

    for k in random.choices(tasks, k=check_count):
        k = warp_func(k)
        import pdb;pdb.set_trace()

    save_path = path.replace("./tmp", "./save")
    save_path += ".done"
    tools.execute_tasks_concurrently_for_item(tasks, warp_func, timeout=30, max_workers=20, append_path=save_path, append_time_str="")

@script.command("build_sft_rewrite")
def build_sft_rewrite():
    paths = ['./save/empathy_gen_rewrite_reply.jsonl.0526.done', "./save/empathy_gen_rewrite_reply.p2.jsonl.0526.done"]
    data = []
    for p in paths:
        data.extend(tools.load_jsonl(p))
    
    samples = []
    for k in data:
        if "i can feel" in k['rewrite_reply'].lower() and random.random() < 0.5:
            continue
        if "dear" in k['rewrite_reply'].lower() and random.random() < 0.5:
            continue
        samples.append(dict(
            pair_id=k['pair_id'],
            msg_idx=k['msg_idx'],
            rewrite_text=k['rewrite_reply'],
            rw_type='empathy_rewrite',
            sample_reason='empathy_ctx',
        ))
    tools.save2jsonl(samples, "/tmp/empathy_rewrite_sft.need_merge.jsonl", time_str="%m%d")


# dpo step2: ctx排序，找高优先级的
@script.command("vs_empathy_ctx_by_llm")
@click.option("--debug", default=True)
@time_decorator
def vs_empathy_ctx_by_llm(debug):
    from template.empathy_prompt import ctx_vs_prompt, system_template
    error_count = collections.Counter()

    path = tools.path_choose("./tmp", "dpo1_empathy_ctx_step1_by_sentence")
    data = tools.load_jsonl(path, max_size=10 if debug else None)
    tasks = []
    for idx, item in enumerate(data):
        for negative_msg in item['negative_chunks']:
            origin_msg_idx = item['conversation'].index(negative_msg)
            msc_chunk_dict = item['conversation'][max(0, origin_msg_idx-5):origin_msg_idx+1]
            if not msc_chunk_dict:
                error_count['msc_chunk_dict is empty'] += 1
                continue
            msc_prompt = psychic_tool.build_xml_prompt_by_msc_dict(msc_chunk_dict)
            tasks.append(dict(
                pair_id=item['info']['pair_id'],
                origin_msg_idx=origin_msg_idx,
                origin_msg=negative_msg,
                msc_prompt=msc_prompt,
            ))

    cprint(error_count)
    print("len(ctx): ", len(tasks))
    input("check")
    random.shuffle(tasks)
    after_batch_tasks = []
    epoch = 5
    for _ in range(epoch):
        random.seed(time.time())
        random.shuffle(tasks)
        batch_size = 5
        for i in range(0, len(tasks), batch_size):
            batch_tasks = tasks[i:i+batch_size]
            batch_prompts = []
            for idx, item in enumerate(batch_tasks):
                mm_prompt = item['msc_prompt'].replace("</conversation>", "").replace("<conversation>", "")
                batch_prompts.extend([f"<conversation idx={idx}>", mm_prompt, "</conversation>"])
            prompt = ctx_vs_prompt.format(msc_prompt_batch="\n".join(batch_prompts))
            after_batch_tasks.append(dict(
                batch_tasks = batch_tasks,
                prompt = prompt,
            ))

    cprint(len(after_batch_tasks))
    res = tools.execute_tasks_concurrently_for_item(
        after_batch_tasks,
        func=req_ctx_vs_pipeline,
        timeout=120,
        max_workers=1 if debug else len(empathy_prod_url)*50,
        append_path="/tmp/empathy_ctx_vs_todo.jsonl.tempadd",
    )
    tools.save2jsonl(res, "data/empathy_ctx_vs_todo.jsonl", add_timestamp=True)
    return

def filter_empathy_ctx(msc_dict):
    # 收集最后连续的用户消息
    user_msgs = []
    
    # 从后往前遍历
    for msg in reversed(msc_dict):
        if msg['from_user']:
            # 是用户消息，添加到列表
            user_msgs.append(msg['text'])
            
            # 如果已经收集了3条用户消息，检查它们是否相同
            if len(user_msgs) >= 3:
                if len(set(user_msgs[:3])) == 1:  # 前3条消息完全相同
                    return True
                break  # 已经检查了3条用户消息，且不都相同，退出循环
        else:
            # 遇到非用户消息，中断连续的用户消息序列
            break
    
    return False

# dpo1_empathy_ctx_step3 # 从wbs给的带candidates的数据里面排序, 组pair
@script.command("dpo1_build_empathy_ctx_step3_tasks")
@click.option("--debug", default=False)
@time_decorator
def dpo1_empathy_ctx_step3(debug):
    from template.empathy_prompt import sentence_clf_prompt_v3 as empathy_sentence_system
    from template.empathy_prompt import sentence_clf_rank

    # path = tools.path_choose("./tmp", ["dpo_empathy_ctx_need_candidates"])
    # path = "/tmp/dpo_candidates/need_empathy.s_None_e_None_t_0.9.20250605_0411.jsonl"
    # path = "/tmp/dpo_candidates/reject_empathy.s_None_e_None_t_0.9.20250605_0005.jsonl"
    path = "/data3/public/data/dpo_v8.4_candi/need_empathy.recall_results.135k.jsonl.0-107k"
    path = "/data3/public/data/dpo_v8.4_candi/reject_empathy.recall_results.43k.jsonl"
    path = "/tmp/need_empathy.recall_results.135k_ctx.jsonl.model489.2w_rst.0911"
    path = "/tmp/reject_empathy.recall_results.43k_ctx.jsonl.model489.3w_rst.0911"
    data = tools.load_jsonl(path)
    sft_data = tools.load_jsonl("/data3/public/data/sft_data.sum.v8.1.jsonl")
    # base_corpus = tools.load_jsonl("/data2/public/data/corpus_merge_data.jsonl", max_size=100 if debug else None)
    pair_id2base_data = {i['info']['pair_id']: i for i in sft_data}
    tasks = []
    epoch, batch_size = 3, 10
    ctx_idxs = []
    error_counter = collections.Counter()
    if debug:
        data = data[:30]
    for item in tqdm(data[:20000]):
        # ctx_idx = item['unique_label']['previous_attr']['origin_msg_idx']
        pair_id = item['unique_label']['pair_id']
        msg_idx = item['unique_label']['msg_idx']
        if pair_id not in pair_id2base_data:
            error_counter['pair_id not in pair_id2base_data'] += 1
            continue
        conv = pair_id2base_data[pair_id]['conversation']
        msc_dict = conv[max(0, msg_idx-20):msg_idx+1]
        if filter_empathy_ctx(msc_dict):
            error_counter['filter empathy ctx'] += 1
            logging.info(f"filter empathy ctx: {pair_id} {msg_idx}")
            continue
        # assert msc_dict[-1]['text'] == item['unique_label']['previous_attr']['origin_msg']
        msc_prompt = psychic_tool.build_xml_prompt_by_msc_dict(msc_dict)
        cands = item['output']
        cands = list(set(cands))
        if not cands:
            error_counter['not found candidtes'] += 1
            continue
        ctx_idxs.append(msg_idx)
        for _ in range(epoch):
                random.shuffle(cands)
                for i in range(0, len(cands), batch_size):
                    batch_cands = cands[i:i+batch_size]
                    batch_prompts = []
                    for idx, cand in enumerate(batch_cands):
                        batch_prompts.append(f"<completion idx={idx}>" + cand + "</completion>")
                    batch_prompts = "\n".join(batch_prompts)
                    prompt = sentence_clf_rank.format(msc_prompt=msc_prompt, completion_batch=batch_prompts)
                    tasks.append(dict(
                        pair_id=pair_id,
                        origin_msg_idx=msg_idx,
                        origin_msg="?",
                        candidates=batch_cands,
                        prompt=prompt,
                    ))


    save_path = "/data/shi/gen/empathy_dpo_step3_tasks.jsonl"
    if "reject" in path:
        save_path = "/data/shi/gen/empathy_dpo_step3_tasks.reject.jsonl"
    tools.save2jsonl(tasks, save_path, time_str="%m%d")
    gen_config = dict(
        gen_type="dict",
        require_keys=['sentence', 'idx', 'is_empathy'],
        model_keywords="qwen3b.empathy.lora",
        system_prompt=empathy_sentence_system,
    )
    tools.save2json(gen_config, "/data/shi/gen/empathy_dpo_step3_tasks.json.config", time_str="%m%d")
    return

    urls = tools.auto_find_depoly_urls("qwen3b.empathy.lora")
    assert len(urls) > 0, "urls: %s" % urls
    func = partial(req_empathy_candidates_rank_api, urls=urls)

    print("len(tasks): ", len(tasks))
    print("len(ctxs)", len(ctx_idxs))
    print("error:", error_counter)
    input("check")
    for i in random.choices(tasks, k=1):
        res = func(i)
        print(i['res'])
        import pdb;pdb.set_trace()

    append_path = "/tmp/empathy_candidates_rank.jsonl.done"
    if "reject" in path:
        append_path = "/tmp/empathy_candidates_rank.reject.jsonl.done"
    res = tools.execute_tasks_concurrently_for_item(
        tasks,
        func=func,
        timeout=120,
        max_workers=len(urls)*80,
        append_path=append_path,
        append_time_str="%m%d"
    )
    return

# dpo step4: 组pair
@script.command("dpo1_empathy_final")
@click.option("--strict", default=True)
@click.option("--reverse", default=False) # True 抑制共情
@click.option("--debug", default=False)
def dpo1_empathy_final(strict, reverse, debug):
    """从/gen中选数据，然后会自动组出来pair，reject会自动修改名称, 跑就完事了"""

    # path = tools.path_choose("./save", "empathy_candidates_rank")
    path = tools.path_choose("/data/shi/gen", ["empathy_dpo", "done"])
    if "reject" in path and reverse is False:
        raise ValueError("抑制共情时, reverse应该为True")
    rank_data = tools.load_jsonl(path, max_size=10000 if debug else None)
    # base_corpus = tools.load_jsonl("/data2/public/data/corpus_merge_data.jsonl", max_size=None)
    base_corpus = tools.load_jsonl("/data3/public/data/sft_data.sum.v8.1.jsonl.with_sum")
    pair_id2base_data = {i['info']['pair_id']: i for i in base_corpus}
    err_counter = collections.Counter()
    ctx_ids2candidates = collections.defaultdict(set)
    candidate2is_empathy = collections.defaultdict(list)

    ctx_ids2is_empathy = collections.defaultdict(set)
    ctx_ids2not_empathy = collections.defaultdict(set)
    is_empathy_text_rank = collections.defaultdict(int)
    is_empathy_text_rank_count = collections.defaultdict(int)

    # tools.display_distribution([len(i['candidates']) for i in rank_data])
    # input("check candidates distribution")
    for i in rank_data:
        i['result'] = i['res']
        ctx_ids = i['pair_id'] + "__" + str(i['origin_msg_idx'])
        cands = i['candidates']
        for j in cands:
            ctx_ids2candidates[ctx_ids].add(j)
        rank_res = i['res']
        empathy_texts = []

        if not rank_res:
            err_counter['rank_res is empty'] += 1
            continue

        if not isinstance(rank_res, list):
            err_counter['rank_res is not list'] += 1
            continue

        for j in rank_res:
            if not isinstance(j, dict):
                err_counter['j is not dict'] += 1
                continue

            if "idx" not in j:
                err_counter['idx_not_found'] += 1
                continue
            k = j['idx']
            text = j['sentence']
            if k>=len(cands) or text.strip() != cands[k].strip():
                err_counter['text_idx_not_match'] += 1
                continue
            if "is_empathy" not in j:
                err_counter['is_empathy_not_found'] += 1
                continue
            candidate2is_empathy[ctx_ids+"||"+text].append(j['is_empathy'])
            empathy_texts.append(j)

        if not reverse:
            # 正常组加分项的时候，需要逆序一下，这样质量高的放在后面，加分权重就高
            empathy_texts = empathy_texts[::-1]

        for idx, i in enumerate(empathy_texts, 1):
            is_empathy_text_rank[ctx_ids+"||"+i['sentence']] += idx
            is_empathy_text_rank_count[ctx_ids+"||"+i['sentence']] += 1

    cprint(err_counter)
    for candidate, is_empathy in candidate2is_empathy.items():
        if len(is_empathy) < 3:
            err_counter['置信度不够'] += 1
            continue
        if strict:
            if len(set(is_empathy)) > 1:
                err_counter['strict: 多次判断结果不统一'] += 1
                continue
        flag = tools.get_list_most_item(is_empathy)
        if not isinstance(flag, bool):
            flag = eval(flag)
        if reverse:
            flag = not flag

        ctx_ids, text = candidate.split("||")
        target = ctx_ids2is_empathy[ctx_ids] if flag else ctx_ids2not_empathy[ctx_ids]
        target.add(text)

    pair_id2dpo_samples = collections.defaultdict(list)

    lower_bound = 0.8
    all_text_rank_scores = sorted(is_empathy_text_rank.values(), reverse=True)
    lower_bound_score = all_text_rank_scores[int(lower_bound * len(all_text_rank_scores))]

    for ctx_ids in tqdm(ctx_ids2is_empathy, desc="组pair"):
        pair_id, ctx_idx = ctx_ids.split("__")
        ctx_idx = int(ctx_idx)
        empathy_texts = ctx_ids2is_empathy[ctx_ids]
        not_empathy_texts = list(ctx_ids2not_empathy[ctx_ids])

        # 对共情candidate排序
        empathy_texts_ranked = rank_empathy_candidates(
            ctx_ids, 
            empathy_texts, 
            is_empathy_text_rank, 
            is_empathy_text_rank_count, 
            filter=True, filter_threshold=2, lower_bound_score=lower_bound_score
        )
        empathy_texts = empathy_texts_ranked
        if not empathy_texts:
            err_counter['ctx_ids: 没有正样本'] += 1
            continue
        # remove ?
        empathy_texts = [i for i in empathy_texts if "?" not in i]
        dpo_item = deepcopy(pair_id2base_data[pair_id])
        dpo_pairs = []
        for i in range(1, len(empathy_texts)):
            if reverse:
                # 抑制dpo的时候不需要这个
                break
            dpo_pairs.append(dict(
                chosen=empathy_texts[i-1],
                rejected=empathy_texts[i],
                pair_type='better_empathy_text',
            ))
        not_empathy_texts = random.choices(not_empathy_texts, k=min(len(not_empathy_texts), len(empathy_texts)))
        not_empathy_texts = list(set(not_empathy_texts))
        for et in empathy_texts:
            for net in not_empathy_texts:
                dpo_pairs.append(dict(
                    chosen=et,
                    rejected=net,
                    pair_type='empathy_vs_not_empathy' if not reverse else 'not_empathy_vs_empathy',
                ))

        if ctx_idx + 1 >= len(dpo_item["conversation"]):
            err_counter['ctx_idx: 超出范围'] += 1
            continue

        ctx = dpo_item["conversation"][max(0, ctx_idx-20):ctx_idx+1]
        if filter_empathy_ctx(ctx):
            err_counter['filter empathy ctx'] += 1
            continue
        dpo_sample = dict(
            msg_idx=ctx_idx + 1,
            origin_text=dpo_item["conversation"][ctx_idx + 1]["text"],
            dpo_pairs=dpo_pairs,
            sample_reason='empathy_ctx' if not reverse else 'suppress_empathy_ctx',
            ranked_empathy_texts=empathy_texts_ranked,
            not_empathy_texts=not_empathy_texts,
        )
        pair_id2dpo_samples[pair_id].append(dpo_sample)

    cprint(err_counter)
    dpo_data = []
    pair_counts = 0
    dpo_pair_counter = collections.Counter()
    for pair_id, samples in pair_id2dpo_samples.items():
        dpo_item = deepcopy(pair_id2base_data[pair_id])
        dpo_item['dpo_samples'] = samples
        if "first_order_msc_dict" in dpo_item:
            del dpo_item['first_order_msc_dict']

        dpo_data.append(dpo_item)
        pair_counts += sum([len(i['dpo_pairs']) for i in samples])

        for j in samples:
            for k in j['dpo_pairs']:
                dpo_pair_counter[k['pair_type']] += 1

    cprint(
        "dpo final: len(pair): {} len(ctx): {}, len(dpo_pairs): {}, pair_counter: {}".format(
            len(dpo_data),
            sum([len(i["dpo_samples"]) for i in dpo_data]),
            pair_counts,
            dpo_pair_counter,
        )
    )
    cprint(dpo_pair_counter)
    if not os.path.exists("/tmp/sft_dpo_check"):
        os.makedirs("/tmp/sft_dpo_check")
    save_path = "/tmp/sft_dpo_check/dpo_empathy.jsonl"
    if reverse:
        save_path = "/tmp/sft_dpo_check/dpo_suppress_empathy.jsonl"
    if strict:
        save_path.replace(".jsonl", ".strict.jsonl")
    tools.save2jsonl(dpo_data, save_path, time_str="%m%d")


def rank_empathy_candidates(
    ids, texts, text_rank, text_rank_count, filter=True, filter_threshold=0.5, lower_bound_score=10
):
    text2score = {}
    for txt in texts:
        key = ids + "||" + txt
        if text_rank[key] < lower_bound_score:
            continue
        base_score = text_rank[key] / text_rank_count[key]
        text2score[txt] = base_score

    res = sorted(text2score.items(), key=lambda x: x[1], reverse=True)
    if filter:
        filter_res = []
        for j in res:
            if not filter_res:
                filter_res.append(j)
                continue
            if filter_res[-1][1] - j[1] > filter_threshold:
                filter_res.append(j)
            else:
                pass
        res = filter_res
    return [i[0] for i in res]

# csb新的prompt跑一遍数据看看
@script.command("process_empathy_sentence")
def process_empathy_sentence():
    from template.empathy_prompt import sentence_clf_prompt_v3
    data = tools.load_jsonl("data/dpo_data_empathy_sentence_step2.jsonl.0321")
    tasks = []
    for item in tqdm(data):
        for k in item['sft_samples'][:1]:
            msc_dict = item['conversation'][:k['msg_idx']]
            stand_msc = [[i['from_user'], i['text']] for i in msc_dict]
            msc_prompt = psychic_tool.build_msc_prompt(stand_msc)
            response_prompt = "Advisor: " + k['origin_text']
            prompt = sentence_clf_prompt_v3.format(msc_prompt=msc_prompt, response_prompt=response_prompt)
            tasks.append(dict(
                data_id=item['info']['pair_id'] + "_" + str(k['msg_idx']),
                prompt=prompt,
                msc_dict=msc_dict+[item['conversation'][k['msg_idx']]],
            ))

    random.shuffle(tasks)
    tasks = tasks[:1000]
    func = partial(gpt_api_provider.request_qwen_max, timeout=120, temperature=0.7, max_tokens=2)
    res = tools.execute_tasks_concurrently(tasks, "prompt", func, result_key="result", timeout=120, max_workers=5)
    for i in res:
        del i['prompt']

    tools.save2jsonl(res, "./tmp/empathy_sentence_clf_result.jsonl", add_timestamp=True)


def vllm_model_info(base_url):
    base_url = base_url.strip("/")
    url = base_url + "/models"
    rsp = requests.get(url, verify=False)
    resp = rsp.json()
    model_info = resp.get('data', [{}])[0].get('id', '')
    return model_info

@backoff.on_exception(backoff.expo, Exception, max_time=60, max_tries=5)
def req_empathy_candidates_rank_api(item, urls):
    from template.empathy_prompt import sentence_clf_prompt_v3 as empathy_sentence_system
    base_url = random.choice(urls)
    model_info = vllm_model_info(base_url)
    assert "qwen3b.empathy.lora" in model_info, "model_info: {}".format(model_info)
    # print(model_info)
    url = base_url + "/chat/completions"
    user_prompt = item['prompt']
    data = {
        "model": model_info,
        "messages": [
            {"role": "system", "content": empathy_sentence_system},
            {"role": "user", "content": user_prompt.strip()}
        ],
        "temperature": 0.3,
    }
    try:
        res = requests.post(url, json=data, verify=False)
        val = res.json()['choices'][0]['message']['content']
        val = eval(val)
    except Exception as e:
        raise e
    item['res'] = val
    return item

def req_empathy_ctx_rank_task_api(user_prompt):
    from template.empathy_prompt import system_template
    base_url = "?"
    model_info = vllm_model_info(base_url)
    # print(model_info)
    url = base_url + "/chat/completions"
    data = {
        "model": model_info,
        "messages": [
            {"role": "system", "content": system_template},
            {"role": "user", "content": user_prompt.strip()}
        ],
        "temperature": 0.3,
    }
    try:
        res = requests.post(url, json=data, verify=False)
        val = res.json()['choices'][0]['message']['content']
        val = eval(val)
        return val
    except Exception as e:
        print(e)
        return None

# dpo1.1_empathy_ctx_step2, 使用微调的qwen3b跑rank
@script.command("rank_empathy_ctx")
@click.option("--debug", default=True)
def rank_empathy_ctx(debug):
    from template.empathy_prompt import ctx_vs_prompt, system_template
    error_count = collections.Counter()

    base_data = tools.load_jsonl("/data2/public/data/corpus_merge_data.jsonl", max_size=1000 if debug else None)
    tasks = []
    user_msgs = []
    for item in base_data:
        for j in item['conversation']:
            if j['from_user'] and len(j['text'].split()) > 5:
                user_msgs.append(j['text'])

    # tokenizer
    from transformers import pipeline, AutoTokenizer
    model_path = "/data2/public/models/twitter-roberta-base-sentiment-latest"
    sentiment_task = pipeline("sentiment-analysis", model=model_path, tokenizer=model_path, device="cuda:1")
    tokenizer = AutoTokenizer.from_pretrained(model_path)

    token_lens = [len(tokenizer.encode(i)) for i in user_msgs]
    user_msgs = [i for idx, i in enumerate(user_msgs) if token_lens[idx] < 512]
    user_msg_sentiment = []
    batch_size = 64
    print("start process sentiment")
    for idx in trange(0, len(user_msgs), batch_size, desc="process sentiment"):
        batch_user_msgs = user_msgs[idx:idx+batch_size]
        batch_user_msg_sentiment = sentiment_task(batch_user_msgs, batch_size=128)
        user_msg_sentiment.extend(batch_user_msg_sentiment)

    user_msg2sentiment = {}
    for text, i in zip(user_msgs, user_msg_sentiment):
        user_msg2sentiment[text] = i['label']

    for idx, item in enumerate(base_data):
        for idx_j, msg in enumerate(item['conversation']):
            if user_msg2sentiment.get(msg['text'], 'positive') == 'positive':
                continue
            origin_msg_idx = idx_j
            msc_chunk_dict = item['conversation'][origin_msg_idx-5:origin_msg_idx+1]
            msc_prompt = psychic_tool.build_xml_prompt_by_msc_dict(msc_chunk_dict)
            tasks.append(dict(
                pair_id=item['info']['pair_id'],
                origin_msg_idx=origin_msg_idx,
                origin_msg=msg['text'],
                msc_prompt=msc_prompt,
            ))

    print("len(ctx): ", len(tasks))
    random.shuffle(tasks)
    # tasks = tasks[:50000]
    after_batch_tasks = []
    epoch = 10
    for _ in range(epoch):
        random.seed(time.time())
        random.shuffle(tasks)
        batch_size = 5
        for i in range(0, len(tasks), batch_size):
            batch_tasks = tasks[i:i+batch_size]
            batch_prompts = []
            for idx, item in enumerate(batch_tasks):
                mm_prompt = item['msc_prompt'].replace("</conversation>", "").replace("<conversation>", "")
                batch_prompts.extend([f"<conversation idx={idx}>", mm_prompt, "</conversation>"])
            prompt = ctx_vs_prompt.format(msc_prompt_batch="\n".join(batch_prompts))
            after_batch_tasks.append(dict(
                batch_tasks = batch_tasks,
                prompt = prompt,
            ))

    print("error count: ", error_count)
    print("len(after_batch_tasks): ", len(after_batch_tasks))
    input("check")

    res = tools.execute_tasks_concurrently(after_batch_tasks, "prompt", req_empathy_ctx_rank_task_api, result_key="result", timeout=120, max_workers=80)
    for i in res:
        del i['prompt']

    tools.save2jsonl(res, "./tmp/empathy_ctx_rank_by_qwen3b.jsonl", add_timestamp=True)

@script.command("check_rank_ctx")
def check_rank_ctx():
    path = tools.path_choose("./tmp", "empathy_ctx_rank_by_qwen3b.jsonl")
    data = tools.load_jsonl(path)
    unique_id2rank = collections.defaultdict(list)
    unique_id2type = collections.defaultdict(list)
    unique_id2emotion = collections.defaultdict(list)
    for item in data:
        conv_idx2unique_id = {}
        for idx, k in enumerate(item['batch_tasks']):
            unique_id = k['pair_id'] + "_" + str(k['origin_msg_idx'])
            conv_idx2unique_id[idx] = unique_id
        if not item['result']:
            continue
        for idx, r in enumerate(item['result']):
            unique_id = conv_idx2unique_id[r['conversation_idx']]
            unique_id2rank[unique_id].append(len(item['result']) - idx)
            if "emotion_priority" not in r:
                continue
            type = r['emotion_priority'][0]
            unique_id2type[unique_id].append(type)
            if 'emotion_state' in r:
                unique_id2emotion[unique_id].append(r['emotion_state'])
                # print("keys: ", r.keys())

    base_corpus = tools.load_jsonl("/data2/public/data/corpus_merge_data.jsonl")
    pair_id2base_corpus = {}
    for item in base_corpus:
        pair_id2base_corpus[item['info']['pair_id']] = item
    
    final_data = []
    for unique_id in unique_id2rank:
        pair_id, origin_msg_idx = unique_id.split("_")
        origin_msg_idx = int(origin_msg_idx)
        rank = sum(unique_id2rank[unique_id])/len(unique_id2rank[unique_id])
        type = tools.get_list_most_item(unique_id2type[unique_id])
        confidence = unique_id2type[unique_id].count(type)/len(unique_id2type[unique_id])
        emotions = unique_id2emotion[unique_id]
        final_data.append(dict(
            pair_id=pair_id,
            data_id=unique_id,
            msc_dict=pair_id2base_corpus[pair_id]['conversation'][max(origin_msg_idx-5, 0):origin_msg_idx+1],
            origin_msg_idx=origin_msg_idx,
            rank=rank,
            type=type,
            confidence=confidence,
        ))

    final_data = sorted(final_data, key=lambda x: (x['rank'], x['confidence']), reverse=True)
    tools.save2jsonl(final_data, "/tmp/empathy_ctx_rank_by_qwen3b_final.jsonl", time_str="%m%d")


@script.command("check_base_data")
def check_base_data():
    path = "/data2/public/data/gpt_score_filtered_base_data.20250501.jsonl"
    corpus = tools.load_jsonl(path)
    # rates = []
    # for k in corpus:
    #     pt_range_count = 0
    #     for p in k['pt_samples']:
    #         p_range = p['msg_idx_range']
    #         pt_range_count += p_range[1] - p_range[0]
    #     rate = pt_range_count / len(k['conversation']) * 100
    #     rates.append(rate)
    # tools.display_distribution(rates)

    cprint("total_paris: ", len(corpus))
    pair_msg_lens = []
    for k in corpus:
        pair_msg_lens.append(len(k['conversation']))
    tools.display_distribution(pair_msg_lens)
    paths = [
        "/data2/public/data/corpus_merge_data.jsonl.0415",
        "/data2/public/data/corpus_merge_data.jsonl.0422",
        "/data2/public/data/corpus_merge_data.jsonl.0426",
        "/data2/public/data/gpt_score_filtered_base_data.20250501.jsonl",
    ]
    for path in paths:
        corpus = tools.load_jsonl(path)

    corpus = tools.load_jsonl(path)
    cprint("total_paris: ", len(corpus))
    pair_msg_lens = []
    for k in corpus:
        pair_msg_lens.append(len(k['conversation']))
    tools.display_distribution(pair_msg_lens)


@script.command("export_dpo_ctx_ids")
def export_dpo_ctx_ids():
    # for reject empathy
    data = []
    sft_empathy_data = tools.load_jsonl("./tmp/empathy_sft_data.jsonl.0513")
    for i in sft_empathy_data:
        pair_msg_idxs = []
        for j in i['sft_samples']:
            pair_msg_idxs.append(j['msg_idx']+1)
        data.append(dict(
            pair_id=i['info']['pair_id'],
            msg_idxs=pair_msg_idxs,
        ))
    tools.save2jsonl(data, "/tmp/dpo_candidatas.shiluan.reject_empathy.jsonl", time_str="%m%d")

    data = []
    need_empathy_data = tools.load_jsonl("./tmp/user_need_empathy_ctx.jsonl.0513")
    pair_id2msg_idxs = collections.defaultdict(list)
    for i in need_empathy_data:
        pair_id, msg_idx = i.split("_")
        pair_id2msg_idxs[pair_id].append(int(msg_idx))
    for pair_id, msg_idxs in pair_id2msg_idxs.items():
        data.append(dict(
            pair_id=pair_id,
            msg_idxs=[i for i in msg_idxs if i > 5],
        ))
    tools.save2jsonl(data, "/tmp/dpo_candidatas.shiluan.need_empathy.jsonl", time_str="%m%d")

@script.command("filter_empathy_dpo")
def filter_empathy_dpo():
    # 发现的一些小badcase ，二次过滤
    dpo_path = tools.path_choose("/tmp/sft_dpo_check", "empathy")
    dpo_data = tools.load_jsonl(dpo_path)

    counter = collections.Counter()
    user_pair, ctx_nums, dpo_pairs= len(dpo_data), 0, 0
    for item in dpo_data:
        for k in item['dpo_samples']:
            ctx_nums += 1
            new_pairs = []
            for p in k['dpo_pairs']:
                if "?" not in p['chosen']:
                    new_pairs.append(p)
                else:
                    counter['filter ?'] += 1
            k['dpo_pairs'] = new_pairs
            dpo_pairs += len(new_pairs)

    cprint("user_pair: ", user_pair)
    cprint("ctx_nums: ", ctx_nums)
    cprint("dpo_pairs: ", dpo_pairs)
    cprint("counter: ", counter)
    tools.save2jsonl(dpo_data, dpo_path)


@script.command("format_dpo_data2clf_data")
@click.option("--debug", default=True)
@click.option("--drop_badcase", default=True) #模型输出长度跟输入的长度不匹配
@click.option("--strict", default=True)
def format_dpo_data2clf_data(debug, drop_badcase, strict):
    paths = [
        "/data/shi/gen/empathy_dpo_step3_tasks.jsonl.0911.done",
        "/data/shi/gen/empathy_dpo_step3_tasks.reject.jsonl.0911.done"
    ]
    data = []
    for i in paths:
        data.extend(tools.load_jsonl(i, max_size=10000 if debug else None))
    
    counter = Counter()
    ctx_id2text2is_empathy = collections.defaultdict(lambda : collections.defaultdict(list))
    for i in data:
        ctx_id = i['pair_id'] + "_" + str(i['origin_msg_idx'])
        if drop_badcase and len(i['res']) != len(i['candidates']):
            counter['drop_badcase'] += 1
            continue
        for j in i['res']:
            try:
                ctx_id2text2is_empathy[ctx_id][i['candidates'][j['idx']]].append(j['is_empathy'])
            except Exception as e:
                counter[f'exception: {e}'] += 1
                continue
    
    global_text_set = set()
    data = []
    for ctx_id, text2is_empathy in ctx_id2text2is_empathy.items():
        if len(text2is_empathy.keys()) <= 1:
            counter['ctx candidates < 1'] += 1
            continue
        res = []
        for text, flags in text2is_empathy.items():
            if text in global_text_set:
                counter['global_text_set'] += 1
                continue
            global_text_set.add(text)
            if len(set(flags)) == 1 and strict:
                counter['strict: 多次判断结果不统一'] += 1
                continue
            flag = tools.get_list_most_item(flags)
            if flag is None:
                counter['flag is None'] += 1
                continue
            res.append(dict(text=text, label=flag))
        data.append(dict(ctx_id=ctx_id, res=res))
    
    tools.rich_print_counter(counter)
    cprint(f"len(ctx): {len(data)}, total_samples: {sum([len(i['res']) for i in data])}")
    input("check")
    # tools.save2jsonl(data, "/tmp/empathy_dpo_clf_data.jsonl", time_str="%m%d")
    base_data = tools.load_jsonl("/data3/public/data/v6_v8_src/base_train.sum.v8.jsonl")
    pair_id2msc_dict = {i['info']['pair_id']: i['conversation'] for i in base_data}

    counter = Counter()
    test_pair_ids = []

    train_data = []
    test_data = []
    for i in data:
        pair_id = i['ctx_id'].split("_")[0]
        if len(test_pair_ids) < 1000:
            test_pair_ids.append(pair_id)
            
        msc_dict = pair_id2msc_dict[pair_id]
        msg_idx = int(i['ctx_id'].split("_")[1])
        msc_dict = msc_dict[:msg_idx]
        i['msc_dict'] = msc_dict
        msc_prompt = psychic_tool.build_msc_prompt_by_msc_dict(msc_dict[-23:])
        res = train_data if pair_id not in test_pair_ids else test_data
        for j in i['res']:
            text, label = j['text'], j['label']
            input_text = msc_prompt.strip() + "\n<clf>\n" + "Advisor: " + text
            counter[f'label: {label}'] += 1
            res.append(dict(
                input=input_text,
                clf_text=text,
                label=label,
                label_name='is_empathy' if label else "not_empathy",
                pair_id=pair_id,
                msg_idx=msg_idx
            ))

    tools.rich_print_counter(counter)
    tools.save2jsonl(train_data, "./release_data/empathy_clf.train.jsonl", time_str="%m%d")
    tools.save2jsonl(test_data, "./release_data/empathy_clf.test.jsonl", time_str="%m%d")
    
@script.command("stat_empathy_rank")
@click.option("--debug", default=True)
def stat_empathy_rank(debug):
    path = "/data/shi/gen/empathy_completion_rank.jsonl.0916.done"
    data = tools.load_jsonl(path, max_size=10000 if debug else None)
    counter = Counter()

    def extract_completion(str):
        """从包含多个completion标签的字符串中提取所有completion内容"""
        import re

        pattern = r'<completion idx=(\d+)>(.*?)</completion>'
        matches = re.findall(pattern, str, re.DOTALL)

        completions = []
        for idx, content in matches:
            cleaned_content = re.sub(r'\s+', ' ', content.strip())
            completions.append(cleaned_content)
        return completions

    counter = Counter()

    for item in data:
        is_empathy_flags = [i['is_empathy'] for i in item['res']]
        if len(set(is_empathy_flags)) == 1:
            counter['all_empathy_flags_are_the_same'] += 1
            continue

        completions = extract_completion(item['prompt'])
        if len(completions) != len(item['res']):
            counter['completions_len_not_match'] += 1
            continue

        for i in item['res']:
            if i['is_empathy']:
                counter[f'empathy_type: {i["empathy_type"]}'] += 1
            else:
                counter['not_empathy'] += 1
    tools.rich_print_counter(counter)

@script.command("format_es_candidate2clf_train_data")
@click.option("--debug", default=True)
def format_es_candidates2clf_train_data(debug):
    """es candidate 转化为分类器训练数据"""
    paths = os.listdir("/tmp/es_v2_1_candidates/")
    paths = [os.path.join("/tmp/es_v2_1_candidates/", i) for i in paths]
    counter = Counter()

    test_pair_ids = set()
    test_pair_ids_empathy = set()
    train_data = []
    test_data = []

    text_set = set()

    for path in tqdm(paths):
        data = tools.load_jsonl(path, max_size=10000 if debug else None)
        for item in data:
            pair_id = item['info']['pair_id']
            if not item['msc_dict']:
                counter['msc_dict is empty'] += 1
                continue
            if 'multi_res' not in item:
                counter['multi_res is empty'] += 1
                continue

            is_empathy = "A4.1" in path or "A4.2" in path
            label = "empathy" if is_empathy else "not_empathy"
            if is_empathy and len(test_pair_ids_empathy) < 100:
                test_pair_ids_empathy.add(pair_id)
            elif not is_empathy and len(test_pair_ids) < 100:
                test_pair_ids.add(pair_id)

            all_advisor_msgs = [i for i in item['msc_dict'] if not i['from_user']]
            if len(all_advisor_msgs) <= 0:
                counter['advisor_msgs is empty'] += 1
                continue

            if is_empathy:
                texts = item['multi_res']
            else:
                texts = [item['multi_res'][0]]

            target_res = train_data if pair_id not in test_pair_ids else test_data
            for text in texts:
                # input_text = psychic_tool.build_msc_prompt_by_msc_dict(msc_dict) + "\n<clf>\n" + "Advisor: " + text
                if text in text_set:
                    continue
                text_set.add(text)
                input_text = text
                target_res.append(dict(
                    input=input_text,
                    clf_text=text,
                    label=label,
                    label_name=label,
                    pair_id=pair_id,
                ))
    
    robot_before_reading_ctx = tools.load_jsonl("/data/shi/repos/light-data/tmp/robot_ctx_and_output.jsonl.0911", max_size=30000)
    for item in robot_before_reading_ctx:
        order_id = item['order_id']
        user_id, star_id, ts_ms = order_id.split("_")
        pair_id = f"{user_id}_{star_id}"
        for text in item['output']:
            if text in text_set:
                continue
            text_set.add(text)
            train_data.append(dict(
                input=text,
                clf_text=text,
                label="not_empathy",
                label_name="not_empathy",
                pair_id=pair_id,
            ))

    dpo_paths = [
        "/tmp/sft_dpo_check/dpo_empathy.jsonl.0731",
        "/tmp/sft_dpo_check/dpo_empathy.jsonl.0911",
    ]
    dpo_data = []
    for path in dpo_paths:
        dpo_data.extend(tools.load_jsonl(path))
    all_empathy_texts = []
    all_not_empathy_texts = []
    for item in dpo_data:
        for sample in item['dpo_samples']:
            for pair in sample['dpo_pairs']:
                if pair['pair_type'] != 'empathy_vs_not_empathy':
                    continue
                forbid_keys = ['she', 'he']
                if not any(i in pair['chosen'] for i in forbid_keys):
                    all_empathy_texts.append(pair['chosen'])
                all_not_empathy_texts.append(pair['rejected'])
    for idx, text in enumerate(all_empathy_texts):
        if text in text_set:
            continue
        text_set.add(text)
        target_data = train_data if idx > 1000 else test_data
        target_data.append(dict(
            input=text,
            clf_text=text,
            label="empathy",
            label_name="empathy",
            pair_id=pair_id,
        ))
    for idx, text in enumerate(all_not_empathy_texts):
        if text in text_set:
            continue
        text_set.add(text)
        target_data = train_data if idx > 1000 else test_data
        target_data.append(dict(
            input=text,
            clf_text=text,
            label="not_empathy",
            label_name="not_empathy",
            pair_id=pair_id,
        ))

    tools.rich_print_counter(counter)
    tools.rich_print_counter(Counter([i['label'] for i in train_data]), "train_data")
    tools.rich_print_counter(Counter([i['label'] for i in test_data]), "test_data")
    tools.save2jsonl(train_data, "./release_data/empathy_clf.train.jsonl.v3.3.only_text")
    tools.save2jsonl(test_data, "./release_data/empathy_clf.test.jsonl.v3.3.only_text")

@script.command("export_find_empathy_sentence_tasks")
def export_find_empathy_sentence_tasks():
    path = "/data/shi/repos/prompt_engine/tmp/annotations.jsonl"
    data = tools.load_jsonl(path)
    counter = Counter()

    tasks = []
    for item in data:
        roles = [i['from_user'] for i in item['msc_dict']]
        if len(set(roles)) != 2:
            counter['skip one role data'] += 1 
            continue
        if item['msc_dict'][-1]['text'] != item['empathy_sentence']:
            import pdb;pdb.set_trace()
        counter[f'{item['human_annotation']}'] += 1
        msc_prompt = psychic_tool.build_msc_prompt_by_msc_dict(item['msc_dict'][:-1])
        tasks.append(dict(
            prompt = prompt_template.sentence_find_v2_1.format(msc_prompt=msc_prompt, sentence=item['empathy_sentence']),
            result = item['human_annotation'],
        ))
    
    gen_config = dict(
        gen_type='dict',
        require_keys=['is_empathy', 'empathy_type'],
        system_prompt=prompt_template.sentence_clf_prompt_v3_2,
        model_keywords="bytedance/seed-oss-36b-instruct",
        generate_config={
            "temperature": 0.7,
            "max_tokens": 4096,
        },
    )

    tools.rich_print_counter(counter)
    tools.save2jsonl(tasks, "/data/shi/gen/empathy/judge_empathy_sentence.jsonl")
    tools.save2json(gen_config, "/data/shi/gen/empathy/judge_empathy_sentence.json.config")
        
@script.command("build_empathy_ctx_clf_task_for_algforge")
def build_empathy_ctx_clf_task_for_algforge():
    # python labels/empathy_ctx_label_studio.py export-annotations --project-id 401 --format jsonl -o ./label_tmp/empathy_2clf_401.jsonl
    # ppython labels/empathy_label_studio.py export-empathy-priority -p 381 -o ./label_tmp/empathy_ctx_3clf_381.jsonl

    path = "./tmp/empathy_ctx_labeled.jsonl"
    paths = [
        "./label_tmp/empathy_ctx_3clf_380.jsonl",
        "./label_tmp/empathy_ctx_3clf_381.jsonl",
        "./label_tmp/empathy_2clf_401.jsonl",
    ]
    data = []
    for path in paths:
        data.extend(tools.load_jsonl(path))
    tasks = []
    for idx, item in enumerate(data):
        if not item['msc_dict'][-1]['from_user']:
            continue

        msc_prompt = psychic_tool.build_msc_prompt_by_msc_dict(item['msc_dict'][-10:])
        if "empathy_priority" in item:
            label = item['empathy_priority'] == '需要共情'
        else:
            label = item['annotation']['empathy_need'] == '需要共情'
        tasks.append(dict(
            global_data_idx=item['task_id'],
            msc_prompt=msc_prompt,
            response_prompt="",
            msc_dict=item['msc_dict'][-10:],
            label=label,
        ))
    tools.rich_print_counter(Counter([i['label'] for i in tasks]))
    tools.save2jsonl(tasks, "../algforge/data_source/empathy_ctx_2clf.0926full.jsonl")

@script.command("build_empathy_ctx_judge_from_predict_output")
def build_empathy_ctx_judge_from_predict_output():
    """看es predict 模型召回出来的ctx是否真的需要共情"""
    path = "./data/empathy_ctx_human_labeled.jsonl"
    path = "./tmp/empathy_sft_data_need_to_check.jsonl"
    tasks = []
    data = tools.load_jsonl(path)

    for item in data:
        del_keys = ['format_prompt', 'multi_res', 'res', 'model_info', 'contain_summary']
        for k in del_keys:
            if k in item:
                del item[k]

        if not item['msc_dict'][-1]['from_user']:
            continue
        msc_prompt = psychic_tool.build_msc_prompt_by_msc_dict(item['msc_dict'][-10:])
        prompt = prompt_template.empathy_ctx_judge_0924.format(msc_prompt=msc_prompt)
        item['prompt'] = prompt
        tasks.append(item)

    tools.save2jsonl(tasks, "/data/shi/gen/empathy_ctx_judge.full_sft.jsonl", time_str="%m%d")
    gen_config = dict(
        gen_type="str",
        model_keywords="deepseek-reasoner",
        generate_config=dict(
            temperature=0.7
        ),
        system_prompt="",
    )
    tools.save2json(gen_config, "/data/shi/gen/empathy_ctx_judge.full_sft.json.config", time_str="%m%d")

@script.command("stat_empathy_ctx_judge_and_convert2clf_data")
def stat_empathy_ctx_judge_and_convert2clf_data():
    path = "/data/shi/gen/empathy_ctx_judge.jsonl.0924.done"
    data = tools.load_jsonl(path)
    counter = Counter()
    clf_data = []
    for item in data:
        item['res'] = item['res'].strip("*")
        counter[item['res']] += 1
        if not item['res']:
            continue
        label = 'need_empathy' if item['res'].lower() == 'true' else 'not_need_empathy'
        msc_prompt = psychic_tool.build_msc_prompt_by_msc_dict(item['msc_dict'][-5:])
        clf_data.append(dict(
            input=msc_prompt,
            clf_text=msc_prompt,
            label=label,
            label_name=label,
            pair_id=item['info']['pair_id'],
        ))
    tools.rich_print_counter(counter, title='原始标签分布')
    random.shuffle(clf_data)

    train_data = clf_data[:-1000]
    test_data = clf_data[-1000:]
    tools.rich_print_counter(Counter([i['label'] for i in train_data]), title='train_data')
    tools.rich_print_counter(Counter([i['label'] for i in test_data]), title='test_data')
    tools.save2jsonl(train_data, "./release_data/empathy_ctx_clf.train.jsonl")
    tools.save2jsonl(test_data, "./release_data/empathy_ctx_clf.test.jsonl")

@script.command("merge_empathy_sft_data")
def merge_empathy_sft_data():
    ctx_ids = set()

    need_to_check = []
    counter = Counter()
    for path in os.listdir("./tmp"):
        if "empathy_sft_data" in path:
            data = tools.load_jsonl(os.path.join("./tmp", path))
            for item in data:
                for sample in item['sft_samples']:
                    ctx_id = item['info']['pair_id'] + "_" + str(sample['msg_idx'])
                    if ctx_id in ctx_ids:
                        counter['ctx_ids repeat'] += 1
                        continue
                    ctx_ids.add(ctx_id)
                    msc_dict = item['conversation'][:sample['msg_idx']]
                    if not msc_dict:
                        counter['msc_dict is empty'] += 1
                        continue
                    if msc_dict[-1]['from_user'] is not True:
                        counter['last_msg_is_not_user'] += 1
                        continue
                    msc_dict = msc_dict[-10:]
                    if not any(i['from_user'] for i in msc_dict):
                        counter['no_user_msg'] += 1
                        continue

                    need_to_check.append(dict(
                        pair_id=item['info']['pair_id'],
                        msg_idx=sample['msg_idx'],
                        msc_dict=msc_dict,
                        sample_reason=sample['sample_reason'],
                    ))

    tools.save2jsonl(need_to_check, "./tmp/empathy_sft_data_need_to_check.jsonl")
    tools.rich_print_counter(counter)

@script.command("stat_llm_and_human_labeled_ctx")
def stat_llm_and_human_labeled_ctx():
    """统计大模型prompt 在人工标注测试集下的精度"""
    from sklearn.metrics import classification_report
    path = tools.path_choose("/data/shi/gen/", ['done', 'empathy_ctx_judge'])
    data = tools.load_jsonl(path)

    true_labels = []
    pred_labels = []
    for item in data:
        true_label = item['empathy_label']
        pred_label = '共情' if item['res'].lower().startswith('true') else '非共情'
        true_labels.append(true_label)
        pred_labels.append(pred_label)
        if pred_label == '共情' and pred_label != true_label:
            cprint(item['msc_dict'][-5:])
            import pdb; pdb.set_trace()
    
    report = classification_report(true_labels, pred_labels, digits=4)
    cprint(report)

@script.command()
def build_empathy_ctx_judge_finetune_data():
    path = "/data/shi/gen/empathy_ctx_judge.full_sft.jsonl.1009.done.deepseek-reasoner"
    data = tools.yield_jsonl(path)
    
    dataset = []
    for item in data:
        msc_prompt = psychic_tool.build_msc_prompt_by_msc_dict(item['msc_dict'][-10:])
        prompt = prompt_template.empathy_ctx_judge_0924_self_train.format(msc_prompt=msc_prompt)
        if item['res'].strip().lower().split() not in ['true', 'false']:
            item['res'] = item['res'].split()[0]

        if item['res'].strip().lower() not in ['true', 'false']:
            continue

        dataset.append(dict(
            conversations=[
                {"role": "system", "content": ""},
                {"role": "user", "content": prompt.strip()},
                {"role": "assistant", "content": "<think>\n" + item['think'].strip() + "\n</think>\n\n" + item['res'].strip()},
            ],
        ))
    tools.save2jsonl(dataset, "./release_data/empathy_ctx_judge_finetune.jsonl")

@script.command()
@click.option("--debug", default=True)
def recall_empathy_ctx_from_online_order(debug):
    gen_config = {
        "gen_type": "str",
        "system_prompt": "",
        "generate_config": {
            "temperature": 0.7,
            "top_p": 0.9,
            "top_k": 20
        },
        "model_keywords": "qw3.4b.empathy_ctx_judge.1010.sft",
    }
    tools.save2json(gen_config, "/data/shi/gen/empathy_ctx_recall_from_robot_ctx.json.config")

    path = "/data/shi/repos/light-data/tmp/robot_ctx_and_output.jsonl.into_reading"
    data = tools.yield_jsonl(path)
    todo_data = []
    for item in data:
        msc_prompt = psychic_tool.build_msc_prompt_by_msc_dict(item['msc_dict'][-10:])
        prompt = prompt_template.empathy_ctx_judge_0924_self_train.format(msc_prompt=msc_prompt)
        if not item['msc_dict']:
            continue
        if not item['msc_dict'][-1]['from_user']:
            continue
        item['prompt'] = prompt
        todo_data.append(item)
        if len(todo_data) > 100 and debug:
            break
    
    tools.save2jsonl(todo_data, "/data/shi/gen/empathy_ctx_recall_from_robot_ctx.jsonl")

@script.command()
def check_empathy_ctx_from_online_order():
    path = "/data/shi/gen/empathy_ctx_recall_from_robot_ctx.jsonl.done"
    counter = Counter()
    for i in tools.yield_jsonl(path):
        res = i['res'].split("</think>")[-1].strip()
        if res not in ['True', 'False']:
            continue
        counter[res] += 1
        # if res=='True':
        #     cprint(i['msc_dict'][-10:])
        #     input("check")
    tools.rich_print_counter(counter)

if __name__ == "__main__":
    script()