#!/usr/bin/env python3
"""
使用 T5 模型识别用户画像信息

输入: 通过命令行参数指定
输出: 输入文件名的 .jsonl 后缀替换为 _t5_result.jsonl
"""
import argparse
import json
import os
import sys
import time
from tqdm import tqdm

# 添加项目根目录到路径
SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.dirname(SCRIPT_DIR)
sys.path.insert(0, PROJECT_ROOT)

from src.t5_user_profile import T5UserProfile, Message


def convert_msc_dict_to_messages(msc_dict):
    """将 msc_dict 转换为字典列表（T5 模型需要的格式）"""
    messages = []
    for msg in msc_dict:
        messages.append({
            'from_user': msg['from_user'],
            'msg': msg['text']
        })
    return messages


def main():
    parser = argparse.ArgumentParser(description='使用 T5 模型识别用户画像信息')
    parser.add_argument('--input', '-i', required=True, help='输入文件路径')
    parser.add_argument('--model', '-m', default=None, help='T5 模型路径 (默认: models/ct2.t5s-struct-grad_30k)')
    args = parser.parse_args()

    input_path = args.input

    # 生成输出文件名：将 .jsonl 后缀替换为 _t5_result.jsonl
    input_dir = os.path.dirname(input_path)
    input_filename = os.path.basename(input_path)

    if input_filename.endswith('.jsonl'):
        base_filename = input_filename[:-6]  # 去掉 .jsonl
    else:
        base_filename = input_filename

    output_filename = base_filename + '_t5_result.jsonl'
    output_path = os.path.join(input_dir, output_filename)

    print(f"输入文件: {input_path}")
    print(f"输出文件: {output_path}")

    # T5 模型路径
    if args.model:
        model_path = args.model
    else:
        model_path = os.path.join(PROJECT_ROOT, "models", "ct2.t5s-struct-grad_30k")

    # 检查模型路径
    if not os.path.exists(model_path):
        print(f"错误: T5 模型路径不存在: {model_path}")
        print("请确保模型已下载到正确位置")
        return

    print(f"加载 T5 模型: {model_path}")
    try:
        t5_model = T5UserProfile(model_path, device="cuda:0")
    except Exception as e:
        print(f"加载模型失败: {e}")
        return

    # 读取输入数据
    print(f"读取数据: {input_path}")
    data = []
    with open(input_path, 'r', encoding='utf-8') as f:
        for line in f:
            data.append(json.loads(line))

    print(f"总数据量: {len(data)}")

    # 处理数据
    results = []
    error_count = 0
    durations = []

    with open(output_path, 'w', encoding='utf-8') as f:
        for item in tqdm(data, desc="识别用户画像"):
            try:
                # 转换消息格式
                messages = convert_msc_dict_to_messages(item['msc_dict'])
                first_ts = item['msc_dict'][0].get('ts_ms') if item['msc_dict'] else None

                # 调用 T5 模型
                t_start = time.time()
                user_profile, others_profile = t5_model.struct(messages, reference_ts_ms=first_ts)
                duration = time.time() - t_start
                durations.append(duration)

                # 构建结果
                result = {
                    "msc_dict": item['msc_dict'],
                    "order_id": item['order_id'],
                    "profile": {
                        "user": {
                            "name": user_profile.name,
                            "dob": user_profile.dob,
                            "age": user_profile.age,
                            "gender": user_profile.gender
                        },
                        "others": [
                            {
                                "name": other.name,
                                "dob": other.dob,
                                "age": other.age,
                                "gender": other.gender,
                                "relation": other.relation
                            }
                            for other in others_profile
                        ]
                    }
                }

                # 实时写入文件
                f.write(json.dumps(result, ensure_ascii=False) + '\n')
                f.flush()

                results.append(result)

            except Exception as e:
                print(f"\n处理失败 {item['order_id']}: {e}")
                error_count += 1
                continue

    print(f"\n=== 处理完成 ===")
    print(f"成功: {len(results)} 条")
    print(f"失败: {error_count} 条")
    if durations:
        print(f"平均响应时长: {sum(durations)/len(durations):.4f}s")
        print(f"总耗时: {sum(durations):.4f}s")
    print(f"输出文件: {output_path}")


if __name__ == "__main__":
    main()
