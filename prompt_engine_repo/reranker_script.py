import os
import sys
import json
import time
import click
import shutil
import datetime
from collections import Counter
import random
import asyncio
import logging
import collections
import functools
import itertools
from functools import partial
import traceback
import torch
import numpy as np
from transformers import AutoTokenizer, AutoModelForCausalLM


import requests
from tqdm import tqdm, trange


from pytools.cli import script, make_sync
from pytools.tools import cprint, console
from pytools import tools, psychic_tool


def format_context(ctx_list):
    """格式化上下文为字符串"""
    formatted = []
    for msg in ctx_list:
        role = "User" if msg.get('from_user', False) else "Assistant"
        content = msg.get('text', '')
        formatted.append(f"{role}: {content}")
    return "\n".join(formatted)


@script.command()
@click.option('--output-file', default='./preprocessed_contexts.jsonl', help='输出文件路径')
@click.option('--data-path', default='/data3/public/data/sft_data.sum.v8.1.jsonl.with_sum', help='输入数据文件路径')
@click.option('--max-items', default=10000, type=int, help='最大处理条目数(0表示处理所有)')
def preprocess_contexts(output_file, data_path, max_items):
    """预处理对话数据并保存为JSONL格式"""
    cprint("正在提取上下文数据...", style='cyan')
    base_data = tools.load_jsonl(data_path)

    # 使用JSONL格式逐行写入，避免内存占用
    cprint(f"正在保存到 {output_file}...", style='cyan')
    count = 0

    with open(output_file, 'w', encoding='utf-8') as f:
        for i in tqdm(base_data, desc="处理对话", total=min(len(base_data), max_items) if max_items > 0 else len(base_data)):
            conv = i.get('conversation', [])
            for idx, j in enumerate(conv[:-1]):
                if j.get('from_user', False) and idx+1 < len(conv) and not conv[idx+1].get('from_user', False):
                    # 直接保存格式化后的字符串，减少存储空间和后续处理时间
                    ctx_str = format_context(conv[:idx+1])
                    reply_str = format_context(conv[idx+1:min(idx+5, len(conv))])

                    # 截断过长的上下文（限制在1024字符）
                    ctx_str = ctx_str[:1024]
                    reply_str = reply_str[:1024]

                    item = {
                        'ctx': ctx_str,
                        'reply': reply_str,
                        'source_idx': count
                    }
                    f.write(json.dumps(item, ensure_ascii=False) + '\n')
                    count += 1

                    # 如果达到最大数量，提前结束
                    if max_items > 0 and count >= max_items:
                        break

            if max_items > 0 and count >= max_items:
                break

    cprint(f"总共提取了 {count} 个上下文", style='green')
    cprint(f"预处理完成！文件保存在: {output_file}", style='green')
    cprint(f"文件大小: {os.path.getsize(output_file) / 1024 / 1024:.2f} MB", style='yellow')


@script.command()
def split_human_ctx_from_order():
    base_data = tools.load_jsonl('/data3/public/data/sft_data.sum.v8.1.jsonl.with_sum')
    all_ctxs = []
    for i in base_data:
        conv = i['conversation']
        for idx, j in enumerate(conv[:-1]):
            if j['from_user'] and not conv[idx+1]['from_user']:
                all_ctxs.append(dict(ctx=conv[:idx+1], replys=conv[idx+1:idx+5]))
    return all_ctxs


