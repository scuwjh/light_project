#!/usr/bin/env python3
"""
Mem0 完整测试脚本
生成100条对话记录并测试记忆功能
"""

import os
import sys
import json
from datetime import datetime

from mem0 import Memory


def _get_env(name: str, default: str = "") -> str:
    return os.environ.get(name, default).strip()


def get_memory_config():
    """获取 Mem0 配置"""
    sf_api_key = _get_env("SILICONFLOW_API_KEY") or _get_env("EMBEDDING_API_KEY")
    sf_api_base = _get_env("SILICONFLOW_BASE_URL", "https://api.siliconflow.cn/v1")
    local_api_key = _get_env("OPENAI_API_KEY")
    local_api_base = _get_env("OPENAI_BASE_URL") or _get_env("OPENAI_API_BASE") or "http://192.168.12.226:7000"

    reranker_provider = _get_env("MEM0_RERANKER_PROVIDER", "llm_reranker")
    reranker_model = _get_env("MEM0_RERANKER_MODEL", "gpt-4o-mini")
    reranker_api_key = _get_env("MEM0_RERANKER_API_KEY") or local_api_key

    if not local_api_key:
        raise RuntimeError("缺少 OPENAI_API_KEY 环境变量（用于 LLM/Reranker）")
    if not sf_api_key:
        raise RuntimeError("缺少 SILICONFLOW_API_KEY 或 EMBEDDING_API_KEY 环境变量（用于 Embedding）")

    # 清理旧环境变量并设置 reranker 使用的默认 OpenAI 基址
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
    return config


def generate_conversations():
    """生成100条模拟对话记录"""
    conversations = []

    # 对话模板 - 个人信息
    personal_info = [
        ({"role": "user", "content": "我叫张三，今年28岁，在北京工作"}, {"role": "assistant", "content": "很高兴认识你，张三！"}),
        ({"role": "user", "content": "我是一名软件工程师"}, {"role": "assistant", "content": "软件工程师很棒！现在主要做什么技术栈？"}),
        ({"role": "user", "content": "我在字节跳动工作"}, {"role": "assistant", "content": "字节跳动是大公司啊！做什么业务？"}),
        ({"role": "user", "content": "我本科毕业于清华大学计算机系"}, {"role": "assistant", "content": "清华高材生！学历很强"}),
        ({"role": "user", "content": "我住在朝阳区望京"}, {"role": "assistant", "content": "望京是北京很繁华的地段"}),
    ]

    # 偏好信息
    preferences = [
        ({"role": "user", "content": "我最喜欢吃火锅，特别是海底捞"}, {"role": "assistant", "content": "海底捞服务确实很好！"}),
        ({"role": "user", "content": "我不喜欢吃胡萝卜和青椒"}, {"role": "assistant", "content": "好的，我记住你不吃胡萝卜和青椒"}),
        ({"role": "user", "content": "我喜欢喝美式咖啡，不加糖"}, {"role": "assistant", "content": "美式咖啡，很注重健康"}),
        ({"role": "user", "content": "我平时喜欢听周杰伦的歌"}, {"role": "assistant", "content": "周董的歌确实经典！"}),
        ({"role": "user", "content": "我喜欢看科幻电影，特别是盗梦空间"}, {"role": "assistant", "content": "盗梦空间是诺兰的经典之作"}),
        ({"role": "user", "content": "我平时喜欢打羽毛球"}, {"role": "assistant", "content": "羽毛球是很好的运动"}),
        ({"role": "user", "content": "我不喜欢下雨天"}, {"role": "assistant", "content": "理解，下雨天确实不太方便"}),
        ({"role": "user", "content": "我喜欢旅行，去过日本和泰国"}, {"role": "assistant", "content": "日本和泰国都很值得去！"}),
    ]

    # 工作相关
    work_related = [
        ({"role": "user", "content": "我最近在用 Python 开发后端服务"}, {"role": "assistant", "content": "Python 很适合快速开发"}),
        ({"role": "user", "content": "我最近在使用 FastAPI 框架"}, {"role": "assistant", "content": "FastAPI 性能很好，文档也很完善"}),
        ({"role": "user", "content": "我在学习 Rust 编程语言"}, {"role": "assistant", "content": "Rust 很适合系统级编程"}),
        ({"role": "user", "content": "我最近在用 Docker 部署服务"}, {"role": "assistant", "content": "Docker 是现代部署的标准"}),
        ({"role": "user", "content": "我在学习 Kubernetes"}, {"role": "assistant", "content": "K8s 是容器编排的核心"}),
        ({"role": "user", "content": "我最近在用 PostgreSQL 数据库"}, {"role": "assistant", "content": "PostgreSQL 是很强大的开源数据库"}),
        ({"role": "user", "content": "我在使用 Redis 做缓存"}, {"role": "assistant", "content": "Redis 性能很高"}),
        ({"role": "user", "content": "我最近在搭建 CI/CD 流程"}, {"role": "assistant", "content": "CI/CD 能提高开发效率"}),
    ]

    # 生活相关
    lifestyle = [
        ({"role": "user", "content": "我每天早上7点起床"}, {"role": "assistant", "content": "早起是个好习惯"}),
        ({"role": "user", "content": "我一般晚上11点睡觉"}, {"role": "assistant", "content": "作息比较规律"}),
        ({"role": "user", "content": "我周末喜欢去健身房"}, {"role": "assistant", "content": "健身保持健康"}),
        ({"role": "user", "content": "我养了一只猫叫咪咪"}, {"role": "assistant", "content": "猫猫很可爱！"}),
        ({"role": "user", "content": "我最近在学做菜"}, {"role": "assistant", "content": "自己做饭很健康"}),
        ({"role": "user", "content": "我每天喝两杯咖啡"}, {"role": "assistant", "content": "咖啡提神醒脑"}),
        ({"role": "user", "content": "我在学吉他"}, {"role": "assistant", "content": "吉他是很棒的乐器"}),
        ({"role": "user", "content": "我最近在读三体这本书"}, {"role": "assistant", "content": "三体是国产科幻经典"}),
    ]

    # 情感/社交
    emotional = [
        ({"role": "user", "content": "我最近工作压力有点大"}, {"role": "assistant", "content": "要注意休息，别太拼"}),
        ({"role": "user", "content": "我和女朋友准备年底结婚"}, {"role": "assistant", "content": "恭喜！好事将近"}),
        ({"role": "user", "content": "我父母住在上海"}, {"role": "assistant", "content": "离家不远，可以常回去看看"}),
        ({"role": "user", "content": "我有一个妹妹在上大学"}, {"role": "assistant", "content": "兄妹关系好"}),
        ({"role": "user", "content": "我和同事关系都很融洽"}, {"role": "assistant", "content": "良好的职场关系很重要"}),
    ]

    # 扩展到100条对话
    all_conversations = personal_info + preferences + work_related + lifestyle + emotional

    # 重复扩展到约100条
    while len(conversations) < 100:
        for conv in all_conversations:
            if len(conversations) >= 100:
                break
            conversations.append(conv)

    return conversations[:100]


