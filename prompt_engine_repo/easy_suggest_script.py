import random
from collections import Counter


from pytools.cli import script
from pytools.tools import cprint
from pytools import tools, psychic_tool

from template import easy_suggest as prompt_template


template = """
# background
Now Datetime: {now_datetime}

# memory
{sumary_desc}

# latest conversation
{latest_conversation}
"""


def judge_easy_msg_chunk_type(msc_dict):
    """
    分析对话历史，根据私信模式判断是否存在特定场景.

    msc_dict: List[dict(from_user:bool, text:str, ts_ms:int, is_easy:bool)]
              完整的对话历史. is_easy=True表示私信.

    Returns:
        tuple:
            如果匹配到特定场景，返回 (描述字符串, 开始索引, 结束索引).
             - "用户与顾问私信对聊超过10条且双方均超4条，并在1小时内创建新订单"
             - "订单结束后私信超过10句话"
             - "订单结束之后，用户和顾问某条私信间隔超过了7天，但是后续有下单行为"
            如果没有匹配到任何场景, 返回 (None, -1, -1).
    """
    i = 0
    while i < len(msc_dict):
        # Find the start of a post-order session (is_easy: True)
        if msc_dict[i]['is_easy'] and (i == 0 or not msc_dict[i-1]['is_easy']):
            session_start_idx = i
            
            # Find the end of this session
            session_end_idx = session_start_idx
            while session_end_idx < len(msc_dict) and msc_dict[session_end_idx]['is_easy']:
                session_end_idx += 1
            
            post_order_chunk = msc_dict[session_start_idx:session_end_idx]

            # Rule 3 (New): >10 messages, both parties >4 msgs, new order within 1h
            if len(post_order_chunk) > 10:
                user_msg_count = sum(1 for msg in post_order_chunk if msg.get('from_user'))
                advisor_msg_count = len(post_order_chunk) - user_msg_count

                if user_msg_count >= 4 and advisor_msg_count >= 4:
                    # Check for a new order created within 1 hour
                    if session_end_idx < len(msc_dict) and not msc_dict[session_end_idx]['is_easy']:
                        last_private_msg_ts = post_order_chunk[-1]['ts_ms']
                        new_order_ts = msc_dict[session_end_idx]['ts_ms']
                        one_hour_ms = 60 * 60 * 1000
                        if (new_order_ts - last_private_msg_ts) <= one_hour_ms:
                            return "用户与顾问私信对聊超过10条且双方均超4条，并在1小时内创建新订单", session_start_idx, session_end_idx

            # Rule 1: More than 10 messages after an order (general case)
            if len(post_order_chunk) > 10:
                return "订单结束后私信超过10句话", session_start_idx, session_end_idx

            # Rule 2: Gap of > 7 days between messages, with a subsequent order AFTER the gap
            for k in range(len(post_order_chunk) - 1):
                msg1 = post_order_chunk[k]
                msg2 = post_order_chunk[k+1]
                time_gap_ms = msg2['ts_ms'] - msg1['ts_ms']
                seven_days_ms = 7 * 24 * 60 * 60 * 1000

                if time_gap_ms > seven_days_ms:
                    # Found a >7 day gap. Now check for an order AFTER this gap.
                    # The index of msg2 in the original msc_dict is session_start_idx + k + 1
                    index_after_gap = session_start_idx + k + 2

                    has_subsequent_order = False
                    for order_check_idx in range(index_after_gap, len(msc_dict)):
                        if not msc_dict[order_check_idx]['is_easy']:
                            has_subsequent_order = True
                            break
                    
                    if has_subsequent_order:
                        return "订单结束之后，用户和顾问某条私信间隔超过了7天，但是后续有下单行为", session_start_idx, session_end_idx
            
            i = session_end_idx
        else:
            i += 1
            
    return None, -1, -1


