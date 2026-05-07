"""
ChainForge Custom Provider for Local OpenAI-compatible API
使用本地 NEW API 服务，支持 deepseek-chat 和 deepseek-reasoner 模型
"""

import os
import json
import time
from datetime import datetime
from chainforge.providers import provider
import openai

# 日志文件路径 - 可通过环境变量配置
LOG_FILE_PATH = os.getenv("CHAINFORGE_LOG_PATH", "/data/shi/gen/chainforge_requests.jsonl")


def log_request_to_jsonl(log_data: dict):
    """
    将请求记录追加到 jsonl 文件

    Args:
        log_data: 包含请求和响应信息的字典
    """
    try:
        # 确保日志目录存在
        log_dir = os.path.dirname(LOG_FILE_PATH)
        if log_dir and not os.path.exists(log_dir):
            os.makedirs(log_dir, exist_ok=True)

        # 追加写入 jsonl 文件
        with open(LOG_FILE_PATH, 'a', encoding='utf-8') as f:
            f.write(json.dumps(log_data, ensure_ascii=False) + '\n')

        print(f"[ChainForge] ✅ 日志已记录到: {LOG_FILE_PATH}")
    except Exception as e:
        print(f"[ChainForge] ⚠️ 日志记录失败: {e}")
        # 日志记录失败不应影响主流程

# 支持的模型列表
MODELS_TO_TEST = [
  # 各家公司的顶级模型
  "qwen/qwen3-max",
  "qwen-max",
  "openai/gpt-4o",
  "deepseek-reasoner",
  "gemini-2.5-pro",
  "gemini-3-pro-preview",
  "moonshotai/kimi-k2-thinking",
  "minimax/minimax-m2",
  "doubao-seed-1-8-251215",
  "openai/gpt-5.2-chat",
  "openai/gpt-5.2-pro",
  "x-ai/grok-4",
  "z-ai/glm-4.6",
  "anthropic/claude-sonnet-4",
  "o3-mini",
  'qwen/qwen3-235b-a22b-2507',
  'anthropic/claude-sonnet-4.5',
  "baidu/ernie-4.5-300b-a47b",

  # 稍微差一点的
  "amazon/nova-2-lite-v1",
  "gemini-3-flash-preview",
  "x-ai/grok-4-fast",
  "openai/gpt-5.2-chat",
  "openai/gpt-5-mini",
  "openai/gpt-oss-120b",
  "openai/gpt-oss-20b",

  # 一些特殊场景下的模型
  "deepseek/deepseek-r1-0528",
  "deepseek/deepseek-v3.2-speciale",
  "tngtech/deepseek-r1t2-chimera",
  "mistralai/ministral-14b-2512",
  "mistralai/mistral-nemo",
  'inflection/inflection-3-pi',
  "allenai/olmo-3-7b-instruct",
]

# Settings Schema - 定义可配置参数
LOCAL_API_SETTINGS_SCHEMA = {
    "settings": {
        "temperature": {
            "type": "number",
            "title": "temperature",
            "description": "控制响应的创造性和随机性 (0.0-2.0)",
            "default": 1.0,
            "minimum": 0.0,
            "maximum": 2.0,
            "multipleOf": 0.01,
        },
        "max_tokens": {
            "type": "integer",
            "title": "max_tokens",
            "description": "生成响应的最大 token 数量",
            "default": 4096,
            "minimum": 1,
            "maximum": 32768,
        },
    },
    "ui": {
        "temperature": {
            "ui:help": "默认 1.0，值越高越有创造性",
            "ui:widget": "range"
        },
        "max_tokens": {
            "ui:help": "默认 4096",
            "ui:widget": "range"
        },
    }
}


