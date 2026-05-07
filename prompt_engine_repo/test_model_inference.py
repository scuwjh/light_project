#!/usr/bin/env python3
"""
模型推理测试脚本
使用transformers加载模型，从训练数据中随机抽取样本进行推理测试
"""

import json
import random
import argparse
from pathlib import Path
from typing import List, Dict

from numpy import require
import torch
from transformers import AutoTokenizer, AutoModelForCausalLM

import click
import requests
import httpx
import asyncio
from jinja2 import Template

from pytools import tools
from pytools.cli import script, make_sync
from tqdm import tqdm


def load_training_data(data_path: str) -> List[Dict]:
    """加载训练数据"""
    data = []
    with open(data_path, 'r', encoding='utf-8') as f:
        for line in f:
            if line.strip():
                data.append(json.loads(line))
    return data


def format_chat_to_text(conversations: List[Dict]) -> str:
    """将对话格式转换为文本格式（用于模型输入）"""
    # 构建对话文本，只包含system和user消息，让模型生成assistant的回复
    messages = []
    for msg in conversations:
        if msg['from'] == 'system':
            messages.append(f"<|begin_of_text|><|start_header_id|>system<|end_header_id|>\n\n{msg['value']}<|eot_id|>")
        elif msg['from'] == 'user':
            messages.append(f"<|start_header_id|>user<|end_header_id|>\n\n{msg['value']}<|eot_id|>")
        elif msg['from'] == 'assistant':
            # 保存原始的assistant回复用于对比
            pass

    # 添加assistant的起始标记
    messages.append("<|start_header_id|>assistant<|end_header_id|>\n\n")

    return ''.join(messages)


@script.command()
def test_by_transformeres(
    model_path: str = '/data3/public/es_models/p202',
    data_path: str = '/data/shi/repos/prompt_engine/release_data/es_predict.sft.v2.1.fmtv2.jsonl',
    num_samples: int = 1000,
    max_new_tokens: int = 512,
    output_file: str = './tmp/inference_results.jsonl',
    device: str = 'cuda:1',
):
    """测试模型推理输出，测试不同temperature下的截断情况"""

    print(f"加载模型: {model_path}")
    print(f"设备: {device}")

    # 加载tokenizer和模型
    tokenizer = AutoTokenizer.from_pretrained(model_path)
    model = AutoModelForCausalLM.from_pretrained(
        model_path,
        torch_dtype=torch.bfloat16 if torch.cuda.is_available() else torch.float32,
        device_map=device
    )
    model.eval()

    print(f"加载训练数据: {data_path}")
    training_data = load_training_data(data_path)
    print(f"总数据量: {len(training_data)}")

    # 随机抽取样本
    samples = random.sample(training_data, min(num_samples, len(training_data)))
    print(f"抽取样本数: {len(samples)}")

    # 测试不同的temperature
    temperatures = [0, 0.5, 0.9]

    for idx, sample in enumerate(tqdm(samples, desc="测试样本"), 1):
        # 构建输入
        conversations = sample['conversations']
        input_text = format_chat_to_text(conversations)

        # 获取原始的assistant回复用于对比
        original_response = None
        for msg in conversations:
            if msg['from'] == 'assistant':
                original_response = msg['value']
                break

        # Tokenize
        inputs = tokenizer(input_text, return_tensors='pt', truncation=True, max_length=4096)
        input_ids = inputs['input_ids'].to(device)

        # 对每个temperature进行测试，收集测试结果
        test_results = []
        for temp in temperatures:
            generate_kwargs = {
                "max_new_tokens": max_new_tokens,
                "temperature": temp if temp > 0 else 1.0,
                "do_sample": temp > 0,
                "top_p": 0.9,
                "pad_token_id": tokenizer.pad_token_id,
                "eos_token_id": tokenizer.eos_token_id,
            }

            # 生成
            with torch.no_grad():
                outputs = model.generate(input_ids, **generate_kwargs)

            # 解码输出（只解码生成的部分）
            generated_ids = outputs[0][input_ids.shape[1]:]
            generated_text = tokenizer.decode(generated_ids, skip_special_tokens=True)

            # 判断截断类型
            if len(generated_ids) >= max_new_tokens:
                finish_reason = 'length'
            elif tokenizer.eos_token_id in generated_ids.tolist():
                finish_reason = 'stop'
            else:
                finish_reason = 'stop'

            completion_tokens = len(generated_ids)

            # 保存测试结果
            test_result = {
                'temperature': temp,
                'generated_text': generated_text,
                'generated_length': len(generated_ids),
                'finish_reason': finish_reason,
                'completion_tokens': completion_tokens,
            }
            test_results.append(test_result)

        # 组织样本数据
        item = {
            'sample_idx': idx,
            'pair_id': sample.get('pair_id', ''),
            'msg_idx': sample.get('msg_idx', ''),
            'strategy_label': sample.get('strategy_label', ''),
            'input_length': input_ids.shape[1],
            'original_response': original_response,
            'conversations': conversations,
            'test_results': test_results,
        }

        # 实时保存到jsonl
        tools.append2jsonl(item, output_file)

    print("\n测试完成!")
    print(f"结果已保存至: {output_file}")


