import os
import sys
import time
import click
from typing import Optional
import random
import asyncio
import logging
import functools
from functools import partial
from typing import Literal
import collections
import json
import requests

import openai
import backoff
from pydantic import BaseModel
from google.oauth2 import service_account
from google.auth.transport.requests import Request


from pytools.tools import cprint, console
from pytools import tools, gen_utils

# Provider Model 映射表
PROVIDER_MODEL_MAPPING = {
    'gemini-3-pro-preview': 8114,
    'gemini-3-flash-preview': 8115,
    # 可以在这里添加更多模型映射
}

@click.group()
def script():
    pass

_original_command = click.Group.command

def custom_command(self, *args, **kwargs):
    def decorator(f):
        f = with_rich_exception(f)
        f = time_decorator(f)
        return _original_command(self, *args, **kwargs)(f)
    return decorator

click.Group.command = custom_command

def with_rich_exception(f):
    @functools.wraps(f)
    def wrapper(*args, **kwargs):
        try:
            return f(*args, **kwargs)
        except Exception as e:
            console.print_exception(show_locals=False)
            sys.exit(1)
    return wrapper

def time_decorator(func):
    @functools.wraps(func)
    def wrapper(*args, **kwargs):
        start_time = time.time()
        result = func(*args, **kwargs)
        end_time = time.time()
        execution_time = end_time - start_time
        msg = (f"函数名称: {func.__name__}, 执行时间: {execution_time:.1f}秒")
        try:
            if execution_time > 60:
                tools.send_fs_notify(msg=msg, title=f"{func.__name__} 执行结束")
        except Exception:
            logging.exception("Error sending notification")
        return result
    return wrapper

def make_sync(func):
    @functools.wraps(func)
    def wrapper(*args, **kwargs):
        return asyncio.run(func(*args, **kwargs))
    return wrapper

class GenConfig(BaseModel):
    require_keys: Optional[list[str]] = []
    key2vaild_values: Optional[dict[str, list]] = {}
    gen_type: Literal["dict", "list", "list_of_dict", "str"]
    system_prompt: Optional[str] = None
    model_keywords: str

def get_google_access_token():
    """
    获取 Google Cloud access token

    Returns:
        str: Access token
    """
    service_account_file = os.environ.get("GOOGLE_APPLICATION_CREDENTIALS", "")
    if not service_account_file:
        raise ValueError("GOOGLE_APPLICATION_CREDENTIALS env var is not set")

    # 使用 cloud-platform 的通用 Scope
    scopes = ["https://www.googleapis.com/auth/cloud-platform"]

    credentials = service_account.Credentials.from_service_account_file(
        service_account_file,
        scopes=scopes,
    )

    # 刷新获取 access token
    request = Request()
    credentials.refresh(request)

    if not credentials.token:
        raise RuntimeError("Failed to obtain access token")

    return credentials.token


def report_llm_cost(model_id, prompt_tokens, completion_tokens, reasoning_tokens, cached_tokens):
    """
    上报 LLM API 调用成本到成本管理平台

    Args:
        model_id: 模型标识符 (例如 'gemini-3-pro-preview')
        prompt_tokens: 输入 tokens 数量
        completion_tokens: 输出 tokens 数量
        reasoning_tokens: 推理 tokens 数量
        cached_tokens: 缓存 tokens 数量
    """
    try:
        # 获取 provider_model 映射
        if model_id not in PROVIDER_MODEL_MAPPING:
            logging.error(f"未知的模型 ID: {model_id}, 请在 PROVIDER_MODEL_MAPPING 中添加映射")
            return

        provider_model = PROVIDER_MODEL_MAPPING[model_id]

        # 构建请求
        url = 'https://admin.charaboard.com/cost/report'
        headers = {
            'Content-Type': 'application/json',
            'Authorization': 'Bearer cky_2T7NxGf5NzjnnavZjiHU',
            'x-app-id': '18',
            'x-platform-id': '5',
            'x-attribution-id': 'auto_llm_gen',
            'x-attribution-time': str(int(time.time() * 1000)),
        }

        payload = {
            'cost_type': 'llm',
            'created_at': int(time.time() * 1000),
            'llm_cost': {
                'tokens_prompt': prompt_tokens,
                'tokens_completion': completion_tokens,
                'tokens_reasoning': reasoning_tokens,
                'tokens_cached': cached_tokens,
                'provider': 17,
                'provider_model': provider_model,
                'app_metadata': {},
            }
        }

        response = requests.post(url, headers=headers, json=payload, timeout=10)

        if response.ok:
            # logging.info(f"✅ 成本上报成功: {model_id}, tokens={prompt_tokens}+{completion_tokens}")
            pass
        else:
            logging.warning(f"⚠️ 成本上报失败: {response.status_code}, {response.text[:200]}")
    except Exception as e:
        # 成本上报失败不应该影响主流程
        logging.warning(f"⚠️ 成本上报异常: {e}")

