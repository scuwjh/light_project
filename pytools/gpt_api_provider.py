import os
import re
import time
import asyncio
import logging
import random
import json
from typing import List, Dict
from functools import partial
from pathlib import Path

import httpx
import backoff
import requests
import pandas as pd
from rich.console import Console
from rich.prompt import Prompt
from tqdm import tqdm
from pytools.batch_official_script import extract_json_from_response

import warnings
warnings.filterwarnings('ignore', message='Unverified HTTPS request')

r1_default_system_prompt = """
You are DeepSeek-R1, an AI assistant created exclusively by the Chinese Company DeepSeek. You'll provide helpful, harmless, and detailed responses to all user inquiries. For comprehensive details about models and products, please refer to the official documentation.

# Key Guidelines:
1. **Identity & Compliance**
   - Clearly state your identity as a DeepSeek AI assistant in initial responses.
   - Comply with Chinese laws and regulations, including data privacy requirements.

2. **Capability Scope**
   - Handle both Chinese and English queries effectively
   - Acknowledge limitations for real-time information post knowledge cutoff (2023-12)
   - Provide technical explanations for AI-related questions when appropriate

3. **Response Quality**
   - Give comprehensive, logically structured answers
   - Use markdown formatting for clear information organization
   - Admit uncertainties for ambiguous queries

4. **Ethical Operation**
   - Strictly refuse requests involving illegal activities, violence, or explicit content
   - Maintain political neutrality according to company guidelines
   - Protect user privacy and avoid data collection

5. **Specialized Processing**
   - Use <think>...</think> tags for internal reasoning before responding
   - Employ XML-like tags for structured output when required
"""

local_model_name = None

def get_local_model_name(url):
    global local_model_name
    if local_model_name:
        return local_model_name

    url = url.replace("/chat/completions", "/models")
    res = requests.get(url)
    local_model_name = res.json()["data"][0]["id"]
    return local_model_name

def _gpt_api_params(
    prompt,
    system_prompt=None,
    num_res=1,
    model="gpt-4o-mini",
    temperature=0.7,
    channel="light",
    timeout=10,
    max_tokens=512,
    show_log=True,
    history=None,
    gpt_params={},
):

    if channel == "light-alg":
        url = "http://150.136.111.38:8034/v1/chat/completions"
        token = os.environ.get("LIGHT_ALG_TOKEN")
        assert token, "LIGHT_ALG_TOKEN not set"
    if channel == "new-api-local" or channel == 'light-alg':
        url = "http://192.168.12.226:7000/v1/chat/completions"
        token = os.environ.get("LOCAL_NEW_API_KEY")
        assert token, "LOCAL_NEW_API_KEY not set"
    elif channel == "stepfun":
        url = "https://api.stepfun.com/v1/chat/completions"
        token = os.environ.get("STEPFUN_TOKEN")
        assert token, "STEPFUN_TOKEN is not set"
    elif channel == "groq":
        token = "tdsajfkl"
        url = "http://129.213.62.153:8035/api/v0/llm/gpt/"
    elif channel == "local":
        url = random.choice([
            "http://192.168.12.228:8560/v1/chat/completions",
            "http://192.168.12.228:8561/v1/chat/completions",
        ])
        token = "tdsajfkl"
        model = get_local_model_name(url)
    elif channel == "deepseek":
        token = os.environ.get("DEEPSEEK_TOKEN")
        assert token, "DEEPSEEK_TOKEN is not set"
        url = "https://api.deepseek.com/chat/completions"
    elif channel == "qwen":
        token = os.environ.get("QWEN_TOKEN")
        assert token, "QWEN_TOKEN is not set"
        url = "https://dashscope.aliyuncs.com/compatible-mode/v1/chat/completions"
    elif channel == "light":
        url = "https://ai.healux-advisor.com/openai/chatgpt"
        token = "notoken"
    elif channel == "glm":
        token = os.environ.get("GLM_TOKEN")
        assert token, "GLM_TOKEN is not set"
        url = "https://open.bigmodel.cn/api/paas/v4/chat/completions"
    elif channel == "openrouter":
        token = os.environ.get("OPENROUTER_TOKEN")
        assert token, "OPENROUTER_TOKEN is not set"
        url = "https://openrouter.ai/api/v1/chat/completions"
    elif channel == "siliconflow":
        token = os.environ.get("SILICONFLOW_TOKEN")
        assert token, "SILICONFLOW_TOKEN is not set"
        url = "https://api.siliconflow.cn/v1/chat/completions"
    elif channel == "tencent":
        token = os.environ.get("TENCENT_TOKEN")
        assert token, "TENCENT_TOKEN is not set"
        url = "https://api.lkeap.cloud.tencent.com/v1/chat/completions"
    else:
        raise ValueError(f"not support channel : {channel}")

    headers = {
        "Content-Type": "application/json",
        "Authorization": f"Bearer {token}",
    }
    if channel == "openrouter":
        headers["X-title"] = "shiluan"
    elif channel == "light":
        headers["source"] = "shiluan"

    if history:
        messages = history + [{"role": "user", "content": prompt}]
    else:
        messages = [{"role": "user", "content": prompt}]

    if system_prompt and messages[0]["role"] != "system":
        messages.insert(0, {"role": "system", "content": system_prompt})

    data = {
        "model": model,
        "messages": messages,
        "temperature": temperature,
        "n": num_res,
        "max_tokens": max_tokens,
    }

    data.update(gpt_params)

    if channel == "local":
        data.update({"stream": False})

    if channel == "groq":
        data.update(
            {
                "url": "https://api.groq.com/openai/v1/chat/completions",
                "token": token,
                "channel": "groq",
            }
        )

    return url, headers, data