@provider(
    name="Local-API-1223",
    emoji="🚀",
    models=MODELS_TO_TEST,
    rate_limit=100,
    settings_schema=LOCAL_API_SETTINGS_SCHEMA
)
def LocalDeepSeekCompletion(
    prompt: str,
    model: str,
    chat_history=None,
    temperature: float = 1.0,
    max_tokens: int = 4096,
    **kwargs
) -> str:
    """
    调用本地 OpenAI 兼容 API 的自定义 provider

    Args:
        prompt: 用户输入的提示词
        model: 模型名称 (deepseek-chat 或 deepseek-reasoner)
        chat_history: 可选的对话历史 (ChainForge Chat Turn 节点使用）
        temperature: 温度参数
        max_tokens: 最大输出 token 数
        **kwargs: 其他参数

    Returns:
        str: 模型生成的响应文本
    """
    # 初始化 OpenAI 客户端
    api_key = os.getenv("LOCAL_NEW_API_KEY")
    if not api_key:
        raise ValueError("环境变量 LOCAL_NEW_API_KEY 未设置！请先设置 API Key")

    if model not in MODELS_TO_TEST:
        # gpt-4o 自动定向到 openai/gpt-4o
        for i in MODELS_TO_TEST:
            if model in i:
                model = i
                print(f"[ChainForge] 模型别名映射: {model}")
                break

    client = openai.OpenAI(
        api_key=api_key,
        base_url="http://192.168.12.226:7000/v1/",
    )

    # 构建消息列表
    messages = []

    # 如果有对话历史，先添加历史消息
    if chat_history:
        messages.extend(chat_history)

    # 添加当前用户消息
    messages.append({"role": "user", "content": prompt})

    print(f"[ChainForge] 调用模型: {model}, temperature={temperature}, max_tokens={max_tokens}")

    # 记录请求开始时间
    start_time = time.time()
    request_timestamp = datetime.now().isoformat()

    try:
        response = client.chat.completions.create(
            model=model,
            messages=messages,
            temperature=temperature,
            max_tokens=max_tokens,
        )

        # 计算耗时
        elapsed_time = round(time.time() - start_time, 2)

        # 提取响应内容（仅返回最终答案，不包含推理过程）
        content = response.choices[0].message.content

        # 提取推理内容（如果有）- 用于日志记录
        reasoning_content = getattr(response.choices[0].message, 'reasoning_content', None) or \
                           getattr(response.choices[0].message, 'reasoning', None) or ""

        # 提取 token 使用信息
        usage_info = {}
        if hasattr(response, 'usage'):
            usage_info = {
                "prompt_tokens": getattr(response.usage, 'prompt_tokens', 0),
                "completion_tokens": getattr(response.usage, 'completion_tokens', 0),
                "total_tokens": getattr(response.usage, 'total_tokens', 0),
            }
            print(f"[ChainForge] Token 使用: {usage_info}, 耗时: {elapsed_time}s")

        if reasoning_content:
            print(f"[ChainForge] 模型推理过程长度: {len(reasoning_content)} 字符（已记录到日志，不返回）")

        # 构建日志记录
        log_data = {
            "timestamp": request_timestamp,
            "provider": "Local-API",
            "model": model,
            "request": {
                "prompt": prompt,
                "messages": messages,
                "parameters": {
                    "temperature": temperature,
                    "max_tokens": max_tokens,
                }
            },
            "response": {
                "content": content,
                "reasoning_content": reasoning_content,  # 记录但不返回
            },
            "usage": usage_info,
            "elapsed_time": elapsed_time,
            "kwargs": kwargs,  # 记录额外参数
        }

        # 异步记录日志（不阻塞主流程）
        log_request_to_jsonl(log_data)

        # 仅返回最终答案
        return content

    except Exception as e:
        error_msg = f"调用本地 API 失败: {str(e)}"
        print(f"[ChainForge Error] {error_msg}")

        # 记录错误日志
        elapsed_time = round(time.time() - start_time, 2)
        log_data = {
            "timestamp": request_timestamp,
            "provider": "Local-API",
            "model": model,
            "request": {
                "prompt": prompt,
                "messages": messages,
                "parameters": {
                    "temperature": temperature,
                    "max_tokens": max_tokens,
                }
            },
            "error": str(e),
            "elapsed_time": elapsed_time,
        }
        log_request_to_jsonl(log_data)

        raise Exception(error_msg)