class ContextRetriever:
    """基于Qwen3-Reranker的上下文检索器"""

    def __init__(self, model_path="/data3/public/models/Qwen3-Reranker-0.6B", use_gpu=False):
        """初始化模型和tokenizer"""
        cprint(f"正在加载模型: {model_path}", style='cyan')
        self.tokenizer = AutoTokenizer.from_pretrained(model_path, padding_side='left')

        if use_gpu and torch.cuda.is_available():
            # 检查可用的GPU内存
            free_memory = torch.cuda.get_device_properties(0).total_memory - torch.cuda.memory_allocated(0)
            if free_memory < 2 * 1024**3:  # 小于2GB
                cprint("GPU内存不足，切换到CPU模式", style='yellow')
                device = 'cpu'
                dtype = torch.float32
            else:
                device = 'cuda:0'
                dtype = torch.float16
        else:
            device = 'cpu'
            dtype = torch.float32

        cprint(f"使用设备: {device}", style='cyan')

        self.model = AutoModelForCausalLM.from_pretrained(
            model_path,
            torch_dtype=dtype,
            device_map=device if device != 'cpu' else None,
            low_cpu_mem_usage=True
        )

        if device == 'cpu':
            self.model = self.model.to(device)

        self.model = self.model.eval()
        self.device = device

        # Token IDs
        self.token_false_id = self.tokenizer.convert_tokens_to_ids("no")
        self.token_true_id = self.tokenizer.convert_tokens_to_ids("yes")

        # 配置
        self.max_length = 2048  # 减少最大长度以节省内存
        self.prefix = "<|im_start|>system\nJudge whether the Document meets the requirements based on the Query and the Instruct provided. Note that the answer can only be \"yes\" or \"no\".<|im_end|>\n<|im_start|>user\n"
        self.suffix = "<|im_end|>\n<|im_start|>assistant\n<think>\n\n</think>\n\n"
        self.prefix_tokens = self.tokenizer.encode(self.prefix, add_special_tokens=False)
        self.suffix_tokens = self.tokenizer.encode(self.suffix, add_special_tokens=False)

        cprint("模型加载完成!", style='green')

    def format_instruction(self, instruction, query, doc):
        """格式化输入"""
        if instruction is None:
            instruction = 'Given a query context, judge if the document context is similar or relevant'
        output = "<Instruct>: {instruction}\n<Query>: {query}\n<Document>: {doc}".format(
            instruction=instruction,
            query=query,
            doc=doc
        )
        return output

    def process_inputs(self, pairs):
        """处理输入数据"""
        inputs = self.tokenizer(
            pairs,
            padding=False,
            truncation='longest_first',
            return_attention_mask=False,
            max_length=self.max_length - len(self.prefix_tokens) - len(self.suffix_tokens)
        )

        for i, ele in enumerate(inputs['input_ids']):
            inputs['input_ids'][i] = self.prefix_tokens + ele + self.suffix_tokens

        inputs = self.tokenizer.pad(inputs, padding=True, return_tensors="pt", max_length=self.max_length)

        for key in inputs:
            inputs[key] = inputs[key].to(self.device)

        return inputs

    @torch.no_grad()
    def compute_scores(self, inputs):
        """计算相似度分数"""
        batch_scores = self.model(**inputs).logits[:, -1, :]
        true_vector = batch_scores[:, self.token_true_id]
        false_vector = batch_scores[:, self.token_false_id]
        batch_scores = torch.stack([false_vector, true_vector], dim=1)
        batch_scores = torch.nn.functional.log_softmax(batch_scores, dim=1)
        scores = batch_scores[:, 1].exp().tolist()
        return scores

    def retrieve_similar_contexts(self, query_ctx, corpus_ctxs, instruction, top_k=10, batch_size=32):
        """检索相似的上下文"""
        all_scores = []

        # 批量处理
        for i in tqdm(range(0, len(corpus_ctxs), batch_size), desc="计算相似度"):
            batch_docs = corpus_ctxs[i:i+batch_size]

            # 准备输入对
            pairs = [
                self.format_instruction(instruction, query_ctx, doc)
                for doc in batch_docs
            ]

            # 处理输入并计算分数
            inputs = self.process_inputs(pairs)
            scores = self.compute_scores(inputs)
            all_scores.extend(scores)

        # 排序并返回Top-K
        indexed_scores = [(score, idx) for idx, score in enumerate(all_scores)]
        indexed_scores.sort(reverse=True, key=lambda x: x[0])

        top_results = []
        for score, idx in indexed_scores[:top_k]:
            top_results.append({
                'score': score,
                'index': idx,
                'context': corpus_ctxs[idx]
            })

        return top_results


