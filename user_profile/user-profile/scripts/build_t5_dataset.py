#!/usr/bin/env python3
"""
从 data/dataset/train_set_labeled.jsonl 构建 T5 训练数据集，
保存为 HuggingFace datasets 格式到 data/t5_train_dataset/
"""
import json
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from datasets import Dataset
from src.dataset import build_content_prompt, user_profile_prefix, other_profile_prefix


def val(v):
    """None/空值统一输出为 none"""
    if v is None or str(v).strip().lower() in ("", "none", "null", "0000-00-00"):
        return "none"
    return str(v).strip().lower()


def build_user_target(profile: dict) -> str:
    u = profile.get("user", {})
    return (
        f"<name> {val(u.get('name'))}"
        f"<gender> {val(u.get('gender'))}"
        f"<dob> {val(u.get('dob'))}"
        f"<age> {val(u.get('age'))}"
    )


def build_others_target(profile: dict) -> str:
    others = profile.get("others", [])
    if not others:
        return ""
    parts = []
    for o in others:
        part = (
            f"<item>"
            f"<name> {val(o.get('name'))}"
            f"<gender> {val(o.get('gender'))}"
            f"<dob> {val(o.get('dob'))}"
            f"<age> {val(o.get('age'))}"
            f"<relation> {val(o.get('relation'))}"
        )
        parts.append(part)
    return "".join(parts)


def main():
    input_path = PROJECT_ROOT / "data" / "dataset" / "train_set_labeled.jsonl"
    output_path = PROJECT_ROOT / "data" / "t5_train_dataset"

    samples = []
    skipped = 0

    with open(input_path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            item = json.loads(line)
            msc = item.get("msc_dict", [])
            profile = item.get("profile", {})

            # build_content_prompt 需要 msg 字段，msc_dict 用的是 text
            msgs = [{"from_user": m["from_user"], "msg": m["text"]} for m in msc]
            content = build_content_prompt(msgs)

            if not content.strip():
                skipped += 1
                continue

            # 样本1：user 信息提取
            samples.append({
                "input": user_profile_prefix + content,
                "target": build_user_target(profile),
            })

            # 样本2：others 信息提取
            samples.append({
                "input": other_profile_prefix + content,
                "target": build_others_target(profile),
            })

    print(f"原始记录: {len(samples) // 2 + skipped}")
    print(f"跳过(空内容): {skipped}")
    print(f"生成样本数: {len(samples)}")

    ds = Dataset.from_list(samples)
    ds.save_to_disk(str(output_path))
    print(f"已保存到: {output_path}")

    # 打印几条样例
    for i in range(min(4, len(samples))):
        s = samples[i]
        print(f"\n--- 样本 {i} ---")
        print(f"input:  {s['input'][:120]}")
        print(f"target: {s['target']}")


if __name__ == "__main__":
    main()