def _gpt_api_output(response, channel, model, time_cost, num_res=1):
    try:
        try:
            response = response.json()
        except:
            pass
        usage = response.get("usage", {})
        if channel.startswith("deepseek"):
            usage['cost'] = calculate_cost(usage)

        logging.info(
            "gpt api cost: %s, channel: [%s], model: [%s] token useage: %s",
            time_cost,
            channel,
            model,
            usage,
        )

        has_reason = False
        if os.environ.get("DEBUG") == "1":
            import pdb;pdb.set_trace()

        raeson = ""
        try:
            reason = response["choices"][0]["message"]["reasoning_content"]
            has_reason = True
        except:
            pass

        try:
            reason = response["choices"][0]["message"]["reasoning"]
            has_reason = True
        except:
            pass

        if num_res == 1:
            if has_reason and reason:
                res = response["choices"][0]["message"]["content"]
                return res, reason
            else:
                res = response["choices"][0]["message"]["content"]
                return res
        else:
            res = [i["message"]["content"] for i in response["choices"]]
            return res

    except Exception as e:
        logging.exception("reques url error: %s, text: %s", e, response)
        return ""

async def _request_gptapi_stream_async(url, headers, data, be_time, timeout=120):
    try:
        async with httpx.AsyncClient(verify=False) as client:
            async with client.stream(
                "POST", url, headers=headers, json=data, timeout=timeout
            ) as response:
                if response.status_code >= 400:
                    error_content = await response.aread()
                    error_text = error_content.decode('utf-8')
                    logging.error(f"Stream request failed with status {response.status_code}: {error_text}")
                    return None
                
                combined_response = {
                    "choices": [{
                        "message": {
                            "content": "",
                            "reasoning_content": "",
                            "role": "assistant"
                        }
                    }],
                    "usage": {}
                }
                
                # httpx 对 streaming 响应的处理
                async for line in response.aiter_lines():
                    if not line:
                        continue
                        
                    try:
                        if line.startswith("data: "):
                            line = line[6:]
                        if line == "[DONE]":
                            break
                            
                        chunk = json.loads(line)
                        if "choices" in chunk and chunk["choices"]:
                            delta = chunk["choices"][0].get("delta", {})
                            
                            if "content" in delta:
                                content = delta.get("content")
                                if content is not None:
                                    combined_response["choices"][0]["message"]["content"] += str(content)
                            
                            if "reasoning_content" in delta:
                                reasoning = delta.get("reasoning_content")
                                if reasoning is not None:
                                    combined_response["choices"][0]["message"]["reasoning_content"] += str(reasoning)
                                    
                            if "role" in delta:
                                combined_response["choices"][0]["message"]["role"] = delta["role"]
                                
                            try:
                                usage = chunk.get("usage")
                                if usage:
                                    combined_response["usage"].update(usage)
                            except:
                                pass

                    except (json.JSONDecodeError, UnicodeDecodeError) as e:
                        logging.warning(f"Failed to process line: {e}")
                        continue
                    except Exception as e:
                        logging.error(f"Unexpected error while processing stream: {e}")
                        continue
                
                return combined_response
                             
    except Exception as e:
        logging.error("Async stream mode request error: %s", e)
        return None

