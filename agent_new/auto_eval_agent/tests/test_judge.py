"""
测试judge节点调用大模型的方式

使用与judge节点完全相同的方法和参数调用大模型
"""

from pathlib import Path
from langchain_openai import ChatOpenAI
from dotenv import load_dotenv
import os

# 加载环境变量
load_dotenv()

# 配置模型（与judge节点相同）
model = ChatOpenAI(
    base_url=os.getenv("API_BASE"),
    api_key=os.getenv("API_KEY"),
    model=os.getenv("JUDGE_MODEL", "openai/gpt-5.2"),
    temperature=float(os.getenv("TEMPERATURE", "1.0")),
)

# 加载rush_order提示词
from prompts.rules import rush_order
prompt_template = rush_order.prompt

# 读取测试文件
file_name = "batch_v170A.txt"
file_path = Path("data") / file_name
with open(file_path, "r", encoding="utf-8") as f:
    text = f.read()

# 构造消息（与judge节点相同）
messages = [
    ("system", prompt_template),
    ("user", f"{file_name}\n\n{text}")
]

# 调用大模型
print("=" * 60)
print("开始调用大模型...")
print(f"规则: rush_order")
print(f"文件: {file_name}")
print(f"System消息长度: {len(prompt_template)} 字符")
print(f"User消息长度: {len(messages[1][1])} 字符")
print("=" * 60)

response = model.invoke(messages)

# 提取内容
if hasattr(response, "content"):
    content = response.content
else:
    content = str(response)

# 输出结果
print("\n" + "=" * 60)
print("大模型响应:")
print("=" * 60)
print(content)
print("\n" + "=" * 60)
print(f"响应长度: {len(content)} 字符")
print("=" * 60)