def test_memory():
    """测试 Mem0 记忆功能"""
    print("=" * 60)
    print("Mem0 完整测试开始")
    print("=" * 60)

    # 初始化 Memory
    config = get_memory_config()
    memory = Memory.from_config(config)
    print("Memory 初始化成功!")

    # 生成对话
    conversations = generate_conversations()
    print(f"生成了 {len(conversations)} 条对话记录")

    # 存储对话到记忆系统
    print("\n开始存储对话到记忆系统...")
    user_id = "test_user_100"

    # 清理历史测试数据，保证统计准确
    try:
        memory.delete_all(user_id=user_id)
        print("已清理该用户历史记忆")
    except Exception:
        pass

    stored_count = 0
    for i, (user_msg, assistant_msg) in enumerate(conversations):
        messages = [user_msg, assistant_msg]
        try:
            result = memory.add(messages, user_id=user_id)
            stored_count += 1
            if (i + 1) % 20 == 0:
                print(f"  已存储 {i + 1} 条对话...")
        except Exception as e:
            print(f"  存储第 {i + 1} 条对话失败: {e}")

    print(f"成功存储 {stored_count} 条对话")

    # 获取所有记忆
    print("\n获取所有记忆...")
    all_memories = memory.get_all(user_id=user_id)
    memory_count = len(all_memories.get('results', []))
    print(f"记忆总数: {memory_count}")

    # 打印记忆内容
    print("\n记忆内容:")
    print("-" * 40)
    for i, mem in enumerate(all_memories.get('results', [])[:10]):
        print(f"{i+1}. {mem.get('memory', 'N/A')}")
    if memory_count > 10:
        print(f"... 还有 {memory_count - 10} 条记忆")

    # 测试检索功能
    print("\n" + "=" * 60)
    print("测试检索功能（启用 reranker）")
    print("=" * 60)

    test_queries = [
        ("用户的基本信息是什么？", "个人信息"),
        ("用户有什么爱好？", "兴趣爱好"),
        ("用户的工作是什么？", "工作相关"),
        ("用户的饮食习惯是什么？", "饮食偏好"),
        ("用户的作息时间是怎样的？", "生活习惯"),
    ]

    retrieval_results = []
    for query, desc in test_queries:
        print(f"\n查询: {query}")
        print(f"类型: {desc}")
        result = memory.search(query=query, user_id=user_id, limit=5)
        results_list = result.get('results', [])
        print(f"找到 {len(results_list)} 条相关记忆:")
        for r in results_list:
            score = r.get("score", 0)
            rerank_score = r.get("rerank_score")
            if rerank_score is not None:
                print(
                    f"  - {r.get('memory', 'N/A')} "
                    f"(score: {score:.4f}, rerank_score: {rerank_score:.4f})"
                )
            else:
                print(f"  - {r.get('memory', 'N/A')} (score: {score:.4f})")
        retrieval_results.append({
            "query": query,
            "type": desc,
            "count": len(results_list),
            "results": [
                {
                    "memory": r.get("memory", ""),
                    "score": r.get("score", 0),
                    "rerank_score": r.get("rerank_score"),
                }
                for r in results_list
            ],
        })

    # 保存结果到文件
    output = {
        "test_date": datetime.now().isoformat(),
        "reranker_enabled": True,
        "total_conversations": len(conversations),
        "stored_conversations": stored_count,
        "memory_count": memory_count,
        "retrieval_results": retrieval_results
    }

    output_file = "mem0_test_results.json"
    with open(output_file, 'w', encoding='utf-8') as f:
        json.dump(output, f, ensure_ascii=False, indent=2)
    print(f"\n结果已保存到 {output_file}")

    print("\n" + "=" * 60)
    print("测试完成!")
    print("=" * 60)

    return output


if __name__ == "__main__":
    test_memory()