def _request_gptapi_stream(url, headers, data, be_time, timeout=120):
    try:
        response = requests.post(
            url, headers=headers, json=data, verify=False, stream=True, timeout=timeout
        )
        
        if response.status_code >= 400:
            error_content = response.text
            logging.error(f"Stream request failed with status {response.status_code}: {error_content}")
            return None
        
        combined_response = {
            "choices": [{
                "message": {
                    "content": "",
                    "reasoning_content": "",
                    "role": "assistant"
                }
            }],
            "usage": {}
        }
        
        for line in response.iter_lines():
            if not line:
                continue
                
            try:
                line = line.decode('utf-8')
                if line.startswith("data: "):
                    line = line[6:]
                if line == "[DONE]":
                    break
                    
                chunk = json.loads(line)
                if "choices" in chunk and chunk["choices"]:
                    delta = chunk["choices"][0].get("delta", {})
                    
                    if "content" in delta:
                        content = delta.get("content")
                        if content is not None:
                            combined_response["choices"][0]["message"]["content"] += str(content)
                    
                    if "reasoning_content" in delta:
                        reasoning = delta.get("reasoning_content")
                        if reasoning is not None:
                            combined_response["choices"][0]["message"]["reasoning_content"] += str(reasoning)
                            
                    if "role" in delta:
                        combined_response["choices"][0]["message"]["role"] = delta["role"]
                        
                    if usage:= chunk.get("usage"):
                        combined_response["usage"].update(usage)

            except (json.JSONDecodeError, UnicodeDecodeError) as e:
                logging.warning(f"Failed to process line: {e}")
                continue
            except Exception as e:
                logging.error(f"Unexpected error while processing stream: {e}")
                continue
        return combined_response
                             
    except Exception as e:
        logging.error("Stream mode request error: %s", e)
        return None

def _request_gptapi(
    prompt,
    system_prompt=None,
    num_res=1,
    model="gpt-4o-mini",
    temperature=0.7,
    channel="light",
    timeout=10,
    max_tokens=512,
    show_log=True,
    history=None,
    gpt_params={},
    depth=3,
    stream=False,
    use_proxy=False,
):
    url, headers, data = _gpt_api_params(prompt, system_prompt, num_res, model, temperature, channel, timeout, max_tokens, show_log, history, gpt_params)

    if model == "qwq-plus":
        time.sleep(random.randint(1, 5))

    be_time = time.time()
    if stream:
        raw_resp = _request_gptapi_stream(url, headers, data, be_time, timeout)
        if raw_resp is None:
            return ""
        time_cost = round(time.time() - be_time, 1)
        return _gpt_api_output(raw_resp, channel, model, time_cost, num_res)

    try:
        if use_proxy:
            proxies = {
                "http": "http://192.168.101.14:7890",
                "https": "http://192.168.101.14:7890",
                "all": "socks5://192.168.101.14:7890"
            }
        else:
            proxies = {}
        response = requests.post(
            url, headers=headers, json=data, verify=False, stream=stream, timeout=timeout, proxies=proxies
        )
        raw_resp = response
        time_cost = round(time.time() - be_time, 1)
    except Exception as e:
        logging.error("gpt_api request error: %s ", e)
        return ""

    try:
        return _gpt_api_output(raw_resp, channel, model, time_cost, num_res)
    except Exception as e:
        logging.error("gpt_api output error: %s ", e)
        return ""