@script.command()
def analyze_inference_results(result_file: str = './tmp/inference_results.jsonl'):
    """分析模型推理测试结果，统计截断类型与temperature的关系"""
    from collections import defaultdict, Counter

    data = tools.load_jsonl(result_file)

    # 存储统计数据
    stats = {
        'total': 0,
        'by_finish_reason': Counter(),
        'by_temperature': defaultdict(lambda: {'total': 0, 'stop': 0, 'length': 0, 'tokens': []}),
    }

    # 遍历所有测试结果
    for item in data:
        for test_result in item['test_results']:
            temperature = test_result['temperature']
            finish_reason = test_result['finish_reason']
            completion_tokens = test_result['completion_tokens']

            # 总体统计
            stats['total'] += 1
            stats['by_finish_reason'][finish_reason] += 1

            # 按temperature统计
            temp_stats = stats['by_temperature'][temperature]
            temp_stats['total'] += 1
            temp_stats[finish_reason] += 1
            temp_stats['tokens'].append(completion_tokens)

    # 打印分析结果
    print("=" * 80)
    print("截断类型统计分析报告")
    print("=" * 80)

    print(f"\n总测试次数: {stats['total']}")
    print(f"\n总体截断类型分布:")
    for reason, count in stats['by_finish_reason'].most_common():
        percentage = count / stats['total'] * 100
        print(f"  {reason:15s}: {count:4d} ({percentage:5.1f}%)")

    print("\n" + "=" * 80)
    print("按 Temperature 分析")
    print("=" * 80)
    for temp in sorted(stats['by_temperature'].keys()):
        temp_data = stats['by_temperature'][temp]
        total = temp_data['total']
        stop_count = temp_data.get('stop', 0)
        length_count = temp_data.get('length', 0)
        tokens = temp_data['tokens']

        print(f"\nTemperature = {temp}")
        print(f"  总数: {total}")
        print(f"  Stop截断: {stop_count:4d} ({stop_count/total*100:5.1f}%)")
        print(f"  Length截断: {length_count:4d} ({length_count/total*100:5.1f}%)")
        if tokens:
            print(f"  平均tokens: {sum(tokens)/len(tokens):.1f}")
            print(f"  最大tokens: {max(tokens)}")
            print(f"  最小tokens: {min(tokens)}")

    print("\n" + "=" * 80)
    print("分析结论")
    print("=" * 80)

    # 分析temperature的影响
    temp_stop_rates = {}
    for temp in sorted(stats['by_temperature'].keys()):
        temp_data = stats['by_temperature'][temp]
        stop_rate = temp_data.get('stop', 0) / temp_data['total']
        temp_stop_rates[temp] = stop_rate

    print(f"\nTemperature 对截断类型的影响:")
    for temp, rate in sorted(temp_stop_rates.items()):
        print(f"   temp={temp}: stop截断率 {rate*100:.1f}%")

    print("\n" + "=" * 80)

