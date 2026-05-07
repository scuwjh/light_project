#!/bin/bash
# 将 HuggingFace 模型转换为 CTranslate2 格式
# 用法: bash scripts/convert_to_ct2.sh models/my-model [models/another-model ...]

set -e

if [ $# -eq 0 ]; then
    echo "用法: $0 <model_path> [model_path ...]"
    echo "示例: $0 models/profile.t5-small.full.26k.lr1e-5"
    exit 1
fi

for model in "$@"; do
    output="${model}.ct2"
    echo "Converting $model -> $output ..."
    ct2-transformers-converter \
        --model "$model" \
        --output_dir "$output" \
        --quantization int8 \
        --force
    # 复制 tokenizer 文件
    cp "$model"/tokenizer*.json "$output"/ 2>/dev/null || true
    cp "$model"/special_tokens_map.json "$output"/ 2>/dev/null || true
    cp "$model"/spiece.model "$output"/ 2>/dev/null || true
    cp "$model"/added_tokens.json "$output"/ 2>/dev/null || true
    echo "Done: $output"
done