@backoff.on_exception(backoff.expo, Exception, max_time=60, max_tries=2, raise_on_giveup=True)
def call_google_gemini(access_token, item, gen_config):
    """
    使用 HTTP REST API 调用 Google Gemini

    Args:
        access_token: Google Cloud access token
        item: 包含 prompt 的数据项
        gen_config: 生成配置

    Returns:
        处理后的 item，包含 res 和 think 字段
    """
    # 配置
    project_id = "gcp-ai-cheetah"
    location = "global"  # ⚠️ gemini-3-pro-preview 必须使用 global
    model_id = gen_config['model_keywords']

    # 构建 URL
    url = (
        f"https://aiplatform.googleapis.com/v1/"
        f"projects/{project_id}/locations/{location}/publishers/google/models/{model_id}:generateContent"
    )

    # 构建请求头
    headers = {
        "Authorization": f"Bearer {access_token}",
        "Content-Type": "application/json; charset=utf-8",
    }

    # 获取 prompt
    prompt = item['prompt']

    # 添加 system prompt（如果有）
    if gen_config.get('system_prompt'):
        prompt = f"{gen_config['system_prompt']}\n\n{prompt}"

    # 配置生成参数
    generation_config_dict = gen_config.get('generate_config', {})
    if generation_config_dict['temperature'] != 1:
        logging.info("set temperature to 1")
        generation_config_dict['temperature'] = 1

    # 转换为 Vertex AI REST API 的参数格式
    generation_config = {}
    if 'temperature' in generation_config_dict:
        generation_config['temperature'] = generation_config_dict['temperature']
    if 'max_tokens' in generation_config_dict:
        generation_config['maxOutputTokens'] = generation_config_dict['max_tokens']
    elif 'max_output_tokens' in generation_config_dict:
        generation_config['maxOutputTokens'] = generation_config_dict['max_output_tokens']
    else:
        generation_config['maxOutputTokens'] = 10240  # 默认值

    if 'top_p' in generation_config_dict:
        generation_config['topP'] = generation_config_dict['top_p']
    if 'top_k' in generation_config_dict:
        generation_config['topK'] = generation_config_dict['top_k']

    if 'json' in prompt:
        # logging.info(f"识别到prompt 中包含json字段，自动设置 JSON 输出模式")
        generation_config['responseMimeType'] = 'application/json'

    # 支持 JSON 输出模式
    if 'response_mime_type' in generation_config_dict:
        generation_config['responseMimeType'] = generation_config_dict['response_mime_type']
        # 'response_mime_type': 'application/json',  # JSON 输出
        logging.info(f"✅ 设置 JSON 输出模式: {generation_config_dict['response_mime_type']}")

    # 支持 JSON Schema（用于结构化输出）
    if 'response_schema' in generation_config_dict:
        generation_config['responseSchema'] = generation_config_dict['response_schema']
        logging.info(f"✅ 设置 JSON Schema 约束")

    # 构建请求体
    payload = {
        "contents": [
            {
                "role": "user",
                "parts": [
                    {
                        "text": prompt
                    }
                ],
            }
        ],
        "generationConfig": generation_config,
    }

    start_time = time.time()

    # 调用 API
    resp = requests.post(url, headers=headers, json=payload, timeout=300)
    cost = round(time.time() - start_time, 1)

    # 提取响应内容
    content = ""
    think = ""

    if resp.ok:
        data = resp.json()

        # 提取文本内容
        try:
            if "candidates" in data and len(data["candidates"]) > 0:
                candidate = data["candidates"][0]

                # 检查 content 和 parts
                if "content" in candidate and "parts" in candidate["content"]:
                    parts = candidate["content"]["parts"]
                    if len(parts) > 0 and "text" in parts[0]:
                        content = parts[0]["text"]
        except Exception as e:
            logging.warning(f"Error extracting content: {e}")

        # 获取 usage metadata
        if "usageMetadata" in data:
            usage = data["usageMetadata"]

            # 基本信息
            prompt_tokens = usage.get('promptTokenCount', 0)
            thoughts_tokens = usage.get('thoughtsTokenCount', 0)
            candidates_tokens = usage.get('candidatesTokenCount', 0)
            total_tokens = usage.get('totalTokenCount', 0)

            # 缓存相关信息
            cached_tokens = usage.get('cachedContentTokenCount', 0)

            # 构建日志信息
            log_parts = [
                f"cost: {cost}s",
                f"prompt_tokens: {prompt_tokens}",
            ]

            if cached_tokens > 0:
                # 命中缓存！
                log_parts.append(f"🎯 cached_tokens: {cached_tokens}")
                cache_hit_rate = (cached_tokens / prompt_tokens * 100) if prompt_tokens > 0 else 0
                log_parts.append(f"cache_hit_rate: {cache_hit_rate:.1f}%")

            if thoughts_tokens > 0:
                log_parts.append(f"thoughts_tokens: {thoughts_tokens}")

            if candidates_tokens > 0:
                log_parts.append(f"candidates_tokens: {candidates_tokens}")

            log_parts.append(f"total_tokens: {total_tokens}")

            logging.info(f"Google Gemini - {', '.join(log_parts)}")

            # 上报成本
            report_llm_cost(
                model_id=model_id,
                prompt_tokens=prompt_tokens,
                completion_tokens=candidates_tokens,
                reasoning_tokens=thoughts_tokens,
                cached_tokens=cached_tokens,
            )
        else:
            logging.info(f"Google Gemini cost: {cost}s")

        # 检查是否是 MAX_TOKENS 错误
        if not content and "candidates" in data and len(data["candidates"]) > 0:
            finish_reason = data["candidates"][0].get("finishReason", "")
            if finish_reason == "MAX_TOKENS":
                logging.error("提示: 模型达到 MAX_TOKENS 限制，请增加 max_output_tokens 配置（建议至少 4096）")
    else:
        logging.error(f"Google Gemini API error: {resp.status_code}, {resp.text[:500]}")
        raise Exception(f"Google Gemini API error: {resp.status_code}")

    # 格式化结果
    format_res = gen_utils.check_func_by_gen_config(item, content, gen_config, think=think)
    item['res'] = format_res
    item['think'] = think

    return item

