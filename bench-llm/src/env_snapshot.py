#!/usr/bin/env python3
"""Collect environment snapshot for benchmark reproducibility.

Hardware/GPU info is collected from the SERVER side (via SSH or locally).
Software info (aiperf, Python version) is collected from the CLIENT side.
"""

import json
import platform
import subprocess
import sys
from pathlib import Path


def collect_snapshot(server_host: str = "localhost", user: str = "",
                     ssh_key: str = "", ssh_port: int = 22) -> dict:
    snap = {
        "hardware": _collect_server_hardware(server_host, user, ssh_key, ssh_port),
        "software": _collect_client_software(),
        "network": {"server_host": server_host},
    }
    if server_host not in ("localhost", "127.0.0.1", ""):
        snap["network"]["rtt_ms"] = _measure_rtt(server_host)
    return snap


def _ssh_run(cmd: str, host: str, user: str, ssh_key: str, ssh_port: int,
             timeout: int = 10) -> str:
    """Run a command on the server via SSH (or locally) and return stdout."""
    is_local = host in ("localhost", "127.0.0.1", "")
    if is_local:
        r = subprocess.run(cmd, shell=True, capture_output=True, text=True, timeout=timeout)
    else:
        ssh_cmd = ["ssh", "-o", "StrictHostKeyChecking=no", "-o", "ConnectTimeout=10",
                   "-o", "BatchMode=yes"]
        if ssh_key:
            ssh_cmd += ["-i", ssh_key]
        if ssh_port != 22:
            ssh_cmd += ["-p", str(ssh_port)]
        ssh_cmd.append(f"{user}@{host}" if user else host)
        ssh_cmd.append(cmd)
        r = subprocess.run(ssh_cmd, capture_output=True, text=True, timeout=timeout)
    return r.stdout.strip() if r.returncode == 0 else ""


def _collect_server_hardware(host: str, user: str, ssh_key: str, ssh_port: int) -> dict:
    """Collect hardware info from the server side."""
    hw = {
        "cpu_model": "", "ram_total_mb": 0,
        "gpu_model": "", "gpu_count": 0, "gpu_driver": "", "cuda_version": "",
    }

    def remote(cmd, timeout=10):
        return _ssh_run(cmd, host, user, ssh_key, ssh_port, timeout)

    # CPU
    out = remote("lscpu 2>/dev/null | grep 'Model name'")
    if out and ":" in out:
        hw["cpu_model"] = out.split(":", 1)[1].strip()

    # RAM
    out = remote("free -m 2>/dev/null | awk '/^Mem:/{print $2}'")
    try:
        hw["ram_total_mb"] = int(out)
    except (ValueError, TypeError):
        pass

    # GPU via nvidia-smi
    out = remote(
        "nvidia-smi --query-gpu=name,driver_version --format=csv,noheader,nounits 2>/dev/null"
    )
    if out:
        lines = [l.strip() for l in out.splitlines() if l.strip()]
        hw["gpu_count"] = len(lines)
        if lines:
            parts = lines[0].split(",")
            hw["gpu_model"] = parts[0].strip()
            hw["gpu_driver"] = parts[1].strip() if len(parts) > 1 else ""

    # CUDA version via nvcc
    out = remote("nvcc --version 2>/dev/null")
    for line in out.splitlines():
        if "release" in line.lower():
            hw["cuda_version"] = line.split("release")[-1].strip().rstrip(",")
            break

    return hw


def _collect_client_software() -> dict:
    """Collect software versions from the CLIENT side (where orchestrator runs)."""
    sw = {
        "os": f"{platform.system()} {platform.release()}",
        "python": platform.python_version(),
    }

    # aiperf version
    try:
        r = subprocess.run(["aiperf", "--version"], capture_output=True, text=True, timeout=5)
        sw["aiperf_version"] = r.stdout.strip() or r.stderr.strip()
    except Exception:
        try:
            import aiperf
            sw["aiperf_version"] = getattr(aiperf, "__version__", "unknown")
        except ImportError:
            sw["aiperf_version"] = "not installed"

    # vLLM version (may be on server, but check client too for reference)
    try:
        import vllm
        sw["vllm_version"] = vllm.__version__
    except ImportError:
        sw["vllm_version"] = "not installed on client"

    # PyTorch
    try:
        import torch
        sw["torch_version"] = torch.__version__
        sw["torch_cuda_available"] = torch.cuda.is_available()
    except ImportError:
        pass

    return sw


def _measure_rtt(host: str) -> float:
    try:
        result = subprocess.run(
            ["ping", "-c", "3", "-q", host],
            capture_output=True, text=True, timeout=15,
        )
        for line in result.stdout.splitlines():
            if "avg" in line:
                parts = line.split("=")[-1].strip().split("/")
                return float(parts[1])
    except Exception:
        pass
    return -1.0


def save_snapshot(path: str, server_host: str = "localhost", user: str = "",
                  ssh_key: str = "", ssh_port: int = 22):
    snap = collect_snapshot(server_host, user, ssh_key, ssh_port)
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
