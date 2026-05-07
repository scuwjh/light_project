#!/usr/bin/env python3
"""
对 data/dataset_more/train_set/ 下的多个 jsonl 文件分别微调 T5，
使用 swanlab 跟踪实验。

用法:
  python scripts/train_t5_more.py
  python scripts/train_t5_more.py --model t5-small --epochs 3
"""
import json
import sys
import argparse
from pathlib import Path

import swanlab
from datasets import Dataset, load_from_disk
from transformers import (
    AutoTokenizer,
    AutoModelForSeq2SeqLM,
    DataCollatorForSeq2Seq,
    Seq2SeqTrainer,
    Seq2SeqTrainingArguments,
    TrainerCallback,
)

PROJECT_ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from src.dataset import build_content_prompt, user_profile_prefix, other_profile_prefix

MAX_INPUT_LEN  = 512
MAX_TARGET_LEN = 128
BATCH_SIZE     = 16
EPOCHS         = 5
LR             = 1e-4

TRAIN_FILES = [
    ("300",  PROJECT_ROOT / "data/dataset_more/train_set/pd_300"),
    ("500",  PROJECT_ROOT / "data/dataset_more/train_set/pd_500"),
    ("1000", PROJECT_ROOT / "data/dataset_more/train_set/pd_1000"),
    ("2000", PROJECT_ROOT / "data/dataset_more/train_set/pd_2000"),
]


def parse_args():
    parser = argparse.ArgumentParser()
    parser.add_argument("--model", type=str, default="t5-small")
    parser.add_argument("--epochs", type=int, default=EPOCHS)
    parser.add_argument("--batch-size", type=int, default=BATCH_SIZE)
    parser.add_argument("--lr", type=float, default=LR)
    return parser.parse_args()


def val(v):
    if v is None or str(v).strip().lower() in ("", "none", "null", "0000-00-00"):
        return "none"
    return str(v).strip().lower()


def build_user_target(profile):
    u = profile.get("user", {})
    return (
        f"<name> {val(u.get('name'))}"
        f"<gender> {val(u.get('gender'))}"
        f"<dob> {val(u.get('dob'))}"
        f"<age> {val(u.get('age'))}"
    )


def build_others_target(profile):
    others = profile.get("others", [])
    if not others:
        return ""
    parts = []
    for o in others:
        parts.append(
            f"<item>"
            f"<name> {val(o.get('name'))}"
            f"<gender> {val(o.get('gender'))}"
            f"<dob> {val(o.get('dob'))}"
            f"<age> {val(o.get('age'))}"
            f"<relation> {val(o.get('relation'))}"
        )
    return "".join(parts)


def load_jsonl_as_dataset(jsonl_path: Path) -> Dataset:
    samples = []
    with open(jsonl_path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            item = json.loads(line)
            msc = item.get("msc_dict", [])
            profile = item.get("profile", {})
            msgs = [{"from_user": m["from_user"], "msg": m["text"]} for m in msc]
            content = build_content_prompt(msgs)
            if not content.strip():
                continue
            samples.append({"input": user_profile_prefix + content,
                             "target": build_user_target(profile)})
            samples.append({"input": other_profile_prefix + content,
                             "target": build_others_target(profile)})
    return Dataset.from_list(samples)


def preprocess(examples, tokenizer):
    model_inputs = tokenizer(
        examples["input"], max_length=MAX_INPUT_LEN, truncation=True, padding=False
    )
    labels = tokenizer(
        text_target=examples["target"], max_length=MAX_TARGET_LEN, truncation=True, padding=False
    )
    model_inputs["labels"] = labels["input_ids"]
    return model_inputs


class SwanLabCallback(TrainerCallback):
    """将 Trainer 的日志转发到 swanlab"""
    def on_log(self, args, state, control, logs=None, **kwargs):
        if logs:
            swanlab.log({k: v for k, v in logs.items() if isinstance(v, (int, float))},
                        step=state.global_step)


def train_one(tag: str, dataset_path: Path, base_model: str, tokenizer, args):
    raw_ds = load_from_disk(str(dataset_path))
    size_k = round(len(raw_ds) / 1000)
    lr_tag = f"{args.lr:.0e}".replace("-0", "-")
    output_dir = str(PROJECT_ROOT / "models" / f"profile.{args.model}.full.{size_k}k.lr{lr_tag}.adaf")
    print(f"\n{'='*60}")
    print(f"训练: data_tag={tag}  数据: {dataset_path}")
    print(f"输出: {output_dir}")

    swanlab.init(
        project="user_profile_t5",
        workspace="2021223045197",
        experiment_name=f"t5-{args.model}-{size_k}k-lr{lr_tag}",
        config={
            "model": args.model,
            "data_tag": tag,
            "train_samples": len(raw_ds),
            "epochs": args.epochs,
            "batch_size": args.batch_size,
            "learning_rate": args.lr,
            "max_input_len": MAX_INPUT_LEN,
            "max_target_len": MAX_TARGET_LEN,
        },
    )

    model = AutoModelForSeq2SeqLM.from_pretrained(base_model)
    model.resize_token_embeddings(len(tokenizer))

    print(f"样本数: {len(raw_ds)}")

    ds = raw_ds.map(
        lambda ex: preprocess(ex, tokenizer),
        batched=True,
        remove_columns=["input", "target"],
        desc="tokenizing",
    )

    collator = DataCollatorForSeq2Seq(tokenizer, model=model, padding=True)

    training_args = Seq2SeqTrainingArguments(
        output_dir=output_dir,
        num_train_epochs=args.epochs,
        per_device_train_batch_size=args.batch_size,
        learning_rate=args.lr,
        warmup_steps=500,
        weight_decay=0.01,
        logging_steps=200,
        save_steps=0.1,
        save_total_limit=10,
        predict_with_generate=False,
        fp16=True,
        dataloader_num_workers=4,
        report_to="none",
    #    optim="adamw_torch"
        optim="adafactor"
    )

    trainer = Seq2SeqTrainer(
        model=model, 
        args=training_args,
        train_dataset=ds,
        data_collator=collator,
        tokenizer=tokenizer,
        callbacks=[SwanLabCallback()],
    )

    trainer.train()
    trainer.save_model(output_dir)
    tokenizer.save_pretrained(output_dir)

    swanlab.finish()
    print(f"完成，模型已保存到: {output_dir}")


def main():
    args = parse_args()
    base_model = str(PROJECT_ROOT / "models" / "demo" / args.model)

    tokenizer = AutoTokenizer.from_pretrained(base_model)
    special_tokens = ["<name>", "<gender>", "<dob>", "<age>", "<item>", "<relation>"]
    tokenizer.add_special_tokens({"additional_special_tokens": special_tokens})

    for tag, dataset_path in TRAIN_FILES:
        train_one(tag, dataset_path, base_model, tokenizer, args)

    print("\n全部训练完成！")


if __name__ == "__main__":
    main()
