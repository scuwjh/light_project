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


import requests
from tqdm import tqdm, trange
from sklearn.metrics import classification_report


from pytools.cli import script, make_sync
from pytools.tools import cprint, console
from pytools import tools, psychic_tool

# OpenRouter 模型价格映射 (单位: USD per 1M tokens)
# 价格来源: OpenRouter API 定价 (2025年参考价格)
# 格式: "model_name": {"prompt": price_per_1M_prompt_tokens, "completion": price_per_1M_completion_tokens}
MODEL_PRICING = {
    # OpenAI
    "openai/gpt-4o": {"prompt": 2.50, "completion": 10.00},
    "openai/gpt-5.2-chat": {"prompt": 1.75, "completion": 14.00},
    "openai/gpt-5.2-pro": {"prompt": 21.00, "completion": 168.00},
    "openai/gpt-5-mini": {"prompt": 0.25, "completion": 2.00},
    "openai/gpt-oss-120b": {"prompt": 0.039, "completion": 0.19},
    "openai/gpt-oss-20b": {"prompt": 0.03, "completion": 0.14},
    "openai/o3-mini": {"prompt": 1.10, "completion": 4.40},

    # Anthropic
    "anthropic/claude-sonnet-4": {"prompt": 3.00, "completion": 15.00},
    "anthropic/claude-sonnet-4.5": {"prompt": 15.00, "completion": 75.00},

    # DeepSeek
    "deepseek/deepseek-chat": {"prompt": 0.30, "completion": 1.20},
    "deepseek/deepseek-reasoner": {"prompt": 0.24, "completion": 0.24},
    "deepseek/deepseek-r1": {"prompt": 0.30, "completion": 1.20},
    "deepseek/deepseek-r1-0528": {"prompt": 0.40, "completion": 1.75},
    "deepseek/deepseek-v3.2-speciale": {"prompt": 0.27, "completion": 0.41},
    "tngtech/deepseek-r1t2-chimera": {"prompt": 0.30, "completion": 1.20},

    # Google Gemini（注意：OpenRouter 上是 google/ 前缀）
    "google/gemini-2.5-pro": {"prompt": 1.25, "completion": 10.00},
    "google/gemini-3-pro-preview": {"prompt": 2.00, "completion": 12.00},
    "google/gemini-3-flash-preview": {"prompt": 0.50, "completion": 3.00},

    # Qwen（注意：OpenRouter 上是 qwen/ 前缀）
    "qwen/qwen3-max": {"prompt": 1.20, "completion": 6.00},
    "qwen/qwen-max": {"prompt": 1.60, "completion": 6.40},
    "qwen/qwen3-235b-a22b-2507": {"prompt": 0.071, "completion": 0.463},

    # 其他主流模型
    "moonshotai/kimi-k2-thinking": {"prompt": 0.50, "completion": 2.00},
    "minimax/minimax-m2": {"prompt": 0.35, "completion": 1.40},
    "doubao-seed-1-8-251215": {"prompt": 0.20, "completion": 0.80},
    "x-ai/grok-4": {"prompt": 3.00, "completion": 15.00},
    "x-ai/grok-4-fast": {"prompt": 1.00, "completion": 4.00},
    "z-ai/glm-4.6": {"prompt": 0.50, "completion": 2.00},
    "baidu/ernie-4.5-300b-a47b": {"prompt": 0.60, "completion": 2.40},

    # Amazon Nova（你原来的 key 写成了 nova-2-lite-v1；OpenRouter 目前是 nova-lite-v1）
    "amazon/nova-lite-v1": {"prompt": 0.06, "completion": 0.24},
    "amazon/nova-2-lite-v1": {"prompt": 0.06, "completion": 0.24},  # 别名

    # Mistral
    "mistralai/ministral-14b-2512": {"prompt": 0.10, "completion": 0.40},
    "mistralai/mistral-nemo": {"prompt": 0.02, "completion": 0.04},

    "inflection/inflection-3-pi": {"prompt": 2.5, "completion": 10},
    "allenai/olmo-3-7b-instruct": {"prompt": 0.1, "completion": 0.2},

    # OpenAI 别名（无前缀版本）
    "gpt-5": {"prompt": 0.50, "completion": 2.00},  # 临时价格，等待官方定价
    "o3-mini": {"prompt": 1.10, "completion": 4.40},
    "gpt-oss-120b-fast": {"prompt": 0.039, "completion": 0.19},
    "gpt-oss-20b-fast": {"prompt": 0.03, "completion": 0.14},

    # DeepSeek 别名（无前缀版本）
    "deepseek-chat": {"prompt": 0.30, "completion": 1.20},
    "deepseek-reasoner": {"prompt": 0.24, "completion": 0.24},

    # Gemini 别名（无前缀版本）
    "gemini-2.5-pro": {"prompt": 1.25, "completion": 10.00},
    "gemini-3-pro-preview": {"prompt": 2.00, "completion": 12.00},
    "gemini-3-flash-preview": {"prompt": 0.50, "completion": 3.00},

    # Qwen 别名（无前缀版本）
    "qwen-max": {"prompt": 1.60, "completion": 6.40},

    "_default": {"prompt": 0.50, "completion": 2.00},
}


