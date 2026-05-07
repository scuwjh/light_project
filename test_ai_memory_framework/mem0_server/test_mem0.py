#!/usr/bin/env python3
"""
Mem0 Test Script
测试记忆存储和检索功能
"""

import os
import sys

from mem0 import Memory


def _get_env(name: str, default: str = "") -> str:
    value = os.environ.get(name, default).strip()
    return value


def test_memory_with_pgvector():
    """使用 pgvector 测试记忆功能"""
    print("=" * 50)
    print("测试: 使用 pgvector 的记忆功能")
    print("=" * 50)

    # LLM 走自建网关
    local_api_key = _get_env("OPENAI_API_KEY")
    local_api_base = _get_env("OPENAI_BASE_URL") or _get_env("OPENAI_API_BASE") or "http://192.168.12.226:7000"

    # Embedding 走 SiliconFlow
    sf_api_key = _get_env("SILICONFLOW_API_KEY") or _get_env("EMBEDDING_API_KEY")
    sf_api_base = _get_env("SILICONFLOW_BASE_URL", "https://api.siliconflow.cn/v1")

    # Reranker（Mem0 内置 reranker 服务）
    reranker_provider = _get_env("MEM0_RERANKER_PROVIDER", "llm_reranker")
    reranker_model = _get_env("MEM0_RERANKER_MODEL", "gpt-4o-mini")
    reranker_api_key = _get_env("MEM0_RERANKER_API_KEY") or local_api_key

    print(f"LLM API Base: {local_api_base}")
    print(f"Embedding API Base: {sf_api_base}")
    print(f"Reranker Provider: {reranker_provider}")
    print(f"Reranker Model: {reranker_model}")

    if not local_api_key:
        print("错误: 需要设置 OPENAI_API_KEY 环境变量")
        return False
    if not sf_api_key:
        print("错误: 需要设置 SILICONFLOW_API_KEY 或 EMBEDDING_API_KEY 环境变量")
        return False

    # 兼容 mem0 内部组件：reranker 依赖 OPENAI_BASE_URL
    os.environ.pop("OPENAI_API_BASE", None)
    os.environ["OPENAI_BASE_URL"] = local_api_base
    os.environ["OPENAI_API_KEY"] = local_api_key

    config = {
        "version": "v1.1",
        "vector_store": {
            "provider": "pgvector",
            "config": {
                "host": "localhost",
                "port": 8432,
                "dbname": "postgres",
                "user": "postgres",
                "password": "postgres",
                "collection_name": "memories",
            },
        },
        "llm": {
            "provider": "openai",
            "config": {
                "model": "gpt-4o-mini",
                "api_key": local_api_key,
                "openai_base_url": local_api_base,
            }
        },
        "embedder": {
            "provider": "openai",
            "config": {
                "model": "Qwen/Qwen3-Embedding-8B",
                "api_key": sf_api_key,
                "openai_base_url": sf_api_base,
            }
        },
        "reranker": {
            "provider": reranker_provider,
            "config": {
                "provider": "openai",
                "model": reranker_model,
                "api_key": reranker_api_key,
                "top_k": 5,
                "temperature": 0.0,
                "max_tokens": 60,
            },
        },
    }

    try:
        print("正在初始化 Memory...")
        memory = Memory.from_config(config)
        print("Memory 配置成功!")

        # 测试添加记忆
        print("\n测试添加记忆...")
        messages = [
            {"role": "user", "content": "我最喜欢吃火锅，最不喜欢吃胡萝卜"},
            {"role": "assistant", "content": "好的，我记住你不喜欢胡萝卜了"},
        ]

        result = memory.add(messages, user_id="test_user")
        print(f"添加记忆成功: {result}")

        # 检索记忆
        print("\n测试检索记忆...")
        search_result = memory.search(query="用户喜欢吃什么", user_id="test_user", limit=3)
        print(f"检索结果: {search_result}")
        for item in search_result.get("results", []):
            if "rerank_score" in item:
                print(
                    f"  rerank_score={item.get('rerank_score')}, "
                    f"score={item.get('score')}, memory={item.get('memory', '')[:30]}"
                )

        # 获取所有记忆
        print("\n测试获取所有记忆...")
        all_memories = memory.get_all(user_id="test_user")
        print(f"所有记忆: {all_memories}")

        print("\n测试通过!")
        return True

    except Exception as e:
        print(f"测试失败: {e}")
        import traceback
        traceback.print_exc()
        return False


if __name__ == "__main__":
    print("Mem0 记忆框架测试脚本")
    print(f"Python 版本: {sys.version}")
    print(f"工作目录: {os.getcwd()}")
    print()

    # 运行测试
    result = test_memory_with_pgvector()

    print("\n" + "=" * 50)
    print("测试完成" if result else "测试失败")
    print("=" * 50)

    sys.exit(0 if result else 1)