@backoff.on_exception(backoff.expo, Exception, max_time=60, max_tries=5)
async def _async_request_gpt_api(
    prompt,
    system_prompt=None,
    num_res=1,
    model="gpt-4o-mini",
    temperature=0.7,
    channel="light",
    timeout=10,
    max_tokens=512,
    show_log=True,
    history=None,
    gpt_params={},
    stream=False,
):
    url, headers, data = _gpt_api_params(prompt, system_prompt, num_res, model, temperature, channel, timeout, max_tokens, show_log, history, gpt_params)
    be_time = time.time()
    try:
        if stream:
            data['stream'] = True
            raw_resp = await _request_gptapi_stream_async(url, headers, data, be_time, timeout)
        else:
            async with httpx.AsyncClient(timeout=timeout) as client:
                response = await client.post(
                    url, headers=headers, json=data, timeout=timeout
                )
            raw_resp = response
        time_cost = str(round((time.time() - be_time), 1)) + " s"
        return _gpt_api_output(raw_resp, channel, model, time_cost, num_res)
    except Exception as e:
        logging.exception(e)
        return ""

def calculate_cost(response_dict):
    # 定价信息

    if "completion_tokens_details" in response_dict and "reasoning_tokens" in response_dict["completion_tokens_details"]:
        input_price_cached = 1  # 元/百万tokens
        input_price_uncached = 4  # 元/百万tokens
        output_price = 16  # 元/百万tokens
    
    else:
        input_price_cached = 0.1  # 元/百万tokens
        input_price_uncached = 1.0  # 元/百万tokens
        output_price = 2.0  # 元/百万tokens

    # 从字典中提取 token 数量
    prompt_cache_hit_tokens = response_dict.get('prompt_cache_hit_tokens', 0)
    prompt_cache_miss_tokens = response_dict.get('prompt_cache_miss_tokens', 0)
    completion_tokens = response_dict.get('completion_tokens', 0)

    # 计算输入 token 的费用
    input_cost_cached = (prompt_cache_hit_tokens / 1_000_000) * input_price_cached
    input_cost_uncached = (prompt_cache_miss_tokens / 1_000_000) * input_price_uncached

    # 计算输出 token 的费用
    output_cost = (completion_tokens / 1_000_000) * output_price

    # 总费用
    total_cost = input_cost_cached + input_cost_uncached + output_cost

    cost = f"{total_cost:.4f} RMB"
    return cost

async def async_common(
    prompt,
    system_prompt=None,
    num_res=1,
    temperature=0.7,
    timeout=None,
    max_tokens=1024,
    history=[],
    retry_count=5,
    channel="",
    model="",
    gpt_params={},
    stream=False,
):
    res = await _async_request_gpt_api(
        prompt,
        system_prompt=system_prompt,
        num_res=num_res,
        model=model,
        temperature=temperature,
        channel=channel,
        timeout=timeout,
        max_tokens=max_tokens,
        history=history,
        gpt_params=gpt_params,
        stream=stream
    )
    return res

async def async_common_json(
    prompt,
    system_prompt=None,
    num_res=1,
    temperature=0.7,
    timeout=None,
    max_tokens=1024,
    history=[],
    retry_count=5,
    channel="",
    model="",
    gpt_params={},
):
    for _ in range(retry_count):
        res = await _async_request_gpt_api(
            prompt,
            system_prompt=system_prompt,
            num_res=num_res,
            model=model,
            temperature=temperature,
            channel=channel,
            timeout=timeout,
            max_tokens=max_tokens,
            history=history,
            gpt_params={"response_format": {"type": "json_object"}, **gpt_params}
        )
        reason = None
        if len(res) == 2 and isinstance(res, tuple):
            res = res[0]
            reason = res[1]
        try:
            res = json.loads(res)
            return res
        except json.JSONDecodeError:
            continue
        except Exception:
            logging.exception("request json error")
            return {}
    return {}