@script.command("do_by_new_api")
@click.option("--check_count", default=1, type=int)
@click.option("--url_batch_size", default=10, type=int) # 每个节点并发多少
@click.option("--dir", default="/data/shi/gen/")
@click.option("--config_path", default=None)
@click.option("--max_size", default=None)
@click.option("--channel", default="local")  # 支持: local, remote, google
@click.option("--target_model", default=None) # 是否硬替换config中的modelkey_words, 方便调试模型
@click.option("--reasoning_effort", default='medium')
@click.option("--enable_think", default=False, type=bool)
def do_by_official_api(check_count, url_batch_size, dir, config_path, max_size, channel, target_model, reasoning_effort, enable_think):

    file_path = tools.path_choose(dir, "jsonl", exclude_keywords='done', max_nums=20)
    if not config_path:
        config_path = file_path.replace(".jsonl", ".json.config")
    if not os.path.exists(config_path):
        cprint("没自动匹配到config，手动选择一下吧")
        config_path = tools.path_choose(dir, "config")
    gen_config = tools.load_json(config_path)
    _ = GenConfig(**gen_config)



    if max_size is not None:
        max_size = int(max_size)
    tasks = tools.load_jsonl(file_path, max_size=int(max_size) if max_size else None)

    # 根据 channel 初始化不同的客户端
    google_access_token = None
    if channel == "google":
        cprint("使用 Google Gemini API (HTTP REST)", style='green')
        # 获取 Google Cloud access token
        google_access_token = get_google_access_token()
        cprint(f"已获取 Google access token: {google_access_token[:20]}...", style='green')
        client = None  # Google 使用 HTTP REST API
    elif channel == "local":
        client = openai.OpenAI(
            api_key=os.getenv("LOCAL_NEW_API_KEY"),
            base_url="http://192.168.12.226:7000/v1/",
        )
    else:
        client = openai.OpenAI(
            api_key=os.getenv("LIGHT_ALG_TOKEN"),
            base_url="http://150.136.111.38:8034/v1/",
        )

    @backoff.on_exception(backoff.expo, Exception, max_time=60, max_tries=2, raise_on_giveup=True)
    def warp_func(item):
        # Google Gemini 使用专用函数
        if channel == "google":
            return call_google_gemini(google_access_token, item, gen_config)

        # OpenAI 兼容的 API 调用
        messages = [{"role": "user", "content": item['prompt']}]
        if gen_config['system_prompt']:
            messages.insert(0, {"role": "system", "content": gen_config['system_prompt']})
        start_time = time.time()
        response = client.chat.completions.create(
            model=gen_config['model_keywords'],
            messages=messages,
            **gen_config['generate_config'],
        )
        cost = round(time.time() - start_time, 1)
        logging.info("new-api cost: %s, usage %s", cost, response.usage)
        content = response.choices[0].message.content
        # think = response.choices[0].message.reasoning_content
        think = getattr(response.choices[0].message, 'reasoning_content', None) or \
                getattr(response.choices[0].message, 'reasoning', None) or \
                ""
        format_res = gen_utils.check_func_by_gen_config(item, content, gen_config, think=think)
        item['res'] = format_res
        item['think'] = think
        return item

    keywords = 'prompt' if 'prompt' in tasks[0] else 'format_prompt'
    save_path = file_path + ".done"

    if target_model:
        gen_config['model_keywords'] = target_model
        save_path = file_path + ".done." + '.'.join(target_model.split("/"))
        cprint("set modelkeywords: ", gen_config['model_keywords'], style='red')

    if enable_think:
        gen_config['extra_body']={"thinking": {"type": "enabled"}} 
        save_path += ".think"

    if gen_config['model_keywords'] == 'doubao-seed-1-6-lite-251015':
        gen_config['generate_config']['reasoning_effort'] = reasoning_effort
        cprint("set reasoning_effort: ", gen_config['generate_config']['reasoning_effort'], style='red')
        save_path += "." + reasoning_effort

    cprint("save_path: ", save_path)

    if os.path.exists(save_path):
        done_data = tools.load_jsonl(save_path)
        done_prompt = set([i[keywords] for i in done_data if i])
        cprint("原始的TODO任务数量", len(tasks))
        cprint("已经完成的任务数量", len(done_data))
        cprint("剩余的TODO任务数量", len(tasks) - len(done_data))
        tasks = [i for i in tasks if i[keywords] not in done_prompt]
        cprint("剩余的TODO任务数量", len(tasks))

    for idx, i in enumerate(tasks):
        i['idx'] = idx
        # i['gen_config'] = gen_config

    for i in random.choices(tasks, k=check_count):
        cprint("start random check")
        res = warp_func(i)
        cprint(res['res'])
        import pdb
        pdb.set_trace()

    tools.execute_tasks_concurrently_for_item(
        tasks, warp_func, max_workers=url_batch_size, timeout=30,
        append_path=save_path, append_time_str=""
    )
    cprint("save_path: ", save_path)

