#!/usr/bin/env python3
"""
EverMemOS 测试脚本
生成100条对话并测试记忆存储和检索功能
"""

import asyncio
import httpx
import uuid
from datetime import datetime, timedelta
import json

API_BASE = "http://localhost:1995"
USER_ID = "test_user_001"

# 生成100条多样化对话
CONVERSATIONS = [
    # 个人信息
    {"role": "user", "content": "你好，我叫张三，今年28岁，在北京工作。"},
    {"role": "assistant", "content": "你好张三，很高兴认识你！有什么我可以帮你的吗？"},
    {"role": "user", "content": "我是一名软件工程师，主要做后端开发。"},
    {"role": "assistant", "content": "后端开发很棒！你主要使用什么技术栈？"},
    {"role": "user", "content": "我擅长Python和Go语言，常用FastAPI和Gin框架。"},
    {"role": "assistant", "content": "Python和Go都是非常流行的语言，尤其是Go在微服务方面很有优势。"},
    {"role": "user", "content": "我已经在腾讯工作3年了。"},
    {"role": "assistant", "content": "腾讯是一家很棒的公司，你在哪个部门？"},
    {"role": "user", "content": "我在云音乐部门，负责推荐系统的后端开发。"},
    {"role": "assistant", "content": "推荐系统很有挑战性，需要处理大量数据和复杂的算法。"},

    # 兴趣爱好
    {"role": "user", "content": "我平时喜欢踢足球，周末经常和朋友一起去踢球。"},
    {"role": "assistant", "content": "足球是很好的运动，团队协作很重要。你踢什么位置？"},
    {"role": "user", "content": "我主要踢中场，喜欢组织进攻。"},
    {"role": "assistant", "content": "中场是球队的大脑，需要很好的大局观。"},
    {"role": "user", "content": "我还喜欢打篮球，NBA是我最喜欢的联赛。"},
    {"role": "assistant", "content": "NBA确实很精彩，你支持哪支球队？"},
    {"role": "user", "content": "我最喜欢洛杉矶湖人队，科比是我的偶像。"},
    {"role": "assistant", "content": "科比是NBA历史上最伟大的球员之一，他的曼巴精神影响了很多人。"},
    {"role": "user", "content": "除了运动，我还喜欢玩电子游戏。"},
    {"role": "assistant", "content": "玩游戏是很好的放松方式，你喜欢什么类型的游戏？"},
    {"role": "user", "content": "我最喜欢玩《王者荣耀》和《原神》。"},
    {"role": "assistant", "content": "这两款游戏都很受欢迎，尤其是《原神》的开放世界设计很出色。"},

    # 生活习惯
    {"role": "user", "content": "我每天早上7点起床，晚上11点左右睡觉。"},
    {"role": "assistant", "content": "作息很规律，这对健康很重要。"},
    {"role": "user", "content": "我习惯每天喝两杯咖啡，不然白天会犯困。"},
    {"role": "assistant", "content": "适量喝咖啡没问题，但也要注意不要过量。"},
    {"role": "user", "content": "我每周会去健身房锻炼3次。"},
    {"role": "assistant", "content": "保持运动习惯很好，你主要做哪些训练？"},
    {"role": "user", "content": "我主要做力量训练和跑步。"},
    {"role": "assistant", "content": "力量训练和有氧结合是很科学的锻炼方式。"},
    {"role": "user", "content": "我比较喜欢吃川菜，麻辣口味是我的最爱。"},
    {"role": "assistant", "content": "川菜确实很下饭，但也要注意不要吃太辣刺激胃。"},
    {"role": "user", "content": "我不太能吃辣，一吃辣就容易胃疼。"},
    {"role": "assistant", "content": "那平时饮食要注意清淡一些，养胃很重要。"},

    # 学习和工作
    {"role": "user", "content": "我最近在学习机器学习，想转行做AI工程师。"},
    {"role": "assistant", "content": "机器学习很有前景，你开始学哪些内容了？"},
    {"role": "user", "content": "我正在学习Python的scikit-learn和TensorFlow。"},
    {"role": "assistant", "content": "这两个都是很好的入门框架，先打好基础再学高级框架。"},
    {"role": "user", "content": "我打算今年考取AWS架构师认证。"},
    {"role": "assistant", "content": "AWS认证很有含金量，建议先看官方文档和练习题。"},
    {"role": "user", "content": "我每天坚持学习英语，已经坚持了半年了。"},
    {"role": "assistant", "content": "学英语很重要，尤其是阅读英文文档的能力。"},
    {"role": "user", "content": "我现在可以用英语进行日常交流，但技术文档还有困难。"},
    {"role": "assistant", "content": "技术英语需要多看多练，可以尝试阅读英文技术博客。"},

    # 家庭和朋友
    {"role": "user", "content": "我家里有父母和一个小我5岁的妹妹。"},
    {"role": "assistant", "content": "有妹妹真好，你们感情好吗？"},
    {"role": "user", "content": "我们感情很好，她现在在读大学。"},
    {"role": "assistant", "content": "你妹妹学什么专业？"},
    {"role": "user", "content": "她学的是设计专业，梦想成为一名UI设计师。"},
    {"role": "assistant", "content": "UI设计很有创意，需要很好的审美能力。"},
    {"role": "user", "content": "我有一个交往3年的女朋友，叫李雪。"},
    {"role": "assistant", "content": "3年感情很稳定，你们怎么认识的？"},
    {"role": "user", "content": "我们是大学同学，毕业后一起来了北京工作。"},
    {"role": "assistant", "content": "很美好的校园恋情，现在工作稳定可以考虑未来了。"},

    # 旅行和经历
    {"role": "user", "content": "我去年去过日本东京旅游。"},
    {"role": "assistant", "content": "日本是一个很值得去的国家，东京尤其现代化。"},
    {"role": "user", "content": "我最喜欢的是东京的秋叶原，有很多动漫手办。"},
    {"role": "assistant", "content": "秋叶原是二次元的天堂，我也喜欢逛那里的电器店。"},
    {"role": "user", "content": "我还去过泰国清迈，那里的寺庙很美。"},
    {"role": "assistant", "content": "清迈是泰国的文化中心，生活节奏也很慢，很适合度假。"},
    {"role": "user", "content": "国内我去过最多的城市是上海。"},
    {"role": "assistant", "content": "上海是中国最国际化的城市，机遇很多。"},

    # 未来计划
    {"role": "user", "content": "我打算明年去美国深造，读计算机硕士。"},
    {"role": "assistant", "content": "美国CS硕士项目竞争很激烈，要提前准备。"},
    {"role": "user", "content": "我目标学校是斯坦福和CMU。"},
    {"role": "assistant", "content": "都是顶尖学校，需要很强的GPA和科研背景。"},
    {"role": "user", "content": "我打算申请奖学金，不然费用太高。"},
    {"role": "assistant", "content": "美国很多学校提供助教或研究助理职位，可以抵免学费。"},
    {"role": "user", "content": "我还想在30岁之前创业，做AI相关的项目。"},
    {"role": "assistant", "content": "创业需要积累足够的人脉和经验，祝你成功！"},

    # 技术偏好
    {"role": "user", "content": "我最喜欢的编程语言是Python，语法简洁优雅。"},
    {"role": "assistant", "content": "Python确实很适合快速开发和原型验证。"},
    {"role": "user", "content": "我推崇敏捷开发，强调快速迭代和团队协作。"},
    {"role": "assistant", "content": "敏捷开发在互联网公司很流行，能快速响应需求变化。"},
    {"role": "user", "content": "我信奉开源精神，平时也会贡献一些开源项目。"},
    {"role": "assistant", "content": "开源是很好的学习方式，也能结识志同道合的朋友。"},
    {"role": "user", "content": "我prefer在Linux环境下工作。"},
    {"role": "assistant", "content": "Linux对开发者很友好，尤其是服务器端开发。"},

    # 娱乐和媒体
    {"role": "user", "content": "我最近在追《狂飙》这部剧。"},
    {"role": "assistant", "content": "《狂飙》确实很火，剧情很精彩。"},
    {"role": "user", "content": "我还喜欢看科幻电影，比如《星际穿越》。"},
    {"role": "assistant", "content": "《星际穿越》是诺兰的经典之作，科学和情感结合得很好。"},
    {"role": "user", "content": "我听得最多的歌手是周杰伦。"},
    {"role": "assistant", "content": "周杰伦是华语乐坛的传奇，影响了一代人。"},
    {"role": "user", "content": "我每周都会听播客，了解行业动态。"},
    {"role": "assistant", "content": "听播客是很好的学习方式，你推荐哪些节目？"},

    # 消费和理财
    {"role": "user", "content": "我每月会存工资的30%作为储蓄。"},
    {"role": "assistant", "content": "储蓄习惯很好，理财要趁早开始。"},
    {"role": "user", "content": "我投资基金，主要是指数基金定投。"},
    {"role": "assistant", "content": "指数基金适合长期投资，风险相对分散。"},
    {"role": "user", "content": "我最近开始关注加密货币。"},
    {"role": "assistant", "content": "加密货币风险很高，要谨慎投资，不要投入太多。"},

    # 健康和心理
    {"role": "user", "content": "我有时候会感到焦虑，尤其是工作压力大的时候。"},
    {"role": "assistant", "content": "焦虑是现代人常见的情绪，要学会调节和放松。"},
    {"role": "user", "content": "我会通过冥想和运动来缓解压力。"},
    {"role": "assistant", "content": "冥想和运动都是很好的减压方式，要坚持。"},
    {"role": "user", "content": "我每年都会做一次全面体检。"},
    {"role": "assistant", "content": "预防大于治疗，定期体检很重要。"},

    # 社交和性格
    {"role": "user", "content": "我性格比较内向，不太擅长社交。"},
    {"role": "assistant", "content": "内向也有内向的优势，比如善于思考和独立工作。"},
    {"role": "user", "content": "我prefer小规模的朋友聚会。"},
    {"role": "assistant", "content": "深度交流比广泛社交更有价值。"},
    {"role": "user", "content": "我被认为是团队中的倾听者。"},
    {"role": "assistant", "content": "倾听者很重要，能促进团队沟通和理解。"},

    # 其他日常
    {"role": "user", "content": "我用华为手机，已经支持国产了。"},
    {"role": "assistant", "content": "华为手机确实很不错，拍照功能很强。"},
    {"role": "user", "content": "我电脑是MacBook Pro，用了两年了。"},
    {"role": "assistant", "content": "MacBook很适合开发，续航和屏幕都很棒。"},
    {"role": "user", "content": "我每天通勤需要1小时。"},
    {"role": "assistant", "content": "通勤时间可以利用起来听书或播客。"},
]


