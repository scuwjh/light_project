import os
import sys
import random
import argparse
import json
import numpy as np
import time
import re
import copy
from tqdm import tqdm
from collections import OrderedDict
import pdb
import traceback

import requests
import torch
from sentence_transformers import SentenceTransformer, util
from transformers import BertTokenizer, BertModel

from .tools import request_openai_embedding


# sys.path.insert(0, '..')
from .deduplicate_text import deduplicate_texts

dialg_type = {
    "realtime": 0,
    "question": 1,
    "situation": 2,
    "aq_ask": 3,
    "aq_reply": 4,
    "answer": 5,
}


class Cluster(object):
    def __init__(
        self,
        model_name_or_path,
        batch_size=16,
        limit=60000,
        model_type="sentencetransformer",
        device="cuda:0",
        show_bar=False,
    ):
        if model_type == "bert":
            self.tokenizer = BertTokenizer.from_pretrained(model_name_or_path)
            self.model = BertModel.from_pretrained(model_name_or_path).to(device).half()
            self.model.eval()
        elif model_type == "openai":
            pass
        else:
            self.model = SentenceTransformer(model_name_or_path)

        self.batch_size = batch_size
        self.limit = limit
        self.model_type = model_type
        self.device = device
        self.show_bar = show_bar

    def _get_embed(self, corpus):
        if self.model_type == "bert":
            embed_output = None
            for text in tqdm(corpus, desc="model embedding"):
            # for text in corpus:
                inputs = self.tokenizer(
                    text, return_tensors="pt", max_length=512, truncation=True
                ).to(self.device)

                with torch.no_grad():
                    output = self.model(**inputs, return_dict=True)
                    # embed before activate
                    embed = self.model.pooler.dense(output.pooler_output)
                embed_output = (
                    embed if embed_output is None else torch.cat([embed_output, embed])
                )
            return embed_output
        elif self.model_type == "openai":
            corpus_embeddings = request_openai_embedding(corpus)
            return corpus_embeddings
        else:
            try:
                corpus_embeddings = self.model.encode(
                    corpus,
                    batch_size=self.batch_size,
                    show_progress_bar=False,
                    convert_to_tensor=True,
                    device=self.device,
                )
            except:
                traceback.print_exc()
                pdb.set_trace()
            return corpus_embeddings

    def _cluster(
        self,
        corpus,
        threshold=0.6,
        min_community_size=3,
        init_max_size=1000,
        limit=False,
    ):
        if limit:
            corpus = corpus[: self.limit]

        corpus_embeddings = self._get_embed(corpus)

        if init_max_size > len(corpus) // 2:
            init_max_size = len(corpus) // 2
        # print("corpus embeddings", corpus_embeddings.shape)
        return util.community_detection(
            corpus_embeddings,
            threshold=threshold,
            min_community_size=min_community_size,
            show_progress_bar=self.show_bar
        )

    def cluster(
        self,
        corpus,
        threshold=0.6,
        min_community_size=3,
        init_max_size=1000,
        return_dict=False,
        show_bar=False,
    ):
        if self.limit < 1:
            return self._cluster(corpus, threshold, min_community_size, init_max_size)

        if len(corpus) <= self.limit:
            return self._cluster(corpus, threshold, min_community_size, init_max_size)

        # sub batch
        batch_idxs = list(range(0, len(corpus), self.limit))
        batch_clusters = []
        cluster_merge_corpus = []
        cluster_merge_corpus_idx = []

        for bi in tqdm(batch_idxs, desc="cluster_batch"):

            batch_corpus = corpus[bi : bi + self.limit]
            if len(batch_corpus) < 0:
                continue
            batch_rst = self._cluster(
                batch_corpus, threshold, min_community_size, init_max_size
            )
            batch_clusters.append(batch_rst)

            for cluster in batch_rst:
                txts = [batch_corpus[i] for i in cluster]
                txts_idx = [bi + i for i in cluster]
                txts_size = [len(i) for i in txts]
                mid_i = np.argsort(txts_size)[len(txts_size) // 2]
                cluster_merge_corpus.append(txts[mid_i])
                cluster_merge_corpus_idx.append(txts_idx[mid_i])

        merge_clusters = self._cluster(
            cluster_merge_corpus, threshold, min_community_size, init_max_size
        )
        # merge all the clusters
        merge_idx_dict = {}
        for idx, merge_cluster in enumerate(tqdm(merge_clusters, desc="merge_clusters")):
            global_idxs = [cluster_merge_corpus_idx[i] for i in merge_cluster]
            for gid in global_idxs:
                merge_idx_dict[gid] = idx

        clusters = []
        merged_sets = {}
        merge_global_idx = 0
        for bi, batch_cluster in zip(batch_idxs, batch_clusters):
            for cluster in batch_cluster:
                global_idxs = [bi + i for i in cluster]
                merge_idx = cluster_merge_corpus_idx[merge_global_idx]
                merge_global_idx += 1

                if merge_idx not in merge_idx_dict:
                    # not merged
                    clusters.append(global_idxs)
                    continue

                merged_cluster_idx = merge_idx_dict[merge_idx]
                merged_sets.setdefault(merged_cluster_idx, []).extend(global_idxs)

        # append merged sets
        for merged_set in merged_sets.values():
            clusters.append(merged_set)

        return clusters


def get_file_list(path, ext):
    files = []
    for maindir, subdir, file_name_list in os.walk(path):
        for filename in file_name_list:
            apath = os.path.join(maindir, filename)
            if filename.endswith(tuple(ext)):
                files.append(apath)

    return files


def load_star_list(list_file):
    if not os.path.isfile(list_file):
        return []

    star_list = []
    with open(list_file, "r") as fin:
        for line in fin:
            star_id = line.strip()
            star_list.append(star_id)

    return star_list


def load_nonrt_cls_corpus(json_source, dialog_types, star_list=None, groupby="star"):
    if not os.path.isfile(json_source):
        return {}

    with open(json_source, "r") as fin:
        orders = json.load(fin)
    if not orders:
        return {}

    cls_corpus = {}
    for star_user_id, orders in tqdm(orders.items()):
        if not orders:
            continue
        # only care the first order
        star_id, user_id = star_user_id.split("|")
        if star_list and star_id not in star_list:
            continue

        if groupby == "star":
            tag = star_id
        elif groupby == "user":
            tag = user_id
        else:
            tag = "all"

        for order in orders:
            product = order["product"]
            order["user_id"] = user_id
            order["star_id"] = star_id

            # featch the corpus
            corpus = [order.get(str(i), []) for i in dialog_types]
            corpus = sum(corpus, [])

            cls_corpus.setdefault(tag, []).extend(corpus)

    return cls_corpus


def load_rt_cls_corpus(json_source, dialog_types, star_list=None, groupby="star"):
    if not os.path.isfile(json_source):
        return {}

    with open(json_source, "r") as fin:
        orders = json.load(fin)

    cls_corpus = {}
    for user_star_id, order_list in tqdm(orders.items()):
        user_id, star_id = user_star_id.split("|")
        if star_list and star_id not in star_list:
            continue

        for order in order_list:
            created_at = order["created_at"]
            order_id = f"{user_id}_{star_id}_{created_at}"
            msc = order["msc"]
            tag = "all"
            if groupby == "star":
                tag = star_id
            elif groupby == "user":
                tag = user_id
            elif groupby == "service" and "service_id" in order:
                tag = f"{order['service_id']}|{star_id}"

            corpus = []
            for is_user, split_texts, created_at in msc:
                if is_user:
                    # only cluster the star
                    continue

                split_texts = [i for i in split_texts if len(i.strip()) > 1]
                corpus.extend(split_texts)

            cls_corpus.setdefault(tag, []).extend(corpus)

    print("load orders completely")
    return cls_corpus


tag_label_text = {
    0: "non_convert",
    1: "indirect_convert",
    2: "direct_convert",
}


def _load_user_problem():
    from ner_utils import get_names

    # data = json.load(open("/data/shiluan/repos/light-summary/result.json"))
    data = json.load(
        open(
            "/data/shiluan/repos/light-summary/train_data/struct_summary/train_data_1103.json"
        )
    )
    res = []
    for item in tqdm(data):
        try:
            user_problems = (
                item["prompt_summary"]
                .split("<user_brief_sum", 1)[0]
                .split(">", 1)[1]
                .strip()
            )
        except:
            continue
        names = get_names(user_problems)
        names = list(set(names))
        for index, name in enumerate(names, 1):
            if name not in user_problems:
                continue
            user_problems = user_problems.replace(name, f"User{index}")
        res.append(user_problems)
    pdb.set_trace()
    # user_problems = [i.split("want", 1)[-1].strip("s ") for i in user_problems]
    return res


def cluster_uesr_problem():
    corpus = _load_user_problem()
    dedup_corpus = deduplicate_texts(corpus, dist_thresh=0.85)
    corpus = [i[0] for i in dedup_corpus]
    print(len(corpus))
    random.shuffle(corpus)

    engine = Cluster("/data/shiluan/models/all-MiniLM-L6-v2/", limit=50000)
    clusters = engine.cluster(corpus, threshold=0.85)

    cluster_json = []
    for cluster in clusters:
        sentences = [corpus[i] for i in cluster]
        sentences_size = len(sentences)
        sentences.sort()
        cluster_json.append([sentences, sentences_size])

    with open("user_problem_cluster.json", "w+") as fout:
        json.dump(cluster_json, fout, indent=2)

    _cluster2txt("user_problem_cluster.json", "./user_problem")


def cluster_line_txt():
    parser = argparse.ArgumentParser(description="cluster line txt data")

    parser.add_argument("-f", "--file", required=True)
    parser.add_argument("-o", "--output_file", default="line_cluster_result.json")
    args = parser.parse_args()
    if "txt" in args.file:
        with open(args.file, "r") as f:
            data = f.readlines()
    elif "json" in args.file:
        with open(args.file, "r") as f:
            data = json.load(f)
    else:
        raise

    dedup_corpus = deduplicate_texts(data, dist_thresh=0.85)
    print(f"raw data len: {len(data)} after deduplicate {len(dedup_corpus)}")
    corpus = [i[0] for i in dedup_corpus]
    random.shuffle(corpus)
    engine = Cluster("/data/shiluan/models/all-MiniLM-L6-v2/", limit=50000)
    clusters = engine.cluster(corpus, threshold=0.85)
    cluster_json = []
    for cluster in clusters:
        sentences = [corpus[i] for i in cluster]
        sentences_size = len(sentences)
        sentences.sort()
        cluster_json.append([sentences, sentences_size])

    print(f"output to {args.output_file}")
    with open(args.output_file, "w") as fout:
        json.dump(cluster_json, fout, indent=2)


def translate(msg, target="zh"):
    headers = {"Content-Type": "application/json"}  # 提供正确的请求头

    data = {
        "translate_type": target,
        "content": msg,
    }
    try:
        response = requests.post(
            "http://192.168.12.226:2345/translate",
            headers=headers,
            json=data,
            verify=False,
        )
        res = response.json()["translation"]
        return res
    except Exception:
        return msg


def _cluster2txt(file, output_dir):
    if os.path.exists(output_dir):
        print(f"dir : {output_dir} exists.")
        ss = input("Continue:[Y/other]")
        if ss != "Y":
            return
    else:
        os.makedirs(output_dir)
    data = json.load(open(file))
    data.sort(key=lambda x: x[-1], reverse=True)
    pbar = tqdm(total=len(data))
    for index, clutser_item in enumerate(data, 0):
        pbar.update(1)
        ss = str(index).zfill(6)
        subfix = translate(clutser_item[0][0])[:20]
        try:
            file_path = os.path.join(
                output_dir, f"cluster_{ss}_{clutser_item[-1]}_{subfix}.txt"
            )
            f = open(file_path, "w")
        except Exception:
            file_path = os.path.join(output_dir, f"cluster_{ss}_{clutser_item[-1]}.txt")
            f = open(file_path, "w")

        for i in clutser_item[0]:
            sep = "-" * 30
            f.write(f"{i}\n{sep}\n")
            # f.write(f"ZH:{translate(i)}\n")
        f.close()


def write_cluster_result_2_txt():
    parser = argparse.ArgumentParser(description="cluster line txt data")

    parser.add_argument("-f", "--file", required=True)
    parser.add_argument("-o", "--output_dir", default="cluster_dir")
    args = parser.parse_args()
    _cluster2txt(args.file, args.output_dir)


def main():
    parser = argparse.ArgumentParser(description="semantic question search")
    parser.add_argument(
        "-ns",
        "--nonrt_source",
        type=str,
        required=False,
        default="",
        help="the preprocessed json. such as nnsplited_corpus.json",
    )
    parser.add_argument(
        "-rs",
        "--rt_source",
        help="the preprocessed json. such as nnsplited_corpus.json",
        type=str,
        nargs="+",
        required=False,
        default="",
    )
    parser.add_argument(
        "-m",
        "--model",
        help="the sentence-transformer model path",
        type=str,
        default="model.all-MiniLM-L6-v2",
    )
    parser.add_argument(
        "-l", "--limited", help="limit the cluster embeddings", type=int, default=50000
    )
    parser.add_argument(
        "--threshold", help="cluster siminarity threshold", type=float, default=0.6
    )
    parser.add_argument(
        "-o",
        "--output",
        help="output, default: nonrt_rt_R_cluster.out",
        type=str,
        default="rt.json",
    )
    parser.add_argument("--gpus", default="0", type=str)
    parser.add_argument("--star_list", default="", type=str)
    parser.add_argument("--save_corpus", action="store_true", default=False)
    parser.add_argument(
        "--groupby", type=str, choices=["star", "user", "service"], default="star"
    )
    parser.add_argument("-p", "--percentile", type=float, default=0)
    args = parser.parse_args()
    os.environ["CUDA_VISIBLE_DEVICES"] = args.gpus

    star_list = load_star_list(args.star_list)
    cls_corpus = load_nonrt_cls_corpus(args.nonrt_source, [5], star_list, args.groupby)
    for rts in args.rt_source:
        rt_cls_corpus = load_rt_cls_corpus(rts, [0], star_list, args.groupby)

        # merge rt and nonrt corpus
        for tag, corpus in rt_cls_corpus.items():
            cls_corpus.setdefault(tag, []).extend(corpus)

    if not cls_corpus:
        raise

    if args.percentile > 0:
        # filter R
        r_size = np.array(list(map(len, cls_corpus.values())))
        r_thresh = np.percentile(r_size, int(args.percentile * 100))
        cls_corpus = {
            tag: curpus for tag, curpus in cls_corpus.items() if len(curpus) > r_thresh
        }
        print(
            f"select {len(cls_corpus)} R from {len(r_size)} with threshold {r_thresh}"
        )

    dst_file = args.output
    outdir = os.path.dirname(dst_file)
    if outdir:
        os.makedirs(outdir, exist_ok=True)

    star_cnt = len(cls_corpus)
    if args.save_corpus:
        with open(dst_file, "w+") as fout:
            json.dump(cls_corpus, fout, indent=4)
        return

    engine = Cluster(args.model, limit=args.limited)

    all_result = {}
    for idx, (cls, corpus) in enumerate(cls_corpus.items()):
        print(f"cluster the {idx}/{star_cnt} {cls} with {len(corpus)} corpus")
        dedup_corpus = deduplicate_texts(corpus, dist_thresh=0.85)
        corpus = [i[0] for i in dedup_corpus]
        random.shuffle(corpus)

        try:
            clusters = engine.cluster(corpus, threshold=args.threshold)
        except Exception as err:
            print(err)
            continue
        if not clusters:
            continue

        cluster_json = []
        for cluster in clusters:
            sentences = [corpus[i] for i in cluster]
            sentences_size = len(sentences)
            sentences.sort()
            cluster_json.append([sentences, sentences_size])

        all_result[cls] = cluster_json

    with open(dst_file, "w+") as fout:
        json.dump(all_result, fout, indent=2)


if __name__ == "__main__":
    # main()
    # _cluster2txt("user_problem_cluster.json", "./user_problem")
    cluster_uesr_problem()
    # cluster_line_txt()
    # write_cluster_result_2_txt()
