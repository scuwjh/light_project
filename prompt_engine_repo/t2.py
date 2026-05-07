import os
from collections import Counter

from tqdm import tqdm
from pytools import tools, batch_official_script, deduplicate_text
import collections

paths = [
    "./release_data/es_predict.sft.v2.2.fmtv2.jsonl",
    "./release_data/es_predict.sft.v2.3.jsonl",
    './release_data/es_predict.sft.v2.3.exp1.jsonl',
]

all_texts = []

for path in paths:
    tasks = tools.load_jsonl(path, max_size=1000)
    counter = collections.Counter()
    counter2 = collections.Counter()
    process_stage_label = ['A1.1', 'A1.2', 'A1.3', '6.1']
    for i in tasks:
        counter[i['strategy_label']] += 1
        is_process = i['strategy_label'] in process_stage_label
        counter2[f'is_process = {is_process}'] += 1
        res = batch_official_script.extract_json_from_response(i['conversations'][-1]['value'])
        # assert res[0]['Secondary_label'] == i['Strategy_label']
        for j in res:
            all_texts.append(j['Strategy'])

counter = Counter()
for idx, i in enumerate(tqdm(all_texts)):
    for j in all_texts[idx+1:]:
        if deduplicate_text.levenshtein_dist_rate(i, j) > 0.7:
            counter['levenshtein_dist_rate > 0.7 is True'] += 1
        else:
            counter['levenshtein_dist_rate > 0.7 is False'] += 1

tools.rich_print_counter(counter)