# 预定义的检索指令模板
INSTRUCTION_TEMPLATES = {
    # 基础指令
    'basic': 'Given a query context, judge if the document context is similar or relevant',

    # 语义相似度
    'semantic': 'Determine if the document context is semantically similar to the query context',

    # 对话匹配
    'dialogue': 'Check if the document dialogue pattern matches the query dialogue context',

    # 主题相关性
    'topic': 'Assess whether the document and query contexts discuss similar topics or themes',

    # 情境匹配
    'situation': 'Judge if the document describes a similar situation or scenario as the query',

    # 问答匹配
    'qa_match': 'Determine if the document contains similar question-answer patterns as the query',

    # 意图相似
    'intent': 'Check if the user intent in the document is similar to that in the query context',

    # 详细匹配
    'detailed': 'Analyze if the document context contains similar conversation flow, topics, and user needs as the query',

    # 上下文连续性
    'continuity': 'Judge if the document context could naturally follow or precede the query context',

    # 问题解决模式
    'problem_solving': 'Assess if the document shows similar problem-solving patterns as the query context'
}


@script.command()
@click.option('--preprocessed-file', default='./preprocessed_contexts.jsonl', help='预处理文件路径')
@click.option('--test-size', default=50, type=int, help='测试集大小')
@click.option('--corpus-size', default=1000, type=int, help='语料库大小')
@click.option('--top-k', default=10, type=int, help='返回Top-K个结果')
@click.option('--batch-size', default=32, type=int, help='批处理大小')
@click.option('--output-dir', default='./retrieval_results', help='输出目录')
@click.option('--test-all-instructions', is_flag=True, help='测试所有指令模板')
@click.option('--instruction', default='basic', type=click.Choice(list(INSTRUCTION_TEMPLATES.keys())), help='选择指令模板')
@click.option('--use-gpu', is_flag=True, help='使用GPU加速（如果可用）')
def test_context_retrieval(preprocessed_file, test_size, corpus_size, top_k, batch_size, output_dir, test_all_instructions, instruction, use_gpu):
    """测试上下文检索功能"""

    # 创建输出目录
    os.makedirs(output_dir, exist_ok=True)

    # 1. 从预处理文件读取数据
    if not os.path.exists(preprocessed_file):
        cprint(f"预处理文件不存在: {preprocessed_file}", style='red')
        cprint("请先运行: python reranker_script.py preprocess-contexts", style='yellow')
        return

    cprint(f"从预处理文件读取数据: {preprocessed_file}", style='cyan')

    # 只读取需要的数量
    all_ctxs = []
    total_needed = test_size + corpus_size
    with open(preprocessed_file, 'r', encoding='utf-8') as f:
        for i, line in enumerate(f):
            if i >= total_needed:
                break
            all_ctxs.append(json.loads(line.strip()))

    if len(all_ctxs) < total_needed:
        cprint(f"警告：数据量不足，需要 {total_needed}，实际只有 {len(all_ctxs)}", style='yellow')
        test_size = min(test_size, len(all_ctxs) // 2)
        corpus_size = len(all_ctxs) - test_size

    cprint(f"读取了 {len(all_ctxs)} 个上下文", style='green')

    # 2. 切分数据集
    cprint("\n正在切分数据集...", style='cyan')
    random.shuffle(all_ctxs)

    test_set = all_ctxs[:test_size]
    corpus_set = all_ctxs[test_size:test_size+corpus_size]

    cprint(f"测试集大小: {len(test_set)}", style='yellow')
    cprint(f"语料库大小: {len(corpus_set)}", style='yellow')

    # 3. 准备检索器
    retriever = ContextRetriever(use_gpu=use_gpu)

    # 4. 直接使用已经格式化好的上下文
    corpus_contexts = [item['ctx'] for item in corpus_set]

    # 5. 执行检索测试
    instructions_to_test = INSTRUCTION_TEMPLATES.keys() if test_all_instructions else [instruction]

    all_results = {}

    for inst_name in instructions_to_test:
        inst_template = INSTRUCTION_TEMPLATES[inst_name]
        cprint(f"\n测试指令: {inst_name}", style='magenta')
        cprint(f"模板: {inst_template}", style='cyan')

        inst_results = []

        for idx, test_item in enumerate(tqdm(test_set[:5], desc=f"测试检索 ({inst_name})")):  # 先测试5个
            query_ctx = test_item['ctx']  # 已经是格式化的字符串了

            # 执行检索
            results = retriever.retrieve_similar_contexts(
                query_ctx=query_ctx,
                corpus_ctxs=corpus_contexts,
                instruction=inst_template,
                top_k=top_k,
                batch_size=batch_size
            )

            # 保存结果
            inst_results.append({
                'query_idx': idx,
                'query_context': query_ctx,
                'query_reply': test_item.get('reply', ''),  # 已经是格式化的字符串了
                'retrieval_results': results
            })

            # 打印第一个结果示例
            if idx == 0:
                cprint(f"\n示例结果 (Query {idx+1}):", style='yellow')
                cprint(f"查询上下文前100字符: {query_ctx[:100]}...", style='white')
                cprint(f"\nTop-3 检索结果:", style='green')
                for i, res in enumerate(results[:3]):
                    cprint(f"  {i+1}. Score: {res['score']:.4f}, Index: {res['index']}", style='cyan')
                    cprint(f"     Context前100字符: {res['context'][:100]}...", style='white')

        all_results[inst_name] = inst_results

        # 保存结果
        output_file = os.path.join(output_dir, f"retrieval_results_{inst_name}.json")
        with open(output_file, 'w', encoding='utf-8') as f:
            json.dump(inst_results, f, ensure_ascii=False, indent=2)
        cprint(f"结果已保存到: {output_file}", style='green')

    # 6. 统计分析
    cprint("\n=== 检索测试完成 ===", style='green')
    cprint(f"测试了 {len(instructions_to_test)} 个指令模板", style='yellow')
    cprint(f"每个指令测试了 {min(5, len(test_set))} 个查询", style='yellow')
    cprint(f"结果保存在: {output_dir}", style='cyan')

    # 计算平均分数
    for inst_name, results in all_results.items():
        avg_top1_score = np.mean([r['retrieval_results'][0]['score'] for r in results if r['retrieval_results']])
        avg_top5_score = np.mean([np.mean([res['score'] for res in r['retrieval_results'][:5]]) for r in results if r['retrieval_results']])
        cprint(f"\n{inst_name}:", style='magenta')
        cprint(f"  平均Top-1分数: {avg_top1_score:.4f}", style='cyan')
        cprint(f"  平均Top-5分数: {avg_top5_score:.4f}", style='cyan')


@script.command()
@click.option('--query', required=True, help='查询上下文文本')
@click.option('--corpus-file', required=True, help='语料库文件路径（JSON格式）')
@click.option('--instruction', default='basic', type=click.Choice(list(INSTRUCTION_TEMPLATES.keys())), help='选择指令模板')
@click.option('--top-k', default=5, type=int, help='返回Top-K个结果')
@click.option('--use-gpu', is_flag=True, help='使用GPU加速（如果可用）')
def retrieve_single(query, corpus_file, instruction, top_k, use_gpu):
    """单次上下文检索"""

    # 加载语料库
    cprint("正在加载语料库...", style='cyan')
    with open(corpus_file, 'r', encoding='utf-8') as f:
        corpus_data = json.load(f)

    if isinstance(corpus_data, list) and isinstance(corpus_data[0], str):
        corpus_contexts = corpus_data
    else:
        # 假设是更复杂的格式，尝试提取文本
        corpus_contexts = [str(item) for item in corpus_data]

    cprint(f"语料库大小: {len(corpus_contexts)}", style='green')

    # 初始化检索器
    retriever = ContextRetriever(use_gpu=use_gpu)

    # 执行检索
    inst_template = INSTRUCTION_TEMPLATES[instruction]
    cprint(f"\n使用指令: {instruction}", style='magenta')
    cprint(f"模板: {inst_template}", style='cyan')

    results = retriever.retrieve_similar_contexts(
        query_ctx=query,
        corpus_ctxs=corpus_contexts,
        instruction=inst_template,
        top_k=top_k,
        batch_size=32
    )

    # 显示结果
    cprint(f"\n检索结果 (Top-{top_k}):", style='green')
    for i, res in enumerate(results):
        cprint(f"\n{i+1}. Score: {res['score']:.4f}", style='yellow')
        cprint(f"   Index: {res['index']}", style='cyan')
        cprint(f"   Context: {res['context'][:200]}...", style='white')


if __name__ == "__main__":
    script()