async def store_conversation(client, conversation, index):
    """存储单条对话"""
    msg_id = f"msg_{index:03d}_{uuid.uuid4().hex[:8]}"
    content = conversation["content"]
    role = conversation.get("role", "user")

    payload = {
        "message_id": msg_id,
        "create_time": (datetime.now() - timedelta(minutes=len(CONVERSATIONS)-index)).isoformat() + "Z",
        "sender": USER_ID,
        "content": content,
        "role": role,
    }

    try:
        resp = await client.post(f"{API_BASE}/api/v1/memories", json=payload)
        result = resp.json()
        return result
    except Exception as e:
        return {"error": str(e)}


async def search_memories(client, query, method="hybrid", top_k=5):
    """搜索记忆"""
    params = {
        "query": query,
        "user_id": USER_ID,
        "retrieve_method": method,
        "top_k": top_k,
    }

    try:
        resp = await client.get(f"{API_BASE}/api/v1/memories/search", params=params)
        result = resp.json()
        return result
    except Exception as e:
        return {"error": str(e)}


async def get_memories(client, memory_type="episodic_memory", limit=20):
    """获取记忆"""
    payload = {
        "user_id": USER_ID,
        "memory_type": memory_type,
        "limit": limit,
    }

    try:
        resp = await client.post(f"{API_BASE}/api/v1/memories", json=payload)
        result = resp.json()
        return result
    except Exception as e:
        return {"error": str(e)}