@script.command("stat_predict_repeat_label_635")
def stat_predict_repeat_label():
    path = '/data/shi/repos/prompt_engine/label_tmp/export_project_635_1202.jsonl'
    data = tools.load_jsonl(path)
    true_label, pred_label = [], []
    for i in data:
        anno_val = 'is_badcase' if i['annotation_result'][0] == 'is_badcase' else 'not_badcase'
        pred_val = 'is_badcase' if i['res'] == 'True' else 'not_badcase'
        pred_label.append(pred_val)
        true_label.append(anno_val)

    report = classification_report(true_label, pred_label)
    cprint(report)

@script.command("stat_chainforge_tokens")
@click.option('--log-path', default=None, help='ChainForge 日志文件路径 (默认从环境变量读取)')
@click.option('--show-details', is_flag=True, help='显示每个请求的详细信息')
def stat_chainforge_tokens(log_path, show_details):
    """
    统计 ChainForge 日志中的 token 消耗和费用

    示例:
        python stat_script.py stat_chainforge_tokens
        python stat_script.py stat_chainforge_tokens --log-path /path/to/log.jsonl
        python stat_script.py stat_chainforge_tokens --show-details
    """
    # 获取日志文件路径
    if log_path is None:
        log_path = os.getenv("CHAINFORGE_LOG_PATH", "/data/shi/gen/chainforge_requests.jsonl")

    if not os.path.exists(log_path):
        cprint(f"❌ 日志文件不存在: {log_path}", "red")
        return

    cprint(f"📊 正在分析日志文件: {log_path}", "cyan")

    # 加载日志数据
    try:
        data = tools.load_jsonl(log_path)
        cprint(f"✅ 成功加载 {len(data)} 条日志记录", "green")
    except Exception as e:
        cprint(f"❌ 加载日志失败: {e}", "red")
        return

    # 按模型统计
    model_stats = {}
    total_prompt_tokens = 0
    total_completion_tokens = 0
    total_cost = 0.0
    error_count = 0
    models_using_default_pricing = []  # 记录使用默认价格的模型

    for idx, record in enumerate(data):
        # 跳过错误记录
        if 'error' in record:
            error_count += 1
            if show_details:
                cprint(f"⚠️ 记录 #{idx+1} 发生错误: {record.get('error', 'unknown')}", "yellow")
            continue

        model = record.get('model', 'unknown')
        usage = record.get('usage', {})

        prompt_tokens = usage.get('prompt_tokens', 0)
        completion_tokens = usage.get('completion_tokens', 0)
        total_tokens = usage.get('total_tokens', 0)

        # 获取模型价格
        pricing = MODEL_PRICING.get(model, MODEL_PRICING['_default'])

        # 记录使用默认价格的模型
        if model not in MODEL_PRICING and model not in models_using_default_pricing:
            models_using_default_pricing.append(model)

        # 计算费用 (价格是 per 1M tokens)
        prompt_cost = (prompt_tokens / 1_000_000) * pricing['prompt']
        completion_cost = (completion_tokens / 1_000_000) * pricing['completion']
        request_cost = prompt_cost + completion_cost

        # 累加统计
        if model not in model_stats:
            model_stats[model] = {
                'count': 0,
                'prompt_tokens': 0,
                'completion_tokens': 0,
                'total_tokens': 0,
                'cost': 0.0,
                'pricing': pricing
            }

        model_stats[model]['count'] += 1
        model_stats[model]['prompt_tokens'] += prompt_tokens
        model_stats[model]['completion_tokens'] += completion_tokens
        model_stats[model]['total_tokens'] += total_tokens
        model_stats[model]['cost'] += request_cost

        total_prompt_tokens += prompt_tokens
        total_completion_tokens += completion_tokens
        total_cost += request_cost

        # 显示详细信息
        if show_details:
            elapsed_time = record.get('elapsed_time', 0)
            cprint(f"  [{idx+1}] {model}: {prompt_tokens}+{completion_tokens}={total_tokens} tokens, "
                   f"${request_cost:.6f}, 耗时 {elapsed_time}s", "white")

    # 打印汇总报告
    console.print("\n" + "="*130, style="bold cyan")
    console.print("📈 ChainForge Token 消耗统计报告", style="bold cyan")
    console.print("="*130 + "\n", style="bold cyan")

    # 按费用排序
    sorted_models = sorted(model_stats.items(), key=lambda x: x[1]['cost'], reverse=True)

    # 汇率
    CNY_RATE = 7.2

    console.print(f"{'模型':<40} {'请求数':>8} {'Prompt':>12} {'Completion':>12} {'Total':>12} {'费用(USD)':>12} {'费用(CNY)':>12}", style="bold white")
    console.print("-"*130, style="dim")

    for model, stats in sorted_models:
        cny_cost = stats['cost'] * CNY_RATE
        console.print(
            f"{model:<40} {stats['count']:>8} "
            f"{stats['prompt_tokens']:>12,} {stats['completion_tokens']:>12,} "
            f"{stats['total_tokens']:>12,} ${stats['cost']:>11.6f} ¥{cny_cost:>11.4f}",
            style="white"
        )

    # 打印总计
    console.print("-"*130, style="dim")
    total_requests = sum(s['count'] for s in model_stats.values())
    total_cny = total_cost * CNY_RATE
    console.print(
        f"{'总计':<40} {total_requests:>8} "
        f"{total_prompt_tokens:>12,} {total_completion_tokens:>12,} "
        f"{total_prompt_tokens + total_completion_tokens:>12,} ${total_cost:>11.6f} ¥{total_cny:>11.4f}",
        style="bold green"
    )

    # 打印额外统计信息
    console.print("\n" + "="*80, style="bold cyan")
    console.print("📊 额外统计信息", style="bold cyan")
    console.print("="*80 + "\n", style="bold cyan")

    console.print(f"✅ 成功请求: {total_requests} 条", style="green")
    console.print(f"❌ 失败请求: {error_count} 条", style="red")
    console.print(f"💰 总费用: ${total_cost:.6f} USD (约 ¥{total_cost * 7.2:.4f} CNY)", style="bold yellow")
    console.print(f"📈 平均每请求费用: ${total_cost / max(total_requests, 1):.6f} USD", style="cyan")
    console.print(f"📊 平均每请求 tokens: {(total_prompt_tokens + total_completion_tokens) / max(total_requests, 1):.0f}", style="cyan")

    # 最贵和最便宜的模型
    if sorted_models:
        most_expensive = sorted_models[0]
        cheapest = sorted_models[-1]
        console.print(f"\n💸 费用最高模型: {most_expensive[0]} (${most_expensive[1]['cost']:.6f})", style="red")
        console.print(f"💰 费用最低模型: {cheapest[0]} (${cheapest[1]['cost']:.6f})", style="green")

    # 显示使用默认价格的模型
    if models_using_default_pricing:
        console.print("\n" + "="*80, style="bold yellow")
        console.print("⚠️  使用默认价格的模型", style="bold yellow")
        console.print("="*80 + "\n", style="bold yellow")

        default_pricing = MODEL_PRICING['_default']
        console.print(f"默认价格: ${default_pricing['prompt']:.2f}/${default_pricing['completion']:.2f} per 1M tokens (Prompt/Completion)", style="yellow")
        console.print(f"\n以下 {len(models_using_default_pricing)} 个模型未找到准确价格，使用默认价格计算:\n", style="yellow")

        for idx, model in enumerate(models_using_default_pricing, 1):
            # 获取该模型的统计数据
            stats = model_stats.get(model, {})
            console.print(
                f"  {idx}. {model:<50} "
                f"请求数: {stats.get('count', 0):>4}, "
                f"费用: ${stats.get('cost', 0):>8.6f} (¥{stats.get('cost', 0) * CNY_RATE:>8.4f})",
                style="yellow"
            )

    console.print("\n" + "="*80 + "\n", style="bold cyan")

if __name__ == "__main__":
    script()