@script.command("do")
@click.option("--check_count", default=1, type=int)
@click.option("--url_batch_size", default=50, type=int) # 每个节点并发多少
@click.option("--dir", default="/data/shi/gen/")
@click.option("--config_path", default=None)
@click.option("--localhost", is_flag=True, default=False) # 基于本地llm的请求, 8000-8010端口的api服务
@click.option("--save_path", default="")
@click.option("--max_size", default=None)
@click.option("--file_path", default=None)
def do(check_count, url_batch_size, dir, config_path, localhost, save_path, max_size, file_path):

    if file_path is None:
        file_path = tools.path_choose(dir, "jsonl")
    if not config_path:
        config_path = file_path.replace(".jsonl", ".json.config")
    if not os.path.exists(config_path):
        cprint("没自动匹配到config，手动选择一下吧")
        config_path = tools.path_choose(dir, "config")

    gen_config = tools.load_json(config_path)
    _ = GenConfig(**gen_config)

    if max_size is not None:
        max_size = int(max_size)

    urls = tools.auto_find_depoly_urls(gen_config['model_keywords'], only_local=localhost)
    cprint(f"urls: {urls}")
    if not urls:
        raise ValueError(f"model keywords: {gen_config['model_keywords']} not found")

    if max_size is not None:
        max_size = int(max_size)
    tasks = tools.load_jsonl(file_path, max_size=max_size)

    def warp_func(item):
        if 'format_prompt' in item:
            gen_func = gen_utils.req_lmdeploy_completion_api
        else:
            gen_func = partial(gen_utils.req_vllm_api_pipeline, system_prompt=gen_config['system_prompt'])

        res = gen_func(
            item, check_func=partial(
                gen_utils.check_func_by_gen_config, 
                gen_config=gen_config,
            ), 
            urls=urls, 
            **gen_config.get("generate_config", {})
        )
        return res

    keywords = 'prompt' if 'prompt' in tasks[0] else 'format_prompt'
    if not save_path:
        save_path = file_path + ".done"

    if os.path.exists(save_path):
        done_data = tools.load_jsonl(save_path)
        done_prompt = set([i[keywords] for i in done_data])
        cprint("原始的TODO任务数量", len(tasks))
        cprint("已经完成的任务数量", len(done_data))
        cprint("剩余的TODO任务数量", len(tasks) - len(done_data))
        tasks = [i for i in tasks if i[keywords] not in done_prompt]
        cprint("剩余的TODO任务数量", len(tasks))
    
    for idx, i in enumerate(tasks):
        i['idx'] = idx

    for i in random.choices(tasks, k=check_count):
        cprint("start random check")
        res = warp_func(i)
        cprint(res['res'])
    
    tools.execute_tasks_concurrently_for_item(
        tasks, warp_func, max_workers=url_batch_size*len(urls), timeout=30,
        append_path=save_path, append_time_str=""
    )


@script.command("stat_done_data")
@click.option("--stat_path", required=True) # label
@click.option("--file_path", default=None)
def stat_done_data(stat_path, file_path):
    if file_path is None:
        file_path = tools.path_choose("/data/shi/gen/", "done")
    counter = collections.Counter()
    for i in tools.yield_jsonl(file_path):
        if isinstance(i['res'], dict):
            counter[tools.get_value_by_dict_path(i['res'], stat_path)] += 1
        elif isinstance(i['res'], list):
            for j in i['res']:
                counter[tools.get_value_by_dict_path(j, stat_path)] += 1
        else:
            counter[i['res']] += 1
    tools.rich_print_counter(counter)


if __name__ == "__main__":
    script()