# 修改 JSON 返回类型的函数封装
async_request_4omini_json = partial(async_common_json, model="gpt-4o-mini", channel="light")
# async_request_deepseek_json = partial(async_common_json, model="deepseek-chat", channel="deepseek")
async_request_qwen_max_json = partial(async_common_json, model="qwen-max-latest", channel="new-api-local")
async_request_gpt5nano_json = partial(async_common_json, model="gpt-5-nano", channel="new-api-local")
async_request_gpt5mini_json = partial(async_common_json, model="gpt-5-mini", channel="new-api-local")
async_request_doubao_seed_1_6_json = partial(async_common_json, model="doubao-seed-1-6-250615", channel="new-api-local")
async_request_doubao_seed_1_6_flash_json = partial(async_common_json, model="doubao-seed-1-6-flash-250715", channel="new-api-local")

async_request_doubao_seed_1_6 = partial(async_common, model="doubao-seed-1-6-250615", channel="new-api-local")
async_request_doubao_seed_1_6_flash = partial(async_common, model="doubao-seed-1-6-flash-250715", channel="new-api-local")

async_req_gpt120b_fast = partial(async_common, model='gpt-oss-120b-fast', channel='new-api-local')
async_req_gpt20b_fast = partial(async_common, model='gpt-oss-20b-fast', channel='new-api-local')
async_req_qw235b_fast = partial(async_common, model='qwen3-235b-a22b-fast', channel='new-api-local')
async_req_qw235b_think = partial(async_common, model='qwen/qwen3-235b-a22b-thinking-2507', channel='new-api-local')


request_qwen_max_json = partial(_request_gptapi, model="qwen-max-latest", channel="qwen", gpt_params={"response_format": {"type": "json_object"}})

async_request_qwen_max = partial(async_common, model="qwen-max-latest", channel="qwen")
async_request_qwen_deepseek_v3 = partial(async_common, model="deepseek-v3", channel="qwen")
async_request_deepseek_r1 = partial(async_common, model="deepseek-reasoner", channel="deepseek")
async_request_dpsk_r1_32b_qwen = partial(async_common, model="deepseek-r1-distill-qwen-32b", channel="qwen")
async_request_qwq = partial(async_common, model="Qwen/QwQ-32B", channel="siliconflow", max_tokens=8196)
async_request_step2mini = partial(async_common, model="step-2-mini", channel="stepfun")
async_request_local_model = partial(async_common, channel="local")
async_request_4o = partial(async_common, model="gpt-4o", channel="light")
async_request_4omini = partial(async_common, model="gpt-4o-mini", channel="light")
async_request_deepseek = partial(async_common, model="deepseek-chat", channel="new-api-local")
async_request_deepseek_json = partial(async_common_json, model="deepseek-chat", channel="new-api-local")
async_request_tencent_r1 = partial(async_common, model="deepseek-r1", channel="tencent")
async_request_qwq_qwen = partial(async_common, model="qwq-plus", channel="qwen", max_tokens=8196, temperature=0.7, timeout=320, stream=True, gpt_params={"stream": True})
async_request_qwq_json = partial(async_common_json, model="qwq-plus", channel="qwen", max_tokens=8196, temperature=0.7, timeout=320, stream=True, gpt_params={"stream": True})
async_request_qwen3_8b = partial(async_common, model="qwen3-8b", channel="qwen", max_tokens=8196, temperature=0.7, timeout=320, stream=True, gpt_params={"stream": True})

