#!/bin/bash
# ====================================================
# Qwen3-0.6B 微调脚本 (使用 ms-swift)
# 任务：用户画像信息识别（从对话历史中提取结构化JSON）
# ====================================================

# 设置 CUDA 设备（如果有多个 GPU，可以修改为 "0,1,2,3"）
export CUDA_VISIBLE_DEVICES=0

# CUDA 内存优化
export PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True

# ---------- 路径配置 ----------
SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
PROJECT_ROOT="$(dirname "$SCRIPT_DIR")"

MODEL_NAME="${PROJECT_ROOT}/models/Qwen/Qwen3-0.6B"
TRAIN_DATA="${PROJECT_ROOT}/data/qwen_train_dataset/train_set_user_v1.jsonl"
OUTPUT_DIR="${PROJECT_ROOT}/reports/output_qwen3_user_full_v1"

# ---------- 训练超参数 ----------
TRAIN_TYPE="full"               # 全量微调

NUM_EPOCHS=3                    # 训练轮数
BATCH_SIZE=4                    # 每设备批次大小
GRAD_ACCUM=4                    # 梯度累积步数（有效 batch=16）
LEARNING_RATE=1e-4               # 学习率
SAVE_STEPS=100                   # 每多少步保存一次检查点
LOGGING_STEPS=10                 # 日志输出频率
MAX_LENGTH=2048                  # 最大序列长度

TORCH_DTYPE="bfloat16"

# ---------- 开始训练 ----------
echo "开始微调 Qwen3-0.6B ..."
echo "训练数据: ${TRAIN_DATA}"
echo "输出目录: ${OUTPUT_DIR}"

swift sft \
    --model ${MODEL_NAME} \
    --train_type ${TRAIN_TYPE} \
    --dataset ${TRAIN_DATA} \
    --torch_dtype ${TORCH_DTYPE} \
    --num_train_epochs ${NUM_EPOCHS} \
    --per_device_train_batch_size ${BATCH_SIZE} \
    --gradient_accumulation_steps ${GRAD_ACCUM} \
    --learning_rate ${LEARNING_RATE} \
    --save_steps ${SAVE_STEPS} \
    --logging_steps ${LOGGING_STEPS} \
    --max_length ${MAX_LENGTH} \
    --output_dir ${OUTPUT_DIR} \
    --report_to none \
    --overwrite_output_dir

# 如果希望将输出同时保存到日志文件，可以改为：
# nohup swift sft ... > train.log 2>&1 &

# ---------- 可选：训练完成后推理示例 ----------
# 使用最后一个检查点进行推理（需根据实际检查点路径修改）
# CHECKPOINT="${OUTPUT_DIR}/checkpoint-$(ls ${OUTPUT_DIR} | grep checkpoint | tail -1)"
# echo "使用检查点进行推理: ${CHECKPOINT}"
# swift infer --ckpt_dir ${CHECKPOINT} --load_dataset_config true

echo "训练完成！"
