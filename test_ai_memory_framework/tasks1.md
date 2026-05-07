节点1：记忆框架安装、权限确认、API确认

目标：把 Mem0（mem0ai/mem0）和 EverMemOS（EverMind-AI/EverMemOS）两个框架安装好并配置完成，严格优先使用 Docker。

测试框架：Mem0 + EverMemOS
安装优先级：Docker / Docker Compose（Python环境已有，但优先Docker服务）
自建OpenAI网关（测试后你会删KEY）：
export MEMORY_LLM_API_KEY="<YOUR_LLM_API_KEY>"
export MEMORY_LLM_BASE_URL="http://192.168.12.226:7000/v1"
export MEMORY_LLM_MODEL="gpt-4o-mini"
科学上网代理：7891端口（仅需要使用代理的时候，例如拉取镜像）
模型调研结果（已确认）：
Mem0官方推荐：LLM = ${MEMORY_LLM_MODEL}（记忆提取最优）
EverMemOS官方推荐：LLM = ${MEMORY_LLM_MODEL}（评估基准模型）
embedding 模型统一使用 ${MEMORY_EMBEDDING_MODEL:-Qwen/Qwen3-Embedding-8B}
export MEMORY_EMBEDDING_API_KEY="<YOUR_EMBEDDING_API_KEY>"
export MEMORY_EMBEDDING_BASE_URL="https://api.siliconflow.cn/v1"
export MEMORY_EMBEDDING_MODEL="Qwen/Qwen3-Embedding-8B"
export MEMORY_RERANK_API_KEY="${MEMORY_EMBEDDING_API_KEY}"
export MEMORY_RERANK_BASE_URL="https://api.siliconflow.cn/v1/rerank"
export MEMORY_RERANK_MODEL="Qwen/Qwen3-Reranker-4B"
参考使用文档

import requests
import os

url = os.environ["MEMORY_EMBEDDING_BASE_URL"].rstrip("/") + "/embeddings"

payload = {
"model": os.environ["MEMORY_EMBEDDING_MODEL"],
"input": "Silicon flow embedding online: fast, affordable, and high-quality embedding services. come try it out!"
}
headers = {
"Authorization": f"Bearer {os.environ['MEMORY_EMBEDDING_API_KEY']}",
"Content-Type": "application/json"
}

response = requests.post(url, json=payload, headers=headers)

print(response.text)
必须按顺序逐条回复，每条前标 ✅ 或 ❌ + 详细说明。
任何涉及API_KEY的操作只允许用环境变量，绝不硬编码。
每做完一个大步骤都要生成 installation_report.md 并输出关键日志。
1：基本环境与权限检查（必须最先做）
当前运行环境是什么？（Claude Code沙箱 / 本地终端 / Cursor / VSCode？）请执行 docker --version 和 docker compose version，输出结果。
你是否有权限运行 docker compose up -d、挂载卷、创建网络的权限。
代理设置：拉取镜像时是否需要配置 http_proxy=http://127.0.0.1:7891？如果需要，请使用
2：模型api 连通性测试
测试内网网关连通性：请尝试 curl -I <http://192.168.12.226:7000/> 并输出结果（确认是否可访问），测试模型，embeding 模型是否可用。
3. 框架安装、基本权限配置、基本功能的测试。
基本功能的测试你可以随机早一些数据来测试记忆的存储、检索功能是否正常。等一切正常之后我会下发正式的测试任务。