llama31_v2_chat_template = "{% set loop_messages = messages %}{% for message in loop_messages %}{% set content = '<|start_header_id|>' + message['role'] + '<|end_header_id|>'+ '\n\n' + message['content'] | trim + '<|eot_id|>' %}{% if loop.index0 == 0 %}{% set content = bos_token + content %}{% endif %}{{ content }}{% endfor %}{% if add_generation_prompt %}{{ '<|start_header_id|>assistant<|end_header_id|>\n\n' }}{% endif %}"

model_type2chat_template = {
    "llama3": llama31_v2_chat_template
}
default_render_args = {
    "bos_token": "<|begin_of_text|>",
    "eos_token": "<|eot_id|>",
    "pad_token": "<|end_of_text|>",
    "add_generation_prompt": True,
}
def apply_chat_template(messages, template_str, **kwargs):
    template = Template(template_str)
    return template.render(messages=messages, **kwargs)


def _build_vllm_url(base_url: str, endpoint: str) -> str:
    """拼接 base_url 与 endpoint，避免重复或缺失斜杠。"""
    if not base_url:
        raise ValueError("base_url is required for vllm requests")
    return f"{base_url.rstrip('/')}/{endpoint.lstrip('/')}"


def req_vllm(prompt, model, base_url, temperature=0):
    url = _build_vllm_url(base_url, 'completions')
    req_dict = dict(
        model=model,
        prompt=prompt,
        max_tokens=1024,
        min_tokens=10,
        temperature=temperature,
        top_p=0.5,
        n=1,
        presence_penalty=0.0,
        frequency_penalty=0.0,
        stop=['<|eot_id|>'],
        stop_token_ids=[128009, 128001],
    )
    res = requests.post(url, json=req_dict)
    return req_dict, res.json()


def req_vllm_chat(conv, base_url, model, temperature=0):
    url = _build_vllm_url(base_url, 'chat/completions')
    req_dict = dict(
        model=model,
        messages=conv,
        max_tokens=1024,
        min_tokens=10,
        temperature=temperature,
        top_p=0.5,
        n=1,
        presence_penalty=0.0,
        frequency_penalty=0.0,
        stop=['<|eot_id|>'],
        stop_token_ids=[128009, 128001],
    )
    res = requests.post(url, json=req_dict)
    return req_dict, res.json()


async def req_vllm_async(prompt, base_url, model, temperature=0):
    """异步版本的 vllm 请求"""
    url = _build_vllm_url(base_url, 'completions')
    req_dict = dict(
        model=model,
        prompt=prompt,
        max_tokens=1024,
        min_tokens=10,
        temperature=temperature,
        top_p=0.5,
        n=1,
        presence_penalty=0,
        frequency_penalty=0,
        stop=['<|eot_id|>'],
        stop_token_ids=[128009, 128001],
        add_special_tokens=False,
    )
    async with httpx.AsyncClient(timeout=120.0) as client:
        res = await client.post(url, json=req_dict)
        return req_dict, res.json()


async def req_vllm_chat_async(conv, base_url, model, temperature=0):
    """异步版本的 chat completions 请求"""
    url = _build_vllm_url(base_url, 'chat/completions')
    req_dict = dict(
        model=model,
        messages=conv,
        max_tokens=1024,
        min_tokens=10,
        temperature=temperature,
        top_p=0.5,
        n=1,
        presence_penalty=0.0,
        frequency_penalty=0.0,
        stop=['<|eot_id|>'],
        stop_token_ids=[128009, 128001],
    )
    async with httpx.AsyncClient(timeout=120.0) as client:
        res = await client.post(url, json=req_dict)
        return req_dict, res.json()

def get_model_name(url):
    resp = requests.get(url)
    return resp.json()['data'][0]['id']

