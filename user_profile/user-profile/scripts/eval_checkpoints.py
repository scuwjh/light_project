#!/usr/bin/env python3
"""
并发评估 Qwen 全量微调的所有 checkpoint，
结果保存到 checkpoint_eval.txt 并绘制折线图。
"""
import json
import sys
import time
import subprocess
import argparse
from pathlib import Path
from concurrent.futures import ProcessPoolExecutor, as_completed

PROJECT_ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(PROJECT_ROOT))


def eval_one(ckpt_dir, gpu_id, test_raw, test_label, output_dir):
    """在指定 GPU 上评估单个 checkpoint，返回指标 dict"""
    import os
    import torch
    import json as _json
    from transformers import AutoModelForCausalLM, AutoTokenizer

    os.environ["CUDA_VISIBLE_DEVICES"] = str(gpu_id)
    device = "cuda:0"

    SYSTEM = "你是一个信息提取助手，从对话中提取用户(user)的姓名、性别、生日、年龄"

    tokenizer = AutoTokenizer.from_pretrained(str(ckpt_dir))
    tokenizer.padding_side = "left"
    model = AutoModelForCausalLM.from_pretrained(
        str(ckpt_dir), torch_dtype=torch.bfloat16,
        device_map={"": device}, low_cpu_mem_usage=True
    )
    model.eval()

    # 读取测试数据
    items = []
    with open(test_raw, encoding="utf-8") as f:
        for line in f:
            if line.strip():
                items.append(_json.loads(line))

    # 推理
    batch_size = 4
    results = []
    durations = []
    vram_samples = []

    def build_text(item):
        lines = []
        for m in item.get("msc_dict", []):
            prefix = "user" if m["from_user"] else "advisor"
            lines.append(f"{prefix}:{m['text'].strip()}")
        messages = [
            {"role": "system", "content": SYSTEM},
            {"role": "user", "content": "\n".join(lines)},
        ]
        return tokenizer.apply_chat_template(
            messages, tokenize=False, add_generation_prompt=True, enable_thinking=False
        )

    with open(output_dir / f"{ckpt_dir.name}.jsonl", "w", encoding="utf-8") as fout:
        for i in range(0, len(items), batch_size):
            batch = items[i:i + batch_size]
            texts = [build_text(item) for item in batch]
            t0 = time.time()
            with torch.no_grad():
                inputs = tokenizer(texts, return_tensors="pt", padding=True, truncation=True, max_length=4096).to(device)
                input_len = inputs.input_ids.shape[1]
                out = model.generate(**inputs, max_new_tokens=128, do_sample=False)
                responses = tokenizer.batch_decode(out[:, input_len:], skip_special_tokens=True)
                del inputs, out
                torch.cuda.empty_cache()
            durations.append(time.time() - t0)
            vram_samples.append(torch.cuda.memory_allocated() / 1024**2)

            for item, resp in zip(batch, responses):
                cleaned = resp.strip()
                for prefix in ("```json", "```"):
                    if cleaned.startswith(prefix):
                        cleaned = cleaned[len(prefix):]
                if cleaned.endswith("```"):
                    cleaned = cleaned[:-3]
                try:
                    profile = _json.loads(cleaned.strip())
                except Exception:
                    profile = {"error": "Invalid JSON", "raw_output": resp}
                record = {"order_id": item["order_id"], "msc_dict": item["msc_dict"], "profile": profile}
                fout.write(_json.dumps(record, ensure_ascii=False).replace("\x00", "") + "\n")
                results.append(record)

    del model
    torch.cuda.empty_cache()

    # 计算精度
    def make_key(item):
        msc = item.get("msc_dict", [])
        last = msc[-1]["text"] if msc else ""
        return item["order_id"] + "||" + last

    def normalize_dob(dob):
        if not dob or dob in ("none", "null", "0000-00-00", ""):
            return None
        return str(dob).strip()

    labels = {}
    with open(test_label, encoding="utf-8") as f:
        for line in f:
            if line.strip():
                d = _json.loads(line)
                labels[make_key(d)] = d.get("profile", {})

    dob_correct = dob_total = age_correct = age_total = 0
    for rec in results:
        key = make_key(rec)
        label = labels.get(key)
        if not label:
            continue
        label_user = label.get("user", {})
        pred_profile = rec.get("profile", {})
        pred_user = pred_profile if "name" in pred_profile else pred_profile.get("user", pred_profile)

        if not label_user.get("ambiguous_date", False):
            label_dob = normalize_dob(label_user.get("dob"))
            pred_dob = normalize_dob(pred_user.get("dob") if isinstance(pred_user, dict) else None)
            if label_dob is not None:
                dob_total += 1
                if label_dob == pred_dob:
                    dob_correct += 1

        label_age = label_user.get("age")
        if label_age is not None:
            pred_age = pred_user.get("age") if isinstance(pred_user, dict) else None
            age_total += 1
            try:
                if int(pred_age) == int(label_age):
                    age_correct += 1
            except (TypeError, ValueError):
                pass

    return {
        "checkpoint": ckpt_dir.name,
        "step": int(ckpt_dir.name.split("-")[1]),
        "avg_latency": sum(durations) / len(items),
        "avg_vram_mb": sum(vram_samples) / len(vram_samples) if vram_samples else 0,
        "dob_accuracy": dob_correct / dob_total if dob_total else 0,
        "dob_correct": dob_correct,
        "dob_total": dob_total,
        "age_accuracy": age_correct / age_total if age_total else 0,
        "age_correct": age_correct,
        "age_total": age_total,
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--ckpt-dir", required=True, help="包含所有 checkpoint 的目录")
    parser.add_argument("--test-raw", default="data/dataset/test_set_raw.jsonl")
    parser.add_argument("--test-label", default="data/dataset/test_set.jsonl")
    parser.add_argument("--workers", type=int, default=2, help="并发进程数（建议=GPU数）")
    args = parser.parse_args()

    ckpt_base = Path(args.ckpt_dir)
    checkpoints = sorted(
        [d for d in ckpt_base.iterdir() if d.is_dir() and d.name.startswith("checkpoint-")],
        key=lambda d: int(d.name.split("-")[1])
    )
    print(f"共 {len(checkpoints)} 个 checkpoint，并发数={args.workers}")

    output_dir = ckpt_base
    output_dir.mkdir(parents=True, exist_ok=True)

    # 分配 GPU：轮询分配
    gpu_ids = list(range(args.workers))
    tasks = [(ckpt, gpu_ids[i % len(gpu_ids)]) for i, ckpt in enumerate(checkpoints)]

    all_results = []
    with ProcessPoolExecutor(max_workers=args.workers) as executor:
        futures = {
            executor.submit(eval_one, ckpt, gpu, args.test_raw, args.test_label, output_dir): ckpt.name
            for ckpt, gpu in tasks
        }
        for future in as_completed(futures):
            name = futures[future]
            try:
                result = future.result()
                all_results.append(result)
                print(f"  [{name}] DOB={result['dob_accuracy']:.2%} AGE={result['age_accuracy']:.2%} "
                      f"latency={result['avg_latency']:.3f}s/条 vram={result['avg_vram_mb']:.0f}MB")
            except Exception as e:
                print(f"  [{name}] 失败: {e}")

    all_results.sort(key=lambda x: x["step"])

    # 保存文本结果
    txt_path = ckpt_base / "checkpoint_eval.txt"
    with open(txt_path, "w", encoding="utf-8") as f:
        f.write(f"{'Checkpoint':<20} {'DOB精度':>10} {'AGE精度':>10} {'平均时延(s)':>12} {'均值显存(MB)':>14}\n")
        f.write("-" * 70 + "\n")
        for r in all_results:
            f.write(f"{r['checkpoint']:<20} {r['dob_accuracy']:>10.2%} {r['age_accuracy']:>10.2%} "
                    f"{r['avg_latency']:>12.4f} {r['avg_vram_mb']:>14.1f}\n")
    print(f"\n结果已保存到: {txt_path}")

    # 绘图
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    steps = [r["step"] for r in all_results]
    dob_accs = [r["dob_accuracy"] * 100 for r in all_results]
    age_accs = [r["age_accuracy"] * 100 for r in all_results]
    latencies = [r["avg_latency"] * 1000 for r in all_results]
    vrams = [r["avg_vram_mb"] for r in all_results]

    fig, axes = plt.subplots(2, 2, figsize=(14, 10))
    fig.suptitle("Checkpoint Evaluation", fontsize=14)

    axes[0][0].plot(steps, dob_accs, marker="o", color="steelblue")
    axes[0][0].set_title("DOB Accuracy (%)")
    axes[0][0].set_xlabel("Step")
    axes[0][0].grid(True, alpha=0.3)

    axes[0][1].plot(steps, age_accs, marker="o", color="green")
    axes[0][1].set_title("AGE Accuracy (%)")
    axes[0][1].set_xlabel("Step")
    axes[0][1].grid(True, alpha=0.3)

    axes[1][0].plot(steps, latencies, marker="o", color="orange")
    axes[1][0].set_title("Avg Latency (ms/条)")
    axes[1][0].set_xlabel("Step")
    axes[1][0].grid(True, alpha=0.3)

    axes[1][1].plot(steps, vrams, marker="o", color="purple")
    axes[1][1].set_title("Avg VRAM (MB)")
    axes[1][1].set_xlabel("Step")
    axes[1][1].grid(True, alpha=0.3)

    plt.tight_layout()
    fig_path = ckpt_base / "checkpoint_eval.png"
    plt.savefig(fig_path, dpi=150)
    print(f"折线图已保存到: {fig_path}")


if __name__ == "__main__":
    main()
