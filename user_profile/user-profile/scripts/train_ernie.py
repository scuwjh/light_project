#!/usr/bin/env python3
"""
用 HuggingFace Trainer 微调 ERNIE-4.5-0.3B（全量微调）
与 train_t5.py 类似，但用于 Causal LM
"""
import sys
from pathlib import Path

import swanlab
import torch
from transformers import TrainerCallback

PROJECT_ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from datasets import load_dataset
from transformers import (
    AutoTokenizer,
    AutoModelForCausalLM,
    Trainer,
    TrainingArguments,
)

MODEL_PATH = str(PROJECT_ROOT / "models" / "ERNIE-4.5-0.3B-PT")
DATASET_PATH = str(PROJECT_ROOT / "data" / "qwen_train_dataset" / "train_set_erine.jsonl")
OUTPUT_DIR = str(PROJECT_ROOT / "reports" / "output_ernie45_user_full_v1")

MAX_LENGTH = 2048
BATCH_SIZE = 4
EPOCHS = 2
LR = 1e-4
GRAD_ACCUM = 4


class SwanLabCallback(TrainerCallback):
    def on_log(self, args, state, control, logs=None, **kwargs):
        if logs:
            swanlab.log({k: v for k, v in logs.items() if isinstance(v, (int, float))},
                        step=state.global_step)


def main():
    print(f"model   : {MODEL_PATH}")
    print(f"dataset : {DATASET_PATH}")
    print(f"output  : {OUTPUT_DIR}")

    swanlab.init(
        project="user_profile_sft",
        workspace="2021223045197",
        experiment_name="ernie45-user-full-v1",
        config={
            "model": "ERNIE-4.5-0.3B-PT",
            "dataset": DATASET_PATH,
            "epochs": EPOCHS,
            "batch_size": BATCH_SIZE,
            "grad_accum": GRAD_ACCUM,
            "learning_rate": LR,
            "max_length": MAX_LENGTH,
        },
    )

    tokenizer = AutoTokenizer.from_pretrained(MODEL_PATH, trust_remote_code=True)
    # padding_side=left 仅用于推理，训练时 collator 手动 right padding，不受此影响

    model = AutoModelForCausalLM.from_pretrained(
        MODEL_PATH,
        torch_dtype="bfloat16",
        device_map="auto",
        trust_remote_code=True,
    )

    # Load dataset from JSONL
    ds = load_dataset("json", data_files=DATASET_PATH, split="train")
    print(f"样本总数: {len(ds)}")
    print(f"样例: {ds[0]}")

    # Tokenize - apply chat template，只对 assistant 部分计算 loss
    def preprocess(example):
        messages = example["messages"]

        # prompt 部分（system + user），用于确定 assistant 起始位置
        prompt_text = tokenizer.apply_chat_template(
            messages[:-1],
            tokenize=False,
            add_generation_prompt=True,
        )
        full_text = tokenizer.apply_chat_template(
            messages,
            tokenize=False,
            add_generation_prompt=False,
        )

        # 先不截断，获取完整长度
        full_ids   = tokenizer(full_text,   truncation=False, padding=False)["input_ids"]
        prompt_ids = tokenizer(prompt_text, truncation=False, padding=False)["input_ids"]

        # 若超长，从 prompt 末尾截断，保留 assistant 部分完整
        if len(full_ids) > MAX_LENGTH:
            assistant_ids = full_ids[len(prompt_ids):]
            keep_prompt = MAX_LENGTH - len(assistant_ids)
            if keep_prompt <= 0:
                # assistant 本身就超长，直接截断整体
                full_ids   = full_ids[:MAX_LENGTH]
                prompt_ids = full_ids  # 全部 mask
            else:
                prompt_ids = prompt_ids[:keep_prompt]
                full_ids   = prompt_ids + assistant_ids

        # prompt 部分 label 置为 -100，只对 assistant 回复计算 loss
        labels = [-100] * len(prompt_ids) + full_ids[len(prompt_ids):]

        return {"input_ids": full_ids, "labels": labels}

    ds = ds.map(
        preprocess,
        remove_columns=ds.column_names,
        desc="tokenizing",
    )

    print(f"Tokenized, input_ids length: {len(ds[0]['input_ids'])}")

    def collator(features):
        pad_id = tokenizer.pad_token_id
        input_ids = [torch.tensor(f["input_ids"]) for f in features]
        labels    = [torch.tensor(f["labels"])    for f in features]
        input_ids = torch.nn.utils.rnn.pad_sequence(input_ids, batch_first=True, padding_value=pad_id)
        labels    = torch.nn.utils.rnn.pad_sequence(labels,    batch_first=True, padding_value=-100)
        attention_mask = (input_ids != pad_id).long()
        return {"input_ids": input_ids, "labels": labels, "attention_mask": attention_mask}

    training_args = TrainingArguments(
        output_dir=OUTPUT_DIR,
        num_train_epochs=EPOCHS,
        per_device_train_batch_size=BATCH_SIZE,
        gradient_accumulation_steps=GRAD_ACCUM,
        learning_rate=LR,
        warmup_ratio=0.03,
        weight_decay=0.01,
        logging_steps=10,
        save_steps=100,
        save_total_limit=3,
        bf16=True,
        dataloader_num_workers=4,
        report_to="none",
        overwrite_output_dir=True,
    )

    trainer = Trainer(
        model=model,
        args=training_args,
        train_dataset=ds,
        data_collator=collator,
        tokenizer=tokenizer,
        callbacks=[SwanLabCallback()],
    )

    trainer.train()
    trainer.save_model(OUTPUT_DIR)
    tokenizer.save_pretrained(OUTPUT_DIR)
    swanlab.finish()
    print(f"\n训练完成，模型已保存到: {OUTPUT_DIR}")


if __name__ == "__main__":
    main()
