#!/usr/bin/env python3
"""
将 T5 各学习率模型的评估结果上传到 SwanLab 进行对比
"""
import swanlab

RESULTS = [
    {
        "model": "profile.t5-small.full.26k.lr5e-4.ct2",
        "lr": 5e-4,
        "dob_accuracy": 95.57,
        "dob_correct": 1273,
        "dob_total": 1332,
        "age_accuracy": 88.59,
        "age_correct": 1211,
        "age_total": 1367,
        "avg_latency_ms": 74,
    },
    {
        "model": "profile.t5-small.full.26k.lr1e-4.ct2",
        "lr": 1e-4,
        "dob_accuracy": 95.72,
        "dob_correct": 1275,
        "dob_total": 1332,
        "age_accuracy": 88.30,
        "age_correct": 1207,
        "age_total": 1367,
        "avg_latency_ms": 70,
    },
    {
        "model": "profile.t5-small.full.26k.lr5e-5.ct2",
        "lr": 5e-5,
        "dob_accuracy": 94.82,
        "dob_correct": 1263,
        "dob_total": 1332,
        "age_accuracy": 86.98,
        "age_correct": 1189,
        "age_total": 1367,
        "avg_latency_ms": 71,
    },
]

for r in RESULTS:
    run = swanlab.init(
        project="user_profile_t5",
        workspace="2021223045197",
        experiment_name=r["model"],
        config={
            "model": r["model"],
            "learning_rate": r["lr"],
            "quantization": "int8",
            "test_samples": 1500,
        },
    )
    swanlab.log({
        "dob_accuracy":  r["dob_accuracy"],
        "dob_correct":   r["dob_correct"],
        "dob_total":     r["dob_total"],
        "age_accuracy":  r["age_accuracy"],
        "age_correct":   r["age_correct"],
        "age_total":     r["age_total"],
        "avg_latency_ms": r["avg_latency_ms"],
    })
    swanlab.finish()
    print(f"uploaded: {r['model']}  DOB={r['dob_accuracy']}%  AGE={r['age_accuracy']}%")

print("\n全部上传完成！")