@script.command("gen_easy_suggest_gen_corpus")
def gen_easy_suggest_gen_corpus():
    """从语料里面导出大R 对话 + summary, 去调分场景的prompt"""
    import datetime
    sft_data_path = "/data3/public/data/sft_data.sum.v8.1.jsonl.with_sum"
    sft_data = tools.yield_jsonl(sft_data_path, max_size=None)


    def get_summary_desc_by_idx(summaries, idx):
        last_sum = None
        for i in summaries:
            if i['end_idx'] <= idx:
                last_sum = i['summary']
        return psychic_tool.transfer_last_summary_dict2memory_v4(last_sum)


    final_data = []
    for i in sft_data:
        if not i['summaries']:
            continue
        if len(i['conversation']) < 300:
            continue
        # type_name, start_idx, end_idx = judge_easy_msg_chunk_type(i['conversation'])
        # if type_name:
        #     import pdb;pdb.set_trace()

        all_advisor_easy = [j for j in i['conversation'] if j['is_easy'] and not j['from_user']]
        cprint(all_advisor_easy[-6:])
        input("continue")

        for idx, j in enumerate(i['conversation']):
            if idx < 300:
                continue
            if j['is_easy'] and not i['conversation'][idx-1]['is_easy']:
                sum_desc = get_summary_desc_by_idx(i['summaries'], idx)
                if not sum_desc:
                    continue
                final_data.append(dict(
                    pair_id=i['info']['pair_id'],
                    msc_dict=i['conversation'][idx-23:idx],
                    summary_desc=sum_desc,
                    ctx_type='order end',
                ))

            if j['is_easy'] and j['from_user'] and random.random() < 0.2:
                sum_desc = get_summary_desc_by_idx(i['summaries'], idx)
                if not sum_desc:
                    continue
                final_data.append(dict(
                    pair_id=i['info']['pair_id'],
                    msc_dict=i['conversation'][idx-23:idx],
                    summary_desc=sum_desc,
                    ctx_type='reply user easy',
                ))

    random.shuffle(final_data)
    final_data = final_data[:1000]
    counter = Counter([i['ctx_type'] for i in final_data])
    cprint(counter)
    for i in final_data:
        msc_prompt = psychic_tool.build_msc_prompt_by_msc_dict(i['msc_dict'])

        ts_ms = i['msc_dict'][-1]['ts_ms']
        dt_object = __import__('datetime').datetime.fromtimestamp(ts_ms / 1e3)
        format_str = dt_object.strftime("%Y-%m-%d %H:%M:%S")
        prompt = template.format(
            now_datetime=format_str,
            sumary_desc=i['summary_desc'],
            latest_conversation=msc_prompt,
        )
        i['msc'] = [[j['from_user'], j['text'], j['ts_ms']] for j in i['msc_dict']]
        i['msc_prompt'] = prompt

    tools.save2jsonl(final_data, "./tmp/easy_suggest_debug_corpus.jsonl")


@script.command()
def stat_llm_record():
    """统计线上服务中大模型用的多的prompt类型"""
    path = "./tmp/llm_record.jsonl"
    data = tools.load_jsonl(path)
    counter = Counter()
    msc_lens = []
    for item in data[-100:]:
        counter[item['channel']] += 1
        msc_lens.append(min(len(item['msc_dict']), 23))
    tools.rich_print_counter(counter)
    tools.display_distribution(msc_lens)


@script.command()
def export_diff_online_ctx_prompt_tasks():
    path = "./tmp/llm_record.jsonl"
    data = tools.load_jsonl(path)
    counter = Counter()
    random.shuffle(data)
    tasks = []
    for item in data:
        if len(item['msc_dict']) < 10:
            continue
        if item['channel'] not in ['easy-engage-prompt', 'easy-reject-prompt']:
            continue
        if counter[item['channel']] > 100:
            continue
        counter[item['channel']] += 1
        tasks.append(item)
    
    tasks.append(item)
    tools.save2jsonl(tasks, "./tmp/diff_online_ctx_prompt_tasks.jsonl")

@script.command()
def build_reject_easy_tasks():
    path = "./tmp/llm_record.jsonl"
    data = tools.load_jsonl(path)
    tasks = []
    for item in data:
        if len(item['msc_dict']) < 10:
            continue
        if item['channel'] != 'easy-reject-prompt':
            continue
        origin_resp = dict(
            model=item['model'],
            response=item['response'],
        )
        del_keys = ['system_prompt', 'model', 'response']
        for k in del_keys:
            del item[k]
        item['origin_resp'] = origin_resp
        tasks.append(item)

    gen_config = dict(
        gen_type='str',
        generate_config={
            "max_tokens": 4096,
            "n": 1
        },
        system_prompt=prompt_template.reject_easy_system_0929,
        model_keywords="openai/gpt-oss-120b",
    )
    random.shuffle(tasks)
    tools.save2jsonl(tasks, "/data/shi/gen/reject_easy_tasks.jsonl")
    tools.save2json(gen_config, "/data/shi/gen/reject_easy_tasks.config.json")


if __name__ == "__main__":
    script()
