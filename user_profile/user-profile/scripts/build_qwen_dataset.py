#!/usr/bin/env python3
"""
将 data/dataset/train_set_labeled.jsonl 转换为 Qwen 微调格式，
生成两个文件到 data/qwen_train_dataset/：
  - train_set_user_v1.jsonl   : 提取 user 信息
  - train_set_others_v1.jsonl : 提取 others 信息
"""
import json
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).parent.parent
INPUT_PATH = PROJECT_ROOT / "data" / "dataset" / "train_set_labeled.jsonl"
OUTPUT_DIR = PROJECT_ROOT / "data" / "qwen_train_dataset"

SYSTEM_USER = "你是一个信息提取助手，从对话中提取用户(user)的姓名、性别、生日、年龄"
SYSTEM_OTHERS = "你是一个信息提取助手，从对话中提取对话中相关人物(others)的姓名、性别、生日、年龄、与用户的关系"


def build_conversation(msc):
    """将 msc_dict 拼成对话文本，不含时间戳"""
    lines = []
    for m in msc:
        prefix = "user" if m["from_user"] else "advisor"
        lines.append(f"{prefix}:{m['text'].strip()}")
    return "\n".join(lines)


def filter_user(profile_user: dict) -> dict:
    """只保留 user 的核心字段"""
    return {
        "name": profile_user.get("name"),
        "gender": profile_user.get("gender"),
        "dob": profile_user.get("dob"),
        "age": profile_user.get("age"),
    }


def filter_other(o: dict) -> dict:
    """只保留 other 的核心字段"""
    return {
        "name": o.get("name"),
        "gender": o.get("gender"),
        "dob": o.get("dob"),
        "age": o.get("age"),
        "relation": o.get("relation"),
    }


def main():
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    user_samples = []
    others_samples = []
    skipped = 0

    with open(INPUT_PATH, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            item = json.loads(line)
            msc = item.get("msc_dict", [])
            profile = item.get("profile", {})

            conversation = build_conversation(msc)
            if not conversation.strip():
                skipped += 1
                continue

            # train_set_user_v1: 提取 user
            user_target = filter_user(profile.get("user", {}))
            user_samples.append({"messages": [
                {"role": "system", "content": SYSTEM_USER},
                {"role": "user", "content": conversation},
                {"role": "assistant", "content": json.dumps(user_target, ensure_ascii=False)},
            ]})

            # train_set_others_v1: 提取 others
            others_target = [filter_other(o) for o in profile.get("others", [])]
            others_samples.append({"messages": [
                {"role": "system", "content": SYSTEM_OTHERS},
                {"role": "user", "content": conversation},
                {"role": "assistant", "content": json.dumps(others_target, ensure_ascii=False)},
            ]})

    user_path = OUTPUT_DIR / "train_set_user_v1.jsonl"
    others_path = OUTPUT_DIR / "train_set_others_v1.jsonl"

    with open(user_path, "w", encoding="utf-8") as f:
        for s in user_samples:
            f.write(json.dumps(s, ensure_ascii=False) + "\n")

    with open(others_path, "w", encoding="utf-8") as f:
        for s in others_samples:
            f.write(json.dumps(s, ensure_ascii=False) + "\n")

    print(f"原始记录: {len(user_samples) + skipped}")
    print(f"跳过(空内容): {skipped}")
    print(f"生成样本数: {len(user_samples)}")
    print(f"user  -> {user_path}")
    print(f"others -> {others_path}")

    # 打印样例
    print("\n--- user 样例 ---")
    for m in user_samples[0]["messages"]:
        print(f"[{m['role']}] {m['content'][:100]}")
    print("\n--- others 样例 ---")
    for m in others_samples[0]["messages"]:
        print(f"[{m['role']}] {m['content'][:100]}")


if __name__ == "__main__":
    main()
