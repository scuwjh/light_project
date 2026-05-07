"""对比不同批次大小的输出，验证截断原因"""

import json
from pathlib import Path
from langchain_openai import ChatOpenAI
from dotenv import load_dotenv

load_dotenv()

batch_file = Path("/data/wangjiahao/wjh_project/auto_eval_agent/test_results/batch_v1.6.5_exp.txt")
batch_content = batch_file.read_text(encoding="utf-8")
blocks = batch_content.strip().split("\n==============================\n")

from prompts import rush_order
prompt_template = rush_order.prompt

model = ChatOpenAI(model="deepseek-chat", temperature=1)

def count_reports(content):
    """统计完整报告数量"""
    # 查找 "Report for File X:"
    import re
    matches = re.findall(r"# Report for File (\d+):", content)
    return len(matches)

def test_batch(batch_size):
    """测试指定批次大小"""
    batch_text = "\n==============================\n".join(blocks[:batch_size])
    full_prompt = prompt_template.format(test_result=batch_text)

    response = model.invoke(full_prompt)
    content = response.content if hasattr(response, 'content') else str(response)

    # 获取 finish_reason
    finish_reason = None
    if hasattr(response, 'response_metadata'):
        finish_reason = response.response_metadata.get('finish_reason')

    reports = count_reports(content)

    return {
        'batch_size': batch_size,
        'output_length': len(content),
        'reports_count': reports,
        'finish_reason': finish_reason,
        'is_truncated': reports < batch_size
    }

print("=" * 70)
print("批次大小对比测试")
print("=" * 70)
print(f"{'批次大小':<10} {'输出长度':<15} {'报告数量':<12} {'是否截断':<12} {'finish_reason'}")
print("-" * 70)

# 测试不同批次大小
test_sizes = [3, 5, 10, 15, 20, 30]

for size in test_sizes:
    try:
        result = test_batch(size)
        truncated = "⚠️ 是" if result['is_truncated'] else "✅ 否"
        print(f"{result['batch_size']:<10} {result['output_length']:<15} {result['reports_count']:<12} {truncated:<12} {result['finish_reason']}")
    except Exception as e:
        print(f"{size:<10} 错误: {e}")

print("-" * 70)
print("\n分析:")
print("  - 如果大批次截断但小批次不截断 → 模型主动停止")
print("  - 如果 finish_reason='length' → API 长度限制")
print("  - 如果 finish_reason='stop' → 模型主动停止")