@script.command()
@click.option("--base_url", default='http://shiluan.space:18400/v1')
@click.option("--path", default='./release_data/es_predict.dpo.v2.1.sharegpt.jsonl')
@click.option("--path_type", type=click.Choice(['dpo', 'sft']), required=True)
@click.option("--save_path", default='./tmp/test_render_prompt_diff.jsonl.round4')
@make_sync
async def test_render_prompt_diff(base_url, path, path_type, save_path):
    # train_dataset_path = "./release_data/es_predict.sft.v2.1.fmtv2.jsonl"
    # train_dpo_path = 'es_predict.dpo.v2.1.sharegpt.jsonl'

    data = tools.load_jsonl(path, max_size=10000)
    data = random.choices(data, k=1000)
    model = get_model_name(base_url+"/models")
    print("测试模型: ", model)

    tokenizer = AutoTokenizer.from_pretrained('/data3/public/es_models/p202')

    res = []
    for item in tqdm(data):
        conv = item['conversations']
        for i in conv:
            if 'role' not in i:
                i['role'] = i['from']
            if 'content' not in i:
                i['content'] = i['value']
        if path_type == 'dpo':
            conv = conv + [{'role': 'assistant', 'content': ''}]

        self_render_prompt = apply_chat_template(conv[:-1], model_type2chat_template['llama3'], **default_render_args)
        tokenizer_render_prompt = tokenizer.apply_chat_template(conv[:-1], tokenize=False, add_generation_prompt=True)

        # 并发执行所有温度测试
        temperatures = [0, 0.5, 0.9]

        # 构建任务列表，同时保存每个任务的元数据
        task_configs = []
        for t in temperatures:
            task_configs.append({
                'method': 'self_render',
                'temperature': t,
                'prompt': self_render_prompt,
                'task': req_vllm_async(self_render_prompt, base_url, model=model, temperature=t)
            })
            # task_configs.append({
            #     'method': 'tokenizer_apply_chat_template',
            #     'temperature': t,
            #     'prompt': tokenizer_render_prompt,
            #     'task': req_vllm_async(tokenizer_render_prompt, base_url, model=model, temperature=t)
            # })
            # task_configs.append({
            #     'method': 'chat_completion',
            #     'temperature': t,
            #     'prompt': None,  # chat_completion 不使用 prompt, 使用 messages
            #     'messages': conv[:-1],
            #     'task': req_vllm_chat_async(conv[:-1], base_url, model=model, temperature=t)
            # })

        # 并发执行所有请求
        tasks = [config['task'] for config in task_configs]
        # results = await asyncio.gather(*tasks)
        results = []
        for task in tasks:
            results.append(await task)

        # 组织结果 - 直接用配置和结果配对
        test_results = []
        for config, (req_body, response) in zip(task_configs, results):
            result_item = {
                'method': config['method'],
                'temperature': config['temperature'],
                'req': req_body,
                'response': response,
            }
            # 根据方法类型保存不同的信息
            if config['method'] == 'chat_completion':
                result_item['messages'] = config['messages']
            else:
                result_item['prompt'] = config['prompt']
            test_results.append(result_item)

        item = dict(conv=conv, test_results=test_results)
        tools.append2jsonl(item, save_path)



