#!/usr/bin/env python3
"""
对四个 T5 学习率模型依次进行 ct2 转换（若不存在）、评估，并将结果上传到 SwanLab。

用法:
  python scripts/eval_and_upload_swanlab.py
  python scripts/eval_and_upload_swanlab.py --skip-convert   # 跳过 ct2 转换
"""
import sys
import json
import time
import argparse
import subprocess
from pathlib import Path

import swanlab
import torch

PROJECT_ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

MODELS = [
    "profile.t5-small.full.26k.lr5e-4",
    "profile.t5-small.full.26k.lr1e-4",
    "profile.t5-small.full.26k.lr5e-5",
    "profile.t5-small.full.26k.lr1e-5",
]

DATA_DIR   = PROJECT_ROOT / "data" / "dataset"
TEST_RAW   = DATA_DIR / "test_set_raw.jsonl"
TEST_LABEL = DATA_DIR / "test_set.jsonl"


def convert_to_ct2(model_dir: Path, ct2_dir: Path):
    print(f"[ct2] 转换 {model_dir.name} -> {ct2_dir.name} ...")
    cmd = [
        "ct2-transformers-converter",
        "--model", str(model_dir),
        "--output_dir", str(ct2_dir),
        "--quantization", "int8",
        "--force",
    ]
    subprocess.run(cmd, check=True)
    # 复制 tokenizer 文件
    for fname in ["tokenizer.json", "tokenizer_config.json",
                  "special_tokens_map.json", "spiece.model", "added_tokens.json"]:
        src = model_dir / fname
        if src.exists():
            import shutil
            shutil.copy2(src, ct2_dir / fname)
    print(f"[ct2] 完成: {ct2_dir}")


def evaluate(ct2_dir: Path):
    from src.t5_user_profile import T5UserProfile

    t5 = T5UserProfile(str(ct2_dir), device="cuda:0")

    with open(TEST_RAW, encoding="utf-8") as f:
        items = [json.loads(l) for l in f if l.strip()]

    # 构建 label 索引
    labels = {}
    with open(TEST_LABEL, encoding="utf-8") as f:
        for line in f:
            if not line.strip():
                continue
            item = json.loads(line)
            msc = item.get("msc_dict", [])
            last_msg = msc[-1]["text"] if msc else ""
            key = item["order_id"] + "||" + last_msg
            labels[key] = item.get("profile", {})

    if torch.cuda.is_available():
        torch.cuda.reset_peak_memory_stats()

    dob_correct = dob_total = 0
    age_correct = age_total = 0
    durations = []

    for item in items:
        msgs = [{"from_user": m["from_user"], "msg": m["text"]} for m in item["msc_dict"]]
        first_ts = item["msc_dict"][0].get("ts_ms") if item["msc_dict"] else None

        t0 = time.time()
        user_profile, _ = t5.struct(msgs, reference_ts_ms=first_ts)
        durations.append(time.time() - t0)

        msc = item.get("msc_dict", [])
        last_msg = msc[-1]["text"] if msc else ""
        key = item["order_id"] + "||" + last_msg
        label = labels.get(key)
        if not label:
            continue

        label_user = label.get("user", {})

        # dob
        if not label_user.get("ambiguous_date", False):
            label_dob = label_user.get("dob")
            if label_dob and label_dob not in ("none", "null", "0000-00-00", ""):
                dob_total += 1
                pred_dob = user_profile.dob or ""
                if str(label_dob).strip() == str(pred_dob).strip():
                    dob_correct += 1

        # age
        label_age = label_user.get("age")
        if label_age is not None:
            age_total += 1
            try:
                if int(user_profile.age) == int(label_age):
                    age_correct += 1
            except (TypeError, ValueError):
                pass

    total = len(items)
    avg_latency_ms = sum(durations) / total * 1000
    peak_vram_mb = torch.cuda.max_memory_allocated() / 1024 ** 2 if torch.cuda.is_available() else 0

    return {
        "dob_accuracy":   dob_correct / dob_total * 100 if dob_total else 0.0,
        "dob_correct":    dob_correct,
        "dob_total":      dob_total,
        "age_accuracy":   age_correct / age_total * 100 if age_total else 0.0,
        "age_correct":    age_correct,
        "age_total":      age_total,
        "avg_latency_ms": avg_latency_ms,
        "peak_vram_mb":   peak_vram_mb,
        "test_samples":   total,
    }


def parse_args():
    parser = argparse.ArgumentParser()
    parser.add_argument("--skip-convert", action="store_true", help="跳过 ct2 转换步骤")
    return parser.parse_args()


def main():
    args = parse_args()

    for model_name in MODELS:
        model_dir = PROJECT_ROOT / "models" / model_name
        ct2_dir   = PROJECT_ROOT / "models" / f"{model_name}.ct2"

        if not model_dir.exists():
            print(f"[跳过] 模型不存在: {model_dir}")
            continue

        print(f"\n{'='*60}")
        print(f"模型: {model_name}")

        # ct2 转换
        if not args.skip_convert:
            convert_to_ct2(model_dir, ct2_dir)
        else:
            if not ct2_dir.exists():
                print(f"[跳过] ct2 模型不存在且 --skip-convert 已设置: {ct2_dir}")
                continue
            print(f"[ct2] 使用已有: {ct2_dir.name}")

        # 评估
        print(f"[eval] 开始评估 {ct2_dir.name} ...")
        metrics = evaluate(ct2_dir)
        print(f"[eval] DOB={metrics['dob_accuracy']:.2f}%  AGE={metrics['age_accuracy']:.2f}%  "
              f"latency={metrics['avg_latency_ms']:.1f}ms/条")

        # 解析学习率
        lr_str = model_name.split(".lr")[-1]  # e.g. "1e-4"
        lr_val = float(lr_str)

        # 上传 SwanLab
        swanlab.init(
            project="user_profile_t5",
            workspace="2021223045197",
            experiment_name=f"{model_name}.ct2",
            config={
                "model":        model_name,
                "learning_rate": lr_val,
                "quantization": "int8",
                "test_samples": metrics["test_samples"],
            },
        )
        swanlab.log({
            "dob_accuracy":   metrics["dob_accuracy"],
            "dob_correct":    metrics["dob_correct"],
            "dob_total":      metrics["dob_total"],
            "age_accuracy":   metrics["age_accuracy"],
            "age_correct":    metrics["age_correct"],
            "age_total":      metrics["age_total"],
            "avg_latency_ms": metrics["avg_latency_ms"],
            "peak_vram_mb":   metrics["peak_vram_mb"],
        })
        swanlab.finish()
        print(f"[swanlab] 已上传: {model_name}.ct2")

    print("\n全部完成！")


if __name__ == "__main__":
    main()
