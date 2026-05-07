#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
vLLM v0.18.1 sweep 结果汇总脚本（已适配真实目录名 + summary.json）
把当前目录下所有 SERVE--...-BENCH--.../ 里的 summary.json 合并成 summary.csv
"""

import json
from pathlib import Path
import pandas as pd
from typing import List, Dict

def main():
    root = Path("./results/qwen3-8b-multi-dim")          # 当前目录（包含所有 SERVE--... 目录）

    # 只收集真正的 sweep 结果目录（按 ls -d */ 的字母顺序排序，和 cdl 显示顺序一致）
    subdirs = sorted(
        [d for d in root.iterdir() 
         if d.is_dir() 
         and d.name.startswith("SERVE--")
         and "-BENCH--" in d.name],
        key=lambda d: d.name
    )

    print(f"找到 {len(subdirs)} 个结果目录，开始读取 summary.json...")

    results: List[Dict] = []

    for subdir in subdirs:
        json_path = subdir / "summary.json"
        if not json_path.exists():
            print(f"跳过目录（无 summary.json）: {subdir.name}")
            continue

        try:
            with open(json_path, "r", encoding="utf-8") as f:
                data = json.load(f)

            # vLLM sweep 的 summary.json 通常是 [ { ... } ] 格式
            if isinstance(data, list) and len(data) == 1:
                record = data[0]
            elif isinstance(data, dict):
                record = data
            else:
                print(f"JSON 格式异常: {json_path}")
                continue

            # 记录目录名，方便以后对照
            record["result_dir"] = subdir.name
            results.append(record)

            print(f"✓ 已读取: {subdir.name}")

        except Exception as e:
            print(f"读取失败 {subdir.name}: {e}")

    if not results:
        print("未找到任何有效结果")
        return

    # 转 DataFrame
    df = pd.DataFrame(results)

    # 列排序：先参数列，再指标列
    param_cols = [col for col in df.columns if col.startswith((
        "enable_", "max_num_seqs", "tensor_parallel_size", "gpu_memory_utilization",
        "quantization", "kv_cache_dtype", "enforce_eager", "enable_prefix_caching",
        "enable_chunked_prefill", "_benchmark_name", "dataset_name"
    ))]
    metric_cols = [col for col in df.columns if col not in param_cols and col != "result_dir"]
    df = df[["result_dir"] + param_cols + metric_cols]

    # 保存
    output_csv = root / "summary.csv"
    df.to_csv(output_csv, index=False, encoding="utf-8")
    print(f"\n汇总完成！共 {len(results)} 条记录 → {output_csv.resolve()}")


if __name__ == "__main__":
    main()