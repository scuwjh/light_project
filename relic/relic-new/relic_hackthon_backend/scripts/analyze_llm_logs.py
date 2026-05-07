#!/usr/bin/env python3
"""LLM 调用日志分析工具

用法:
    python scripts/analyze_llm_logs.py [日志文件路径]

示例:
    python scripts/analyze_llm_logs.py logs/llm_calls/llm_calls.jsonl
"""
import json
import sys
from collections import Counter
from pathlib import Path


def analyze_logs(log_file: Path) -> None:
    """分析 LLM 调用日志"""
    if not log_file.exists():
        print(f"错误: 日志文件不存在: {log_file}")
        sys.exit(1)

    # 统计数据
    total_calls = 0
    call_types = Counter()
    gpt_types = Counter()
    errors = []
    total_response_chars = 0
    total_request_tokens = 0
    timestamps = []

    with log_file.open("r", encoding="utf-8") as f:
        for line in f:
            try:
                entry = json.loads(line)
                total_calls += 1

                # 统计调用类型
                call_types[entry["call_type"]] += 1

                # 统计模型类型
                gpt_types[entry["request"]["gpt_type"]] += 1

                # 统计响应长度
                response_content = entry["response"]["content"]
                total_response_chars += len(response_content)

                # 统计请求 token（粗略估计）
                for msg in entry["request"]["messages"]:
                    total_request_tokens += len(msg.get("content", ""))

                # 收集错误
                if entry.get("error"):
                    errors.append({
                        "timestamp": entry["timestamp"],
                        "error": entry["error"],
                        "call_type": entry["call_type"],
                    })

                # 收集时间戳
                timestamps.append(entry["timestamp"])

            except json.JSONDecodeError:
                print("警告: 跳过无效的 JSON 行")
                continue

    # 输出统计结果
    print("=" * 60)
    print("LLM 调用日志分析报告")
    print("=" * 60)
    print("\n📊 总体统计:")
    print(f"  总调用次数: {total_calls}")
    print(f"  成功调用: {total_calls - len(errors)}")
    print(f"  失败调用: {len(errors)}")

    print("\n📞 调用类型分布:")
    for call_type, count in call_types.most_common():
        percentage = (count / total_calls * 100) if total_calls > 0 else 0
        print(f"  {call_type}: {count} ({percentage:.1f}%)")

    print("\n🤖 模型类型分布:")
    for gpt_type, count in gpt_types.most_common():
        percentage = (count / total_calls * 100) if total_calls > 0 else 0
        print(f"  gpt_type={gpt_type}: {count} ({percentage:.1f}%)")

    print("\n📝 响应统计:")
    avg_response_chars = total_response_chars / total_calls if total_calls > 0 else 0
    print(f"  总响应字符数: {total_response_chars:,}")
    print(f"  平均响应长度: {avg_response_chars:.0f} 字符")

    print("\n📥 请求统计:")
    avg_request_tokens = total_request_tokens / total_calls if total_calls > 0 else 0
    print(f"  总请求字符数: {total_request_tokens:,}")
    print(f"  平均请求长度: {avg_request_tokens:.0f} 字符")

    if timestamps:
        print("\n⏰ 时间范围:")
        print(f"  最早调用: {timestamps[0]}")
        print(f"  最晚调用: {timestamps[-1]}")

    if errors:
        print("\n❌ 错误详情 (最近 5 条):")
        for error in errors[-5:]:
            print(f"  [{error['timestamp']}] {error['call_type']}")
            print(f"    错误: {error['error']}")

    print("\n" + "=" * 60)


def main():
    """主函数"""
    if len(sys.argv) > 1:
        log_file = Path(sys.argv[1])
    else:
        log_file = Path("logs/llm_calls/llm_calls.jsonl")

    analyze_logs(log_file)


if __name__ == "__main__":
    main()