@script.command()
@make_sync
async def test_formatted_prompt_file(
    data_path: str = '/data/shi/gen/es_predict.human_ctx.sft_output.jsonl',
    prompt_key: str = 'format_prompt',
    save_path: str = './tmp/test_formatted_prompt_outputs.jsonl',
    sample_size: int = 500,
    max_size: int = 5000,
    temperatures: str = '0,0.5,0.9',
    seed: int = 42,
    base_url: str = 'http://shiluan.space:18400/v1/',
):
    """直接使用已经渲染好的 prompt 测试不同 temperature 下的输出"""

    if max_size and max_size > 0:
        data = tools.load_jsonl(data_path, max_size=max_size)
    else:
        data = tools.load_jsonl(data_path)

    if not data:
        print(f"未能从 {data_path} 加载到数据")
        return

    rng = random.Random(seed)
    if sample_size and sample_size > 0:
        sample_count = min(sample_size, len(data))
        data = rng.sample(data, sample_count)
    else:
        rng.shuffle(data)

    temp_values = []
    for t in str(temperatures).split(','):
        t = t.strip()
        if not t:
            continue
        try:
            temp_values.append(float(t))
        except ValueError as exc:
            raise ValueError(f"无法解析 temperature: {t}") from exc

    if not temp_values:
        raise ValueError("需要至少一个 temperature 配置")

    print(f"共加载 {len(data)} 条样本, 每条测试温度: {temp_values}")

    for item in tqdm(data, desc="测试 formatted prompt"):
        prompt = item.get(prompt_key) or item.get('prompt')
        if not prompt:
            continue

        task_configs = []
        for t in temp_values:
            task_configs.append({
                'method': 'formatted_prompt',
                'temperature': t,
                'prompt': prompt,
                'task': req_vllm_async(prompt, base_url, temperature=t),
            })

        tasks = [config['task'] for config in task_configs]
        results = await asyncio.gather(*tasks)

        test_results = []
        for config, (req_body, response) in zip(task_configs, results):
            result_item = {
                'method': config['method'],
                'temperature': config['temperature'],
                'req': req_body,
                'response': response,
                'prompt': config['prompt'],
            }
            test_results.append(result_item)

        result = {
            'unique_label': item.get('unique_label'),
            'candidate_outputs': item.get('output'),
            'prompt_key': prompt_key,
            'test_results': test_results,
        }
        tools.append2jsonl(result, save_path)