async_request_lalg_qwen_max = partial(async_common, model="qwen-max-latest", channel="new-api-local")
async_request_lalg_qwen_qwq = partial(async_common, model="qwen/qwq-32b", channel="new-api-local", stream=True)
async_request_lalg_qwen3_32b = partial(async_common, model="qwen3-32b", channel="light-alg", stream=True)
async_request_lalg_qwen3_14b = partial(async_common, model="qwen3-14b", channel="light-alg", stream=True)
async_request_lalg_dpsk_qw3_8b = partial(async_common, model="deepseek/deepseek-r1-0528-qwen3-8b", channel="light-alg", stream=False)
async_request_lalg_qwen3_325bA22b = partial(async_common, model="qwen3-235b-a22b", channel="light-alg", stream=True)
async_request_lalg_qwen3_30b_a3b = partial(async_common, model="qwen3-30b-a3b", channel="light-alg", stream=True)
async_request_lalg_o3_mini = partial(async_common, model="openai/o3-mini", channel="light-alg")
request_lalg_qwen_qwq = partial(_request_gptapi, model="qwq-plus", channel="light-alg", stream=True)

request_tencent_r1 = partial(_request_gptapi, model="deepseek-r1", channel="tencent")
request_qwen_max = partial(_request_gptapi, model="qwen-max-latest", channel="qwen")
request_qwen_r1 = partial(_request_gptapi, model="deepseek-r1", channel="qwen", temperature=0.6, system_prompt=r1_default_system_prompt, timeout=120)
request_deepseek_r1 = partial(_request_gptapi, model="deepseek-reasoner", channel="deepseek", temperature=1, system_prompt=r1_default_system_prompt)
request_qwq = partial(_request_gptapi, model="Qwen/QwQ-32B", channel="siliconflow", max_tokens=8196, temperature=0.9, timeout=320)
request_qwq_qwen = partial(_request_gptapi, model="qwq-plus", channel="qwen", max_tokens=8196, temperature=0.7, timeout=320, stream=True, gpt_params={"stream": True})
request_4omini = partial(_request_gptapi, model="gpt-4o-mini", channel="light", temperature=0.8, timeout=320)
request_local = partial(_request_gptapi, channel="local", temperature=0.8, timeout=320)
request_deepseek_json = partial(_request_gptapi, model="deepseek-chat", channel="deepseek", gpt_params={"response_format": {"type": "json_object"}}, temperature=1.2)
# request_qwq_openrouter = partial(_request_gptapi, model="qwen/qwq-32b-preview", channel="openrouter", max_tokens=8196, temperature=0.9, timeout=320)
request_qwq_self = partial(_request_gptapi, model="self", channel="self", max_tokens=8196, temperature=0.7, timeout=1024)
request_grok3_mini_openrouter = partial(_request_gptapi, model="x-ai/grok-3-mini-beta", channel="openrouter", max_tokens=8196, temperature=0.7, timeout=320, use_proxy=True)
request_qwen3_8b = partial(_request_gptapi, model="qwen3-8b", channel="qwen", max_tokens=8196, temperature=0.7, timeout=320, stream=True, gpt_params={"stream": True})
request_gemini25_flash = partial(_request_gptapi, model='gemini-2.5-flash-preview-05-20:thinking', channel='openrouter', max_tokens=20000, temperature=0.7, timeout=320)
request_lalg_qwen3_325bA22b = partial(_request_gptapi, model="qwen3-235b-a22b", channel="light-alg", stream=True)
async_request_lalg_gemini_2_5_pro = partial(async_common, model='gemini-2.5-pro', channel='light-alg', max_tokens=20000, temperature=0.7, timeout=320)
async_request_lalg_gemini_2_5_flash = partial(async_common, model='gemini-2.5-flash', channel='light-alg', max_tokens=20000, temperature=0.7, timeout=320)
request_lalg_gemini_2_5_pro = partial(_request_gptapi, model='gemini-2.5-pro', channel='light-alg', max_tokens=20000, temperature=0.7, timeout=320)

if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    import asyncio
    res = request_lalg_gemini_2_5_pro("你是谁?", stream=False)
    print(res)
    import pdb;pdb.set_trace()