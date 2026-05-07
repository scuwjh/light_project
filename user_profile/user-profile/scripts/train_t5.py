#!/usr/bin/env python3
"""
用 HuggingFace Trainer 微调 T5，训练数据来自 data/dataset_more/train_set/pd_2000/
固定 lr=1e-4，对 epoch=2,3,5 分别训练，通过 swanlab 对比实验结果。

用法:
  python scripts/train_t5.py                    # 默认 t5-small
  python scripts/train_t5.py --model t5-base    # 使用 t5-base
"""
import sys
import argparse
from pathlib import Path

import swanlab
from transformers import TrainerCallback

PROJECT_ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from datasets import load_from_disk
from transformers import (
    AutoTokenizer,
    AutoModelForSeq2SeqLM,
    DataCollatorForSeq2Seq,
    Seq2SeqTrainer,
    Seq2SeqTrainingArguments,
)

DATASET_PATH = str(PROJECT_ROOT / "data" / "dataset_more" / "train_set" / "pd_2000")

MAX_INPUT_LEN  = 512
MAX_TARGET_LEN = 128
BATCH_SIZE     = 16
LR             = 1e-4

EPOCH_LIST = [1, 4, 5]


def parse_args():
    parser = argparse.ArgumentParser()
    parser.add_argument("--model", type=str, default="t5-small",
                        help="模型名称，对应 models/ 下的目录（默认 t5-small）")
    return parser.parse_args()


def preprocess(examples, tokenizer):
    model_inputs = tokenizer(
        examples["input"],
        max_length=MAX_INPUT_LEN,
        truncation=True,
        padding=False,
    )
    labels = tokenizer(
        text_target=examples["target"],
        max_length=MAX_TARGET_LEN,
        truncation=True,
        padding=False,
    )
    model_inputs["labels"] = labels["input_ids"]
    return model_inputs


class SwanLabCallback(TrainerCallback):
    def on_log(self, args, state, control, logs=None, **kwargs):
        if logs:
            swanlab.log({k: v for k, v in logs.items() if isinstance(v, (int, float))},
                        step=state.global_step)


def train_one(epochs, base_model, ds, tokenizer, size_k, model_name):
    lr_tag = f"{LR:.0e}".replace("-0", "-")
    output_dir = str(PROJECT_ROOT / "models" / f"profile.{model_name}.full.{size_k}k.lr{lr_tag}.ep{epochs}")

    print(f"\n{'='*60}")
    print(f"epochs: {epochs}  输出: {output_dir}")

    swanlab.init(
        project="user_profile_t5",
        workspace="2021223045197",
        experiment_name=f"t5-{model_name}-lr{lr_tag}-ep{epochs}",
        config={
            "model": model_name,
            "learning_rate": LR,
            "epochs": epochs,
            "batch_size": BATCH_SIZE,
            "train_samples": len(ds),
            "max_input_len": MAX_INPUT_LEN,
            "max_target_len": MAX_TARGET_LEN,
        },
    )

    model = AutoModelForSeq2SeqLM.from_pretrained(base_model)
    model.resize_token_embeddings(len(tokenizer))

    collator = DataCollatorForSeq2Seq(tokenizer, model=model, padding=True)

    training_args = Seq2SeqTrainingArguments(
        output_dir=output_dir,
        num_train_epochs=epochs,
        per_device_train_batch_size=BATCH_SIZE,
        learning_rate=LR,
        warmup_steps=500,
        weight_decay=0.01,
        logging_steps=200,
        save_steps=1000,
        save_total_limit=3,
        predict_with_generate=False,
        fp16=True,
        dataloader_num_workers=4,
        report_to="none",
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

    raw_ds = load_from_disk(DATASET_PATH)
    size_k = round(len(raw_ds) / 1000)

    print(f"base model : {base_model}")
    print(f"dataset    : {DATASET_PATH}")
    print(f"样本总数   : {len(raw_ds)}")

    tokenizer = AutoTokenizer.from_pretrained(base_model)
    special_tokens = ["<name>", "<gender>", "<dob>", "<age>", "<item>", "<relation>"]
    tokenizer.add_special_tokens({"additional_special_tokens": special_tokens})

    ds = raw_ds.map(
        lambda ex: preprocess(ex, tokenizer),
        batched=True,
        remove_columns=["input", "target"],
        desc="tokenizing",
    )

    for epochs in EPOCH_LIST:
        train_one(epochs, base_model, ds, tokenizer, size_k, args.model)

    print("\n全部训练完成！")


if __name__ == "__main__":
    main()

