"""验证截断原因的测试脚本"""

import json
from pathlib import Path
from langchain_openai import ChatOpenAI
from dotenv import load_dotenv

load_dotenv()

# 读取 batch 文件
batch_file = Path("/data/wangjiahao/wjh_project/auto_eval_agent/test_results/batch_v1.6.5_exp.txt")
batch_content = batch_file.read_text(encoding="utf-8")

# 只取前 10 个订单
blocks = batch_content.strip().split("\n==============================\n")
first_10 = "\n==============================\n".join(blocks[:10])

# 读取 rush_order 规则
from prompts import rush_order
prompt_template = rush_order.prompt
full_prompt = prompt_template.format(test_result=first_10)

# 调用模型
model = ChatOpenAI(
    model="deepseek-chat",
    temperature=1,
)

print("=" * 60)
print("测试：处理 10 个订单")
print("=" * 60)

response = model.invoke(full_prompt)

# 检查 finish_reason
if hasattr(response, 'response_metadata'):
    print(f"\nfinish_reason: {response.response_metadata.get('finish_reason')}")
else:
    print("\n响应元数据:")
    print(f"响应类型: {type(response)}")
    print(f"响应属性: {[attr for attr in dir(response) if not attr.startswith('_')]}")

# 检查内容
content = response.content if hasattr(response, 'content') else str(response)
print(f"\n输出长度: {len(content)} characters")

# 检查是否截断
if "# Report for File 10:" in content:
    pos = content.find("# Report for File 10:")
    print(f"\nFile 10 开始位置: {pos}")
    print(f"截断位置: {content[pos:pos+50]}...")
else:
    print("\nFile 10 完整输出")

print("\n" + "=" * 60)
print("如果 finish_reason = 'stop'，说明模型主动停止")
print("如果 finish_reason = 'length'，说明达到长度限制")
print("=" * 60)
