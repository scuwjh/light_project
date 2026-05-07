#!/usr/bin/env python3
"""Collect environment snapshot for benchmark reproducibility."""

import json
import platform
import subprocess
import sys
from pathlib import Path


def collect_snapshot(server_host: str = "localhost") -> dict:
    snap = {
        "hardware": _collect_hardware(server_host),
        "software": _collect_software(),
        "network": {"server_host": server_host},
    }
    if server_host not in ("localhost", "127.0.0.1"):
        snap["network"]["rtt_ms"] = _measure_rtt(server_host)
    return snap


def _collect_hardware(host: str) -> dict:
    hw = {"cpu_model": "", "ram_total_mb": 0, "gpu_model": "", "gpu_count": 0, "gpu_driver": "", "cuda_version": ""}

    # CPU
    try:
        if platform.system() == "Linux":
            out = subprocess.check_output("lscpu | grep 'Model name'", shell=True, text=True, timeout=5)
            hw["cpu_model"] = out.split(":", 1)[1].strip() if ":" in out else ""
    except Exception:
        hw["cpu_model"] = platform.processor()

    # RAM
    try:
        import psutil
        hw["ram_total_mb"] = round(psutil.virtual_memory().total / 1048576)
    except ImportError:
        pass

    # GPU via nvidia-smi
    try:
        result = subprocess.run(
            ["nvidia-smi", "--query-gpu=name,driver_version", "--format=csv,noheader,nounits"],
            capture_output=True, text=True, timeout=10,
        )
        lines = [l.strip() for l in result.stdout.strip().splitlines() if l.strip()]
        hw["gpu_count"] = len(lines)
        if lines:
            parts = lines[0].split(",")
            hw["gpu_model"] = parts[0].strip()
            hw["gpu_driver"] = parts[1].strip() if len(parts) > 1 else ""
    except Exception:
        pass

    # CUDA version
    try:
        result = subprocess.run(
            ["nvidia-smi", "--query-gpu=driver_version", "--format=csv,noheader"],
            capture_output=True, text=True, timeout=5,
        )
        # also try nvcc
        try:
            nvcc = subprocess.run(["nvcc", "--version"], capture_output=True, text=True, timeout=5)
            for line in nvcc.stdout.splitlines():
                if "release" in line.lower():
                    hw["cuda_version"] = line.split("release")[-1].strip().rstrip(",")
                    break
        except FileNotFoundError:
            pass
    except Exception:
        pass

    return hw


def _collect_software() -> dict:
    sw = {
        "os": f"{platform.system()} {platform.release()}",
        "python": platform.python_version(),
    }

    # vLLM version
    try:
        import vllm
        sw["vllm_version"] = vllm.__version__
    except ImportError:
        sw["vllm_version"] = "not installed"

    # aiperf version
    try:
        result = subprocess.run(["aiperf", "--version"], capture_output=True, text=True, timeout=5)
        sw["aiperf_version"] = result.stdout.strip()
    except Exception:
        try:
            import aiperf
            sw["aiperf_version"] = getattr(aiperf, "__version__", "unknown")
        except ImportError:
            sw["aiperf_version"] = "not installed"

    # PyTorch / CUDA
    try:
        import torch
        sw["torch_version"] = torch.__version__
        sw["torch_cuda_available"] = torch.cuda.is_available()
    except ImportError:
        pass

    return sw


def _measure_rtt(host: str) -> float:
    """Measure network RTT to host via ping (3 packets)."""
    try:
        result = subprocess.run(
            ["ping", "-c", "3", "-q", host],
            capture_output=True, text=True, timeout=15,
        )
        for line in result.stdout.splitlines():
            if "avg" in line:
                # format: rtt min/avg/max/mdev = 0.15/0.18/0.25/0.03 ms
                parts = line.split("=")[-1].strip().split("/")
                return float(parts[1])
    except Exception:
        pass
    return -1.0


def save_snapshot(path: str, server_host: str = "localhost"):
    snap = collect_snapshot(server_host)
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    import yaml
    with open(path, "w", encoding="utf-8") as f:
        yaml.dump(snap, f, default_flow_style=False, allow_unicode=True)
    print(f"[env_snapshot] saved → {path}")
    return snap


if __name__ == "__main__":
    host = sys.argv[1] if len(sys.argv) > 1 else "localhost"
    snap = collect_snapshot(host)
    print(json.dumps(snap, indent=2, ensure_ascii=False))
