#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
vLLM 多维度解耦 Benchmark 驱动脚本（Click Group 版）
支持全量运行 + 增量/选择性运行
"""
import click
import json
import os
import subprocess
import threading
import time
import subprocess
from pathlib import Path
import psutil
import pandas as pd
from datetime import datetime
from pathlib import Path
from typing import List, Dict, Any

# ====================== 全局路径前缀 ======================
MODEL_PREFIX = "/data/public/models/"
DATASET_PREFIX = "~/wjh_project/vllm/benchmark/datasets/"

# ====================== Base 参数（通用，默认值，显式写入 JSON） ======================
SERVE_PARAMS_BASE = {
    "max_model_len": 8192,
    "max_num_batched_tokens": 16384,
    "block_size": 16,
}

BENCH_PARAMS_BASE = {
    "num_prompts": 500,
    "num_warmups": 10,
    "burstiness": 1.0,
    # ignore_eos / goodput 不写入，避免生成 --no-ignore-eos / --goodput None
    # 这个版本的 vLLM bench serve 不支持这两个参数
}

# ====================== 各维度配置列表 ======================
MODELS = ["Qwen3-8B", "Qwen3-0.6B", "Qwen3-4B"]  # 索引1，后续追加直接 append

GPU_CONFIGS = [
    {"name": "3090单卡-0.80", "tensor_parallel_size": 1, "gpu_memory_utilization": 0.80, "swap_space": 4,  "cuda_graph_sizes": None},
    {"name": "3090单卡-0.85", "tensor_parallel_size": 1, "gpu_memory_utilization": 0.85, "swap_space": 4,  "cuda_graph_sizes": None},
    {"name": "3090单卡-0.90", "tensor_parallel_size": 1, "gpu_memory_utilization": 0.90, "swap_space": 4,  "cuda_graph_sizes": None},
    {"name": "3090双卡-0.85", "tensor_parallel_size": 2, "gpu_memory_utilization": 0.85, "swap_space": 8,  "cuda_graph_sizes": None},
    {"name": "5090单卡-0.85", "tensor_parallel_size": 1, "gpu_memory_utilization": 0.85, "swap_space": 4,  "cuda_graph_sizes": None},
    {"name": "5090单卡-0.90", "tensor_parallel_size": 1, "gpu_memory_utilization": 0.90, "swap_space": 4,  "cuda_graph_sizes": None},
    {"name": "5090单卡-0.95", "tensor_parallel_size": 1, "gpu_memory_utilization": 0.95, "swap_space": 4,  "cuda_graph_sizes": None},
    {"name": "5090双卡-0.90", "tensor_parallel_size": 2, "gpu_memory_utilization": 0.90, "swap_space": 8,  "cuda_graph_sizes": None},
    {"name": "4090单卡-0.85", "tensor_parallel_size": 1, "gpu_memory_utilization": 0.85, "swap_space": 4,  "cuda_graph_sizes": None},
    {"name": "4090单卡-0.88", "tensor_parallel_size": 1, "gpu_memory_utilization": 0.88, "swap_space": 4,  "cuda_graph_sizes": None},
    {"name": "4090单卡-0.90", "tensor_parallel_size": 1, "gpu_memory_utilization": 0.90, "swap_space": 4,  "cuda_graph_sizes": None},
    {"name": "4090单卡-0.92", "tensor_parallel_size": 1, "gpu_memory_utilization": 0.92, "swap_space": 4,  "cuda_graph_sizes": None},
]

DATASETS = [
    # 非 random 数据集（不设置 random_input_len / random_output_len）
    {"name": "sharegpt", "path": "ShareGPT_V3_unfiltered_cleaned_split.json", "context": "sharegpt"},

    # random 数据集（每个上下文长度一个配置）
    {"name": "random", "path": None, "context": "short",  "random_input_len": 256,  "random_output_len": 64},
    {"name": "random", "path": None, "context": "medium", "random_input_len": 512,  "random_output_len": 128},
    {"name": "random", "path": None, "context": "long",   "random_input_len": 1024, "random_output_len": 256},

    # random数据集（随机长度，std控制方差）
    {"name": "random", "path": None, "context": "short_std",  "random_input_len": 256,  "random_input_len_std": 128, "random_output_len": 64, "random_output_len_std": 40},
    {"name": "random", "path": None, "context": "medium_std", "random_input_len": 512,  "random_input_len_std": 200, "random_output_len": 128, "random_output_len_std": 80},
    {"name": "random", "path": None, "context": "long_std",   "random_input_len": 1024, "random_input_len_std": 400, "random_output_len": 256, "random_output_len_std": 120},

    # LMSYS-Chat-1M数据集
    {"name": "sharegpt", "path": "lmsys-chat-1m-sharegpt.json", "context": "lmsys"}
]

VLLM_ENVS = [
    {"env": "vllm-bench", "version": "0.18.1"},
    {"env": "vllm-085", "version": "0.8.5"},
    {"env": "vllm-073", "version": "0.7.3"}
]

CONCURRENCY_MODES = [
    # ── 单并发（max-concurrency 模式，request_rate=inf） ──
    {"name": "单并发-32",   "mode": "single", "max_concurrency": 32,   "request_rate": "inf", "max_num_seqs": 64},
    {"name": "单并发-64",   "mode": "single", "max_concurrency": 64,   "request_rate": "inf", "max_num_seqs": 128},
    {"name": "单并发-128",  "mode": "single", "max_concurrency": 128,  "request_rate": "inf", "max_num_seqs": 128},
    {"name": "单并发-256",  "mode": "single", "max_concurrency": 256,  "request_rate": "inf", "max_num_seqs": 256},

    # ── 时序并发（固定 QPS 模式，max_concurrency 设为极大值） ──
    {"name": "时序-10qps",  "mode": "timed",  "max_concurrency": 9999, "request_rate": 10,   "max_num_seqs": 128},
    {"name": "时序-30qps",  "mode": "timed",  "max_concurrency": 9999, "request_rate": 30,   "max_num_seqs": 128},
    {"name": "时序-50qps",  "mode": "timed",  "max_concurrency": 9999, "request_rate": 50,   "max_num_seqs": 128},
    {"name": "时序-100qps", "mode": "timed",  "max_concurrency": 9999, "request_rate": 100,  "max_num_seqs": 256},

    {"name": "时序-5qps", "mode": "timed",  "max_concurrency": 9999, "request_rate": 5,  "max_num_seqs": 256},
    {"name": "时序-11qps", "mode": "timed",  "max_concurrency": 9999, "request_rate": 11,  "max_num_seqs": 256},
    {"name": "时序-12qps", "mode": "timed",  "max_concurrency": 9999, "request_rate": 12,  "max_num_seqs": 256},
    {"name": "时序-15qps", "mode": "timed",  "max_concurrency": 9999, "request_rate": 15,  "max_num_seqs": 256},
    {"name": "时序-20qps", "mode": "timed",  "max_concurrency": 9999, "request_rate": 20,  "max_num_seqs": 256},

]

QUANT_MODES = [
    # ── 在线量化（使用原始模型路径 + quantization 参数） ──
    {"name": "无量化",      "is_offline": False, "quantization": None,      "kv_cache_dtype": "auto"},
    # {"name": "在线-AWQ",    "is_offline": False, "quantization": "awq",    "kv_cache_dtype": "fp8"},
    # {"name": "在线-GPTQ",   "is_offline": False, "quantization": "gptq",   "kv_cache_dtype": "fp8"},
    {"name": "在线-FP8",    "is_offline": False, "quantization": "fp8",    "kv_cache_dtype": "fp8"},

    # {"name": "离线-FP8", "is_offline": True, "quantization": None, "kv_cache_dtype": "fp8"},
    {"name": "官方-AWQ",    "is_offline": True,  "quantization": "awq",      "kv_cache_dtype": "fp8",
     "model_path": "Qwen3-8B-AWQ"},

    {"name": "社区-GPTQ-Int4",   "is_offline": True,  "quantization": "gptq",      "kv_cache_dtype": "fp8",
     "dtype": "float16",
     "model_path": "Qwen3-8B-GPTQ-Int4"},

    {"name": "在线-FP8",    "is_offline": False, "quantization": "fp8",    "kv_cache_dtype": "auto"},

    {"name": "官方-AWQ",    "is_offline": True,  "quantization": "awq",      "kv_cache_dtype": "auto",
     "model_path": "Qwen3-8B-AWQ"},

    {"name": "社区-GPTQ-Int4",   "is_offline": True,  "quantization": "gptq",      "kv_cache_dtype": "auto",
     "dtype": "float16",
     "model_path": "Qwen3-8B-GPTQ-Int4"}
]

# 其他服务器参数（prefix/chunked/enforce_eager 组合）
SERVER_COMBOS = [
    {"enable_prefix_caching": False, "enable_chunked_prefill": False, "enforce_eager": False},
    {"enable_prefix_caching": True,  "enable_chunked_prefill": False, "enforce_eager": False},
    {"enable_prefix_caching": True,  "enable_chunked_prefill": True,  "enforce_eager": False},
]


class ResourceMonitor:
    """全局资源监控器（每 1 秒采样一次，支持多卡）"""
    def __init__(self, monitor_dir: Path, interval: float = 1.0, cuda_devices: str | None = None):
        self.monitor_dir = Path(monitor_dir)
        self.interval = interval
        self.cuda_devices = cuda_devices
        self.stop_event = threading.Event()
        self.thread = None
        self.data = []

    def _sample(self):
        sample = {"timestamp": datetime.now().isoformat()}

        # ==================== GPU 详细指标（推荐查询） ====================
        try:
            cmd = ["nvidia-smi"]
            if self.cuda_devices is not None:
                cmd += [f"--id={self.cuda_devices}"]
            cmd += [
                "--query-gpu=index,utilization.gpu,utilization.memory,"
                "memory.used,memory.total,power.draw,temperature.gpu",
                "--format=csv,noheader,nounits"
            ]
            output = subprocess.check_output(cmd, stderr=subprocess.STDOUT).decode("utf-8").strip()

            for line in output.splitlines():
                if not line.strip():
                    continue
                idx, util, mem_util, mem_used, mem_total, power, temp = [
                    x.strip() for x in line.split(",")
                ]
                g = f"gpu{idx}"
                sample[f"{g}_util_percent"] = float(util.replace("%", ""))
                sample[f"{g}_mem_util_percent"] = float(mem_util.replace("%", ""))
                sample[f"{g}_mem_used_mb"] = float(mem_used)
                sample[f"{g}_mem_total_mb"] = float(mem_total)
                sample[f"{g}_power_watt"] = float(power.replace("W", "")) if power != "[N/A]" else None
                sample[f"{g}_temp_c"] = float(temp.replace("C", "")) if temp != "[N/A]" else None
        except Exception:
            sample["gpu_error"] = "nvidia-smi failed"

        # ==================== 系统指标 ====================
        sample["cpu_percent"] = psutil.cpu_percent(interval=0.1)
        sample["cpu_cores"] = psutil.cpu_count(logical=True)
        mem = psutil.virtual_memory()
        sample["mem_used_percent"] = mem.percent
        sample["mem_used_gb"] = round(mem.used / (1024**3), 2)

        # 磁盘 IO（累计）
        io = psutil.disk_io_counters(perdisk=False)
        sample["disk_read_mb"] = round(io.read_bytes / (1024**2), 2)
        sample["disk_write_mb"] = round(io.write_bytes / (1024**2), 2)

        self.data.append(sample)

    def start(self):
        self.monitor_dir.mkdir(parents=True, exist_ok=True)
        def run():
            while not self.stop_event.is_set():
                self._sample()
                time.sleep(self.interval)
        self.thread = threading.Thread(target=run, daemon=True)
        self.thread.start()
        print(f"🚀 资源监控已启动（间隔 {self.interval}s），记录 GPU/CPU/内存/IO/功耗/温度")

    def stop(self):
        self.stop_event.set()
        if self.thread:
            self.thread.join(timeout=5)
        # 保存全局原始监控文件
        df = pd.DataFrame(self.data)
        csv_path = self.monitor_dir / "monitor_global.csv"
        df.to_csv(csv_path, index=False)
        print(f"⏹️  全局监控已停止 → {csv_path}")
        return df

# ====================== Click Group ======================
@click.group()
def cli():
    """vLLM 多维度 benchmark 驱动脚本"""
    pass

@cli.command(name="preview", context_settings={"allow_extra_args": True, "ignore_unknown_options": True})
@click.option("--gpu-idxs", default=None, help="GPU 索引（逗号分隔，如 1,3,5）")
@click.option("--dataset-idxs", default=None, help="数据集索引（逗号分隔）")
@click.option("--vllm-idxs", default=None, help="vLLM 版本索引（逗号分隔）")
@click.option("--concurrency-idxs", default=None, help="并发模式索引（逗号分隔）")
@click.option("--quant-idxs", default=None, help="量化模式索引（逗号分隔）")
@click.option("--server-idxs", default=None, help="服务器组合索引（逗号分隔）")
@click.option("--output-dir", default="../results", help="结果输出目录（仅用于生成 params 文件夹）")
@click.argument("extra_args", nargs=-1, type=click.UNPROCESSED)
def preview(gpu_idxs, dataset_idxs, vllm_idxs, concurrency_idxs, quant_idxs, server_idxs, output_dir, extra_args):
    """预览模式：只生成 serve_params.json 和 bench_params.json 并打印内容"""
    click.echo("预览模式：生成JSON文件（不执行 sweep）")

    def parse_idxs(s: str | None, total: int) -> List[int]:
        if not s:
            return list(range(1, total + 1))
        return [int(x.strip()) for x in s.split(",")]

    selected = {
        "gpu": parse_idxs(gpu_idxs, len(GPU_CONFIGS)),
        "dataset": parse_idxs(dataset_idxs, len(DATASETS)),
        "vllm": parse_idxs(vllm_idxs, len(VLLM_ENVS)),
        "concurrency": parse_idxs(concurrency_idxs, len(CONCURRENCY_MODES)),
        "quant": parse_idxs(quant_idxs, len(QUANT_MODES)),
        "server": parse_idxs(server_idxs, len(SERVER_COMBOS)),
    }

    serve_params, bench_params = _build_params(selected)

    # 写入文件
    work_dir = Path(output_dir).parent
    params_dir = work_dir / "params"
    params_dir.mkdir(parents=True, exist_ok=True)

    serve_file = params_dir / "serve_params.json"
    bench_file = params_dir / "bench_params.json"

    json.dump(serve_params, serve_file.open("w"), indent=2, ensure_ascii=False)
    json.dump(bench_params, bench_file.open("w"), indent=2, ensure_ascii=False)

    # 打印内容
    click.echo(f"\nserve_params.json（共 {len(serve_params)} 组）")
    click.echo(serve_file.read_text())
    click.echo(f"\nbench_params.json（共 {len(bench_params)} 组）")
    click.echo(bench_file.read_text())

    click.echo(f"\n文件已保存到：{params_dir}")
    click.echo("你可以直接用编辑器打开查看，或继续执行 run / run-all")

@cli.command(name="list-configs")
def list_configs():
    """列出当前所有配置及其索引（方便增量测试）"""
    click.echo("=== 当前配置列表 ===")
    for name, lst in [("MODEL", MODELS), ("GPU", GPU_CONFIGS), ("DATASET", DATASETS),
                      ("VLLM_ENV", VLLM_ENVS), ("CONCURRENCY", CONCURRENCY_MODES),
                      ("QUANT", QUANT_MODES), ("SERVER_COMBO", SERVER_COMBOS)]:
        click.echo(f"\n{name} 配置（索引从 1 开始）：")
        for i, item in enumerate(lst, 1):
            click.echo(f"{i:2d} → {item}")


def _build_params(selected_idxs: Dict[str, List[int]]):
    # serve_params（只放 v0.18.1 支持的参数）
    serve_params = []
    for server_idx in selected_idxs["server"]:
        server_combo = SERVER_COMBOS[server_idx - 1]
        for gpu_idx in selected_idxs["gpu"]:
            gpu_cfg = GPU_CONFIGS[gpu_idx - 1]
            for quant_idx in selected_idxs["quant"]:
                quant_cfg = QUANT_MODES[quant_idx - 1]
                for conc_idx in selected_idxs["concurrency"]:
                    conc_cfg = CONCURRENCY_MODES[conc_idx - 1]
                    # 不包含 SERVE_PARAMS_BASE（max_model_len/max_num_batched_tokens/block_size 已
                    # 硬编码在 serve_cmd 里），避免目录名过长（Linux 限制 255 字节）
                    serve_params.append({
                        **server_combo,
                        "max_num_seqs": conc_cfg["max_num_seqs"],
                        "tensor_parallel_size": gpu_cfg["tensor_parallel_size"],
                        "gpu_memory_utilization": gpu_cfg["gpu_memory_utilization"],
                        "quantization": quant_cfg["quantization"],
                        "kv_cache_dtype": quant_cfg["kv_cache_dtype"],
                    })

    # bench_params（保持不变）
    bench_params = []
    for ds_idx in selected_idxs["dataset"]:
        ds_cfg = DATASETS[ds_idx - 1]
        for conc_idx in selected_idxs["concurrency"]:
            conc_cfg = CONCURRENCY_MODES[conc_idx - 1]
            bench_item = {
                **BENCH_PARAMS_BASE,
                "_benchmark_name": f"{ds_cfg.get('context') or ds_cfg['name']}_{conc_cfg['name']}",
                "dataset_name": ds_cfg["name"],
                "max_concurrency": conc_cfg["max_concurrency"],
                "request_rate": conc_cfg["request_rate"],
            }
            if ds_cfg["name"] == "random":
                bench_item["random_input_len"] = ds_cfg["random_input_len"]
                bench_item["random_output_len"] = ds_cfg["random_output_len"]
            elif ds_cfg.get("path"):
                bench_item["dataset_path"] = str(Path(DATASET_PREFIX + ds_cfg["path"]).expanduser())
            bench_params.append(bench_item)

    return serve_params, bench_params    

@cli.command(name="run-all")
@click.option("--output-dir", default="../results", help="结果输出目录")
@click.option("--experiment-name", default="__auto__", help="实验名称（默认自动包含模型、vLLM版本、GPU型号）")
@click.option("--cuda-devices", default=None, help="CUDA_VISIBLE_DEVICES（如 '1' 或 '1,2'）")
@click.option("--monitor-resources", is_flag=True, help="启用实时资源监控（GPU/CPU/IO/功耗/温度），自动拆分到每个结果目录")
@click.option("--port", default=8000, type=int, help="vllm server 端口（多用户共机时用不同端口隔离，默认 8000）")
@click.option("--model-idx", default=1, type=int, help="模型索引（从 1 开始，对应 MODELS 列表，默认 1）")
def run_all(output_dir, experiment_name, cuda_devices, monitor_resources, port, model_idx):
    """全量运行（所有配置的笛卡尔积）"""
    click.echo("全量运行所有配置...")
    selected = {
        "gpu": list(range(1, len(GPU_CONFIGS) + 1)),
        "dataset": list(range(1, len(DATASETS) + 1)),
        "vllm": list(range(1, len(VLLM_ENVS) + 1)),
        "concurrency": list(range(1, len(CONCURRENCY_MODES) + 1)),
        "quant": list(range(1, len(QUANT_MODES) + 1)),
        "server": list(range(1, len(SERVER_COMBOS) + 1)),
    }
    _execute(selected, output_dir, experiment_name, cuda_devices, monitor_resources, port=port, model_idx=model_idx)


@cli.command(name="run")
@click.option("--gpu-idxs", default=None, help="GPU 索引（逗号分隔，如 1,3,5）")
@click.option("--dataset-idxs", default=None, help="数据集索引（逗号分隔）")
@click.option("--vllm-idxs", default=None, help="vLLM 版本索引（逗号分隔）")
@click.option("--concurrency-idxs", default=None, help="并发模式索引（逗号分隔）")
@click.option("--quant-idxs", default=None, help="量化模式索引（逗号分隔）")
@click.option("--server-idxs", default=None, help="服务器组合索引（逗号分隔）")
@click.option("--output-dir", default="../results", help="结果输出目录")
@click.option("--experiment-name", default="__auto__", help="实验名称（默认自动包含模型、vLLM版本、GPU型号）")
@click.option("--cuda-devices", default=None, help="CUDA_VISIBLE_DEVICES（如 '1' 或 '1,2'）")
@click.option("--monitor-resources", is_flag=True, help="启用实时资源监控（GPU/CPU/IO/功耗/温度），自动拆分到每个结果目录")
@click.option("--resume", is_flag=True, help="从上次断点继续（跳过已完成的组合，传递 --resume 给 vllm bench sweep serve）")
@click.option("--port", default=8000, type=int, help="vllm server 端口（多用户共机时用不同端口隔离，默认 8000）")
@click.option("--model-idx", default=1, type=int, help="模型索引（从 1 开始，对应 MODELS 列表，默认 1）")
def run_select(gpu_idxs, dataset_idxs, vllm_idxs, concurrency_idxs, quant_idxs, server_idxs,
               output_dir, experiment_name, cuda_devices, monitor_resources, resume, port, model_idx):
    """选择性/增量运行（只跑指定的子项，支持新增配置）"""
    click.echo("选择性运行...")

    def parse_idxs(s: str | None, total: int) -> List[int]:
        if not s:
            return list(range(1, total + 1))
        return [int(x.strip()) for x in s.split(",")]

    selected = {
        "gpu": parse_idxs(gpu_idxs, len(GPU_CONFIGS)),
        "dataset": parse_idxs(dataset_idxs, len(DATASETS)),
        "vllm": parse_idxs(vllm_idxs, len(VLLM_ENVS)),
        "concurrency": parse_idxs(concurrency_idxs, len(CONCURRENCY_MODES)),
        "quant": parse_idxs(quant_idxs, len(QUANT_MODES)),
        "server": parse_idxs(server_idxs, len(SERVER_COMBOS)),
    }

    _execute(selected, output_dir, experiment_name, cuda_devices, monitor_resources, resume, port=port, model_idx=model_idx)

def _resolve_experiment_name(selected_idxs: Dict[str, List[int]], experiment_name: str, model_idx: int = 1) -> str:
    """若用户未指定 experiment_name，则自动注入模型、vLLM 版本和 GPU 型号。"""
    if experiment_name != "__auto__":
        return experiment_name
    model = MODELS[model_idx - 1]
    vllm_cfg = VLLM_ENVS[selected_idxs["vllm"][0] - 1]
    gpu_cfg = GPU_CONFIGS[selected_idxs["gpu"][0] - 1]
    return f"{model}__vllm-{vllm_cfg['version']}__{gpu_cfg['name']}__multi-dim"


def _execute(selected_idxs: Dict[str, List[int]], output_dir: str, experiment_name: str,
             cuda_devices: str | None = None, monitor_resources: bool = False, resume: bool = False,
             port: int = 8000, model_idx: int = 1):
    """公共执行逻辑（方案A：每个 quant 配置独立运行一次 sweep）"""
    experiment_name = _resolve_experiment_name(selected_idxs, experiment_name, model_idx)
    click.echo(f"实验名称: {experiment_name}")

    # 构造子进程环境，支持通过 --cuda-devices 或继承 CUDA_VISIBLE_DEVICES 指定设备
    env = os.environ.copy()

    # flashinfer JIT 编译需要 GCC ≤ 12（CUDA 12.x 限制），按优先级自动选择可用版本
    # 使用 FLASHINFER_NVCC 包装脚本方式，直接在 nvcc 命令中加 --compiler-bindir，
    # 绕过 conda run 对 CC 环境变量的覆盖问题
    compiler_prefix = []
    nvcc_wrapper = None
    _gcc_candidates = [12, 11, 10, 9, 8]
    _gcc_ver = next((v for v in _gcc_candidates if os.path.exists(f"/usr/bin/gcc-{v}")), None)
    if _gcc_ver is not None:
        gcc_bin = f"/usr/bin/gcc-{_gcc_ver}"
        gxx_bin = f"/usr/bin/g++-{_gcc_ver}"
        nvcc_wrapper = f"/tmp/nvcc_gcc{_gcc_ver}_wrapper.sh"
        # 自动检测 nvcc 路径
        import shutil
        nvcc_bin = shutil.which("nvcc") or "/usr/local/cuda/bin/nvcc"
        with open(nvcc_wrapper, "w") as f:
            f.write(f"#!/bin/bash\nexec {nvcc_bin} --compiler-bindir {gcc_bin} \"$@\"\n")
        os.chmod(nvcc_wrapper, 0o755)
        click.echo(f"使用编译器: gcc-{_gcc_ver}，nvcc wrapper: {nvcc_wrapper}")
        compiler_prefix = [
            "env",
            f"FLASHINFER_NVCC={nvcc_wrapper}",
            f"CC={gcc_bin}",
            f"CXX={gxx_bin}",
        ]
        env["FLASHINFER_NVCC"] = nvcc_wrapper
        env["CC"] = gcc_bin
        env["CXX"] = gxx_bin
    else:
        click.echo("⚠️  未找到兼容的 GCC 版本（建议安装 gcc-9 或 gcc-12），flashinfer JIT 编译可能失败")

    if cuda_devices is not None:
        env["CUDA_VISIBLE_DEVICES"] = cuda_devices
        click.echo(f"CUDA_VISIBLE_DEVICES={cuda_devices}")
    elif "CUDA_VISIBLE_DEVICES" in env:
        click.echo(f"CUDA_VISIBLE_DEVICES={env['CUDA_VISIBLE_DEVICES']}（继承自环境变量）")

    # 公共配置
    ds_idx = selected_idxs["dataset"][0]
    vllm_idx = selected_idxs["vllm"][0]

    ds_cfg = DATASETS[ds_idx - 1]
    vllm_cfg = VLLM_ENVS[vllm_idx - 1]

    # 构造 bench_cmd（所有 quant 配置共用）
    # dataset-name / dataset-path 不写入 bench_cmd，由 bench_params.json 各条目控制
    # 避免多 dataset 混用时 random 类型与 --dataset-path 冲突
    bench_cmd = (
        f"vllm bench serve --backend vllm --host 127.0.0.1 --port {port} "
        f"--num-prompts {BENCH_PARAMS_BASE['num_prompts']} "
        f"--num-warmups {BENCH_PARAMS_BASE['num_warmups']}"
    )

    work_dir = Path(output_dir).parent
    params_dir = work_dir / "params"
    params_dir.mkdir(parents=True, exist_ok=True)

    # 遍历每个 quant 配置，独立运行 sweep
    any_failed = False
    for quant_idx in selected_idxs["quant"]:
        quant_cfg = QUANT_MODES[quant_idx - 1]
        quant_name = quant_cfg["name"]

        click.echo(f"\n{'='*60}")
        click.echo(f"开始运行量化配置: {quant_name}")
        click.echo(f"{'='*60}")

        # 模型路径（支持离线量化）
        model_path = (MODEL_PREFIX + quant_cfg["model_path"]) if quant_cfg.get("is_offline") else (MODEL_PREFIX + MODELS[model_idx - 1])

        # 为该 quant 配置构建专属的 serve_params（只包含当前 quant）
        serve_params = []
        for gpu_idx in selected_idxs["gpu"]:
            gpu_cfg = GPU_CONFIGS[gpu_idx - 1]
            for server_idx in selected_idxs["server"]:
                server_combo = SERVER_COMBOS[server_idx - 1]
                for conc_idx in selected_idxs["concurrency"]:
                    conc_cfg = CONCURRENCY_MODES[conc_idx - 1]
                    serve_params.append({
                        **server_combo,
                        "max_num_seqs": conc_cfg["max_num_seqs"],
                        "tensor_parallel_size": gpu_cfg["tensor_parallel_size"],
                        "gpu_memory_utilization": gpu_cfg["gpu_memory_utilization"],
                        "quantization": quant_cfg["quantization"],
                        "kv_cache_dtype": quant_cfg["kv_cache_dtype"],
                    })

        bench_params = []
        for ds_idx in selected_idxs["dataset"]:
            ds_cfg_item = DATASETS[ds_idx - 1]
            for conc_idx in selected_idxs["concurrency"]:
                conc_cfg = CONCURRENCY_MODES[conc_idx - 1]
                bench_item = {
                    **BENCH_PARAMS_BASE,
                    "_benchmark_name": f"{ds_cfg_item.get('context') or ds_cfg_item['name']}_{conc_cfg['name']}",
                    "dataset_name": ds_cfg_item["name"],
                    "max_concurrency": conc_cfg["max_concurrency"],
                    "request_rate": conc_cfg["request_rate"],
                }
                if ds_cfg_item["name"] == "random":
                    bench_item["random_input_len"] = ds_cfg_item["random_input_len"]
                    bench_item["random_output_len"] = ds_cfg_item["random_output_len"]
                elif ds_cfg_item.get("path"):
                    bench_item["dataset_path"] = str(Path(DATASET_PREFIX + ds_cfg_item["path"]).expanduser())
                bench_params.append(bench_item)

        # 写入该 quant 专属的 JSON
        json.dump(serve_params, (params_dir / "serve_params.json").open("w"), indent=2)
        json.dump(bench_params, (params_dir / "bench_params.json").open("w"), indent=2)

        # 构造 serve_cmd（使用当前 quant 的 model_path 和 kv_cache_dtype）
        serve_cmd = (
            f"vllm serve {model_path} "
            f"--port {port} "
            f"--max-model-len 8192 "
            f"--max-num-batched-tokens 16384 "
            f"--block-size 16 "
            f"--kv-cache-dtype {quant_cfg['kv_cache_dtype']} "
        )
        if quant_cfg.get("quantization") is not None:
            serve_cmd += f"--quantization {quant_cfg['quantization']} "
        if quant_cfg.get("dtype") is not None:
            serve_cmd += f"--dtype {quant_cfg['dtype']} "

        # 构造 cmd
        cmd = [
            "conda", "run", "-n", vllm_cfg["env"],
            *compiler_prefix,
            "vllm", "bench", "sweep", "serve",
            "--serve-cmd", serve_cmd,
            "--bench-cmd", bench_cmd,
            "--serve-params", str(params_dir / "serve_params.json"),
            "--bench-params", str(params_dir / "bench_params.json"),
            "--output-dir", str(Path(output_dir)),
            "--experiment-name", experiment_name,
            "--num-runs", "1"
        ]
        # 目录已存在（前一个 quant 配置已创建）时自动 resume，跳过已完成组合
        exp_dir = Path(output_dir) / experiment_name
        if resume or exp_dir.exists():
            cmd.append("--resume")

        click.echo(f"模型路径: {model_path}")
        click.echo(f"执行命令: {' '.join(cmd)}")

        if monitor_resources:
            monitor_dir = exp_dir / "global_monitor" / quant_name.replace("/", "_")
            monitor = ResourceMonitor(monitor_dir, cuda_devices=cuda_devices)
            proc = subprocess.Popen(cmd, env=env)

            import time as _time
            deadline = _time.time() + 120
            while not exp_dir.exists() and _time.time() < deadline:
                _time.sleep(1)
            monitor.start()

            failed_error = None
            try:
                retcode = proc.wait()
                if retcode != 0:
                    failed_error = subprocess.CalledProcessError(retcode, cmd)
                    any_failed = True
            finally:
                monitor_df = monitor.stop()
                _split_monitor_to_each_result(
                    experiment_dir=exp_dir,
                    monitor_df=monitor_df
                )
                click.echo(f"✅ [{quant_name}] 资源监控数据已拆分")

            if failed_error:
                click.echo(f"⚠️ [{quant_name}] 运行失败: {failed_error}")
                continue  # 继续下一个 quant 配置
        else:
            try:
                subprocess.run(cmd, check=True, env=env)
            except subprocess.CalledProcessError as e:
                click.echo(f"⚠️ [{quant_name}] 运行失败: {e}")
                any_failed = True
                continue

        click.echo(f"✅ [{quant_name}] 完成")

    if any_failed:
        raise RuntimeError("部分量化配置运行失败，请查看日志")
    click.echo(f"\n✅ 全部执行完成！结果目录: {output_dir}/{experiment_name}")

def _split_monitor_to_each_result(experiment_dir: Path, monitor_df: pd.DataFrame):
    """根据每个 summary.json 中的 date 时间戳，把监控数据精准拆分到对应文件夹。

    拆分逻辑：sweep 顺序执行，将所有组合按 start_time 排序后，
    每个组合取 [start_time, next_start_time) 区间的采样，最后一个取到数据末尾。
    """
    monitor_df = monitor_df.copy()
    monitor_df["timestamp"] = pd.to_datetime(monitor_df["timestamp"])

    # 第一步：收集所有有效组合及其 start_time
    entries = []
    for subdir in experiment_dir.iterdir():
        if not subdir.is_dir() or not (subdir / "summary.json").exists():
            continue
        try:
            with open(subdir / "summary.json", "r", encoding="utf-8") as f:
                data = json.load(f)
                record = data[0] if isinstance(data, list) else data
                start_str = record.get("date")  # 如 "20260402-224446"
                start_time = pd.to_datetime(start_str, format="%Y%m%d-%H%M%S", errors="coerce")
        except Exception:
            continue
        if pd.isna(start_time):
            continue
        entries.append((start_time, subdir))

    if not entries:
        return

    # 第二步：按 start_time 排序，用相邻的 start_time 作为上一个组合的 end_time
    entries.sort(key=lambda x: x[0])

    for i, (start_time, subdir) in enumerate(entries):
        end_time = entries[i + 1][0] if i + 1 < len(entries) else None

        mask = monitor_df["timestamp"] >= start_time
        if end_time is not None:
            mask &= monitor_df["timestamp"] < end_time
        df_sub = monitor_df[mask].copy()

        if len(df_sub) < 2:   # 至少要有 2 条采样才有意义
            continue

        # 保存到该组合目录
        df_sub.to_csv(subdir / "monitor.csv", index=False)

        # 生成简要统计
        summary = {
            "monitor_samples": len(df_sub),
            "duration_seconds": round((df_sub["timestamp"].max() - df_sub["timestamp"].min()).total_seconds(), 1),
            "gpu_util_avg": round(df_sub.filter(like="util_percent").mean().mean(), 2),
            "gpu_mem_used_avg_mb": round(df_sub.filter(like="mem_used_mb").mean().mean(), 2),
            "gpu_power_avg_watt": round(df_sub.filter(like="power_watt").mean().mean(), 2),
            "gpu_temp_avg_c": round(df_sub.filter(like="temp_c").mean().mean(), 2),
            "cpu_percent_avg": round(df_sub["cpu_percent"].mean(), 2),
            "mem_used_percent_avg": round(df_sub["mem_used_percent"].mean(), 2),
        }
        with open(subdir / "monitor_summary.json", "w", encoding="utf-8") as f:
            json.dump(summary, f, indent=2, ensure_ascii=False)

        print(f"   → 已写入监控数据: {subdir.name}  ({len(df_sub)} 条采样)")
if __name__ == "__main__":
    cli()