@script.command()
@click.option("--result_file", default='./tmp/test_render_prompt_diff.jsonl.round5')
def analyze_render_results(result_file: str = './tmp/test_render_prompt_diff.jsonl.round5'):
    """分析渲染测试结果, 统计截断类型与temperature、template的关系"""
    from collections import defaultdict, Counter

    data = tools.load_jsonl(result_file)

    # 存储统计数据
    stats = {
        'total': 0,
        'by_finish_reason': Counter(),
        'by_temperature': defaultdict(lambda: {'total': 0, 'stop': 0, 'length': 0, 'tokens': []}),
        'by_method': defaultdict(lambda: {'total': 0, 'stop': 0, 'length': 0, 'tokens': []}),
        'by_temp_method': defaultdict(lambda: defaultdict(lambda: {'total': 0, 'stop': 0, 'length': 0, 'tokens': []})),
    }

    # 遍历所有测试结果
    for item in data:
        for test_result in item['test_results']:
            method = test_result['method']
            temperature = test_result['temperature']
            response = test_result['response']

            if 'choices' not in response or not response['choices']:
                continue

            choice = response['choices'][0]
            finish_reason = choice.get('finish_reason', 'unknown')

            # 获取token使用量
            usage = response.get('usage', {})
            completion_tokens = usage.get('completion_tokens', 0)

            # 总体统计
            stats['total'] += 1
            stats['by_finish_reason'][finish_reason] += 1

            # 按temperature统计
            temp_stats = stats['by_temperature'][temperature]
            temp_stats['total'] += 1
            temp_stats[finish_reason] += 1
            temp_stats['tokens'].append(completion_tokens)

            # 按method统计
            method_stats = stats['by_method'][method]
            method_stats['total'] += 1
            method_stats[finish_reason] += 1
            method_stats['tokens'].append(completion_tokens)

            # 按temperature+method统计
            temp_method_stats = stats['by_temp_method'][temperature][method]
            temp_method_stats['total'] += 1
            temp_method_stats[finish_reason] += 1
            temp_method_stats['tokens'].append(completion_tokens)

    # 打印分析结果
    print("=" * 80)
    print("截断类型统计分析报告")
    print("=" * 80)

    print(f"\n总测试次数: {stats['total']}")
    print(f"\n总体截断类型分布:")
    for reason, count in stats['by_finish_reason'].most_common():
        percentage = count / stats['total'] * 100
        print(f"  {reason:15s}: {count:4d} ({percentage:5.1f}%)")

    print("\n" + "=" * 80)
    print("按 Temperature 分析")
    print("=" * 80)
    for temp in sorted(stats['by_temperature'].keys()):
        temp_data = stats['by_temperature'][temp]
        total = temp_data['total']
        stop_count = temp_data.get('stop', 0)
        length_count = temp_data.get('length', 0)
        tokens = temp_data['tokens']

        print(f"\nTemperature = {temp}")
        print(f"  总数: {total}")
        print(f"  Stop截断: {stop_count:4d} ({stop_count/total*100:5.1f}%)")
        print(f"  Length截断: {length_count:4d} ({length_count/total*100:5.1f}%)")
        if tokens:
            print(f"  平均tokens: {sum(tokens)/len(tokens):.1f}")
            print(f"  最大tokens: {max(tokens)}")
            print(f"  最小tokens: {min(tokens)}")

    print("\n" + "=" * 80)
    print("按 Template Method 分析")
    print("=" * 80)
    for method in sorted(stats['by_method'].keys()):
        method_data = stats['by_method'][method]
        total = method_data['total']
        stop_count = method_data.get('stop', 0)
        length_count = method_data.get('length', 0)
        tokens = method_data['tokens']

        print(f"\nMethod = {method}")
        print(f"  总数: {total}")
        print(f"  Stop截断: {stop_count:4d} ({stop_count/total*100:5.1f}%)")
        print(f"  Length截断: {length_count:4d} ({length_count/total*100:5.1f}%)")
        if tokens:
            print(f"  平均tokens: {sum(tokens)/len(tokens):.1f}")
            print(f"  最大tokens: {max(tokens)}")
            print(f"  最小tokens: {min(tokens)}")

    print("\n" + "=" * 80)
    print("按 Temperature × Method 交叉分析")
    print("=" * 80)
    for temp in sorted(stats['by_temp_method'].keys()):
        print(f"\nTemperature = {temp}")
        for method in sorted(stats['by_temp_method'][temp].keys()):
            data = stats['by_temp_method'][temp][method]
            total = data['total']
            stop_count = data.get('stop', 0)
            length_count = data.get('length', 0)
            tokens = data['tokens']

            print(f"  {method}:")
            print(f"    总数: {total}, Stop: {stop_count} ({stop_count/total*100:.1f}%), Length: {length_count} ({length_count/total*100:.1f}%)")
            if tokens:
                print(f"    平均tokens: {sum(tokens)/len(tokens):.1f}, 最大: {max(tokens)}, 最小: {min(tokens)}")

    print("\n" + "=" * 80)
    print("分析结论")
    print("=" * 80)

    # 分析temperature的影响
    temp_stop_rates = {}
    for temp in sorted(stats['by_temperature'].keys()):
        temp_data = stats['by_temperature'][temp]
        stop_rate = temp_data.get('stop', 0) / temp_data['total']
        temp_stop_rates[temp] = stop_rate

    print(f"\n1. Temperature 对截断类型的影响:")
    for temp, rate in sorted(temp_stop_rates.items()):
        print(f"   temp={temp}: stop截断率 {rate*100:.1f}%")

    # 分析method的影响
    method_stop_rates = {}
    for method in sorted(stats['by_method'].keys()):
        method_data = stats['by_method'][method]
        stop_rate = method_data.get('stop', 0) / method_data['total']
        method_stop_rates[method] = stop_rate

    print(f"\n2. Template Method 对截断类型的影响:")
    for method, rate in sorted(method_stop_rates.items()):
        print(f"   {method}: stop截断率 {rate*100:.1f}%")

    print("\n" + "=" * 80)


@script.command()
def conver_run_data2sharegpt():
    path = "es_predict.human_ctx.sft_output.jsonl"
    pass

if __name__ == '__main__':
    # main()
    script()