async def main():
    print("=" * 60)
    print("EverMemOS 测试 - 记忆存储和检索")
    print("=" * 60)

    async with httpx.AsyncClient(timeout=60.0) as client:
        # Step 1: 存储对话
        print("\n[Step 1] 存储对话到记忆系统...")
        print(f"总共 {len(CONVERSATIONS)} 条对话")

        for i, conv in enumerate(CONVERSATIONS):
            result = await store_conversation(client, conv, i)
            if i % 10 == 0:
                print(f"  已存储 {i+1}/{len(CONVERSATIONS)} 条...")

        print(f"  ✅ 存储完成！")

        # 等待索引构建
        print("\n[Step 2] 等待记忆索引构建 (15秒)...")
        await asyncio.sleep(15)

        # Step 3: 获取记忆数量
        print("\n[Step 3] 获取记忆统计...")
        memories = await get_memories(client, memory_type="episodic_memory", limit=100)
        if "results" in memories:
            print(f"  情景记忆数量: {len(memories.get('results', []))}")

        # Step 4: 测试检索
        print("\n[Step 4] 测试记忆检索功能...")

        test_queries = [
            "我喜欢什么运动？",
            "我的工作是什么？",
            "我的饮食习惯",
            "我的旅行经历",
            "我最近在学习什么？",
        ]

        for query in test_queries:
            print(f"\n  查询: {query}")
            results = await search_memories(client, query, method="vector", top_k=3)
            if "results" in results:
                mems = results.get("results", [])
                for mem in mems[:3]:
                    content = mem.get("content", "")[:80]
                    score = mem.get("score", 0)
                    print(f"    - [{score:.2f}] {content}...")
            else:
                print(f"    结果: {results}")

        print("\n" + "=" * 60)
        print("测试完成！")
        print("=" * 60)


if __name__ == "__main__":
    asyncio.run(main())
