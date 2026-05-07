#!/usr/bin/env python3
"""
Server Manager — SSH-based lifecycle for vLLM / TensorRT-LLM + GPU sampler.

TensorRT-LLM additions:
  - trtllm_build_engine(): compile model → TRT engine (cached)
  - gpu_reset(): clear residual state before each test
  - Dual health-check endpoints (/v1/models + /health)
  - Process-name-based kill as safety net
"""

import os
import shutil
import subprocess
import time
from pathlib import Path

SAMPLER_SCRIPT = "gpu_sampler.py"


class ServerManager:
    def __init__(self, host="localhost", user="", ssh_key="", ssh_port=22, project_root="."):
        self.host = host
        self.user = user
        self.ssh_key = ssh_key
        self.ssh_port = ssh_port
        self.project_root = Path(project_root).resolve()
        self.is_local = host in ("localhost", "127.0.0.1", "")
        self._server_pid = None
        self._server_proc = None
        self._sampler_remote_pid = None
        self._sampler_remote_path = ""

    # ── SSH helpers ─────────────────────────────────────────────────

    def _ssh_prefix(self):
        cmd = ["ssh", "-o", "StrictHostKeyChecking=no", "-o", "ConnectTimeout=10"]
        if self.ssh_key:
            cmd += ["-i", self.ssh_key]
        if self.ssh_port != 22:
            cmd += ["-p", str(self.ssh_port)]
        cmd.append(f"{self.user}@{self.host}" if self.user else self.host)
        return cmd

    def _run_remote(self, command, timeout=30):
        if self.is_local:
            return subprocess.run(command, shell=True, capture_output=True, text=True, timeout=timeout)
        return subprocess.run(self._ssh_prefix() + [command], capture_output=True, text=True, timeout=timeout)

    def _run_remote_bg(self, command):
        r = self._run_remote(f"nohup {command} > /dev/null 2>&1 & echo $!", timeout=15)
        if r.returncode == 0:
            try:
                return int(r.stdout.strip().splitlines()[-1])
            except (ValueError, IndexError):
                pass
        return None

    def _scp_to_remote(self, local_path, remote_path):
        if self.is_local:
            if str(local_path) != str(remote_path):
                shutil.copy2(local_path, remote_path)
            return
        cmd = ["scp", "-o", "StrictHostKeyChecking=no"]
        if self.ssh_key:
            cmd += ["-i", self.ssh_key]
        if self.ssh_port != 22:
            cmd += ["-P", str(self.ssh_port)]
        t = f"{self.user}@{self.host}" if self.user else self.host
        subprocess.run(cmd + [local_path, f"{t}:{remote_path}"], check=True, timeout=120)

    def _scp_from_remote(self, remote_path, local_path):
        if self.is_local:
            if Path(remote_path).exists() and str(remote_path) != str(local_path):
                shutil.copy2(remote_path, local_path)
            return True
        cmd = ["scp", "-o", "StrictHostKeyChecking=no"]
        if self.ssh_key:
            cmd += ["-i", self.ssh_key]
        if self.ssh_port != 22:
            cmd += ["-P", str(self.ssh_port)]
        t = f"{self.user}@{self.host}" if self.user else self.host
        r = subprocess.run(cmd + [f"{t}:{remote_path}", local_path], capture_output=True, timeout=60)
        return r.returncode == 0

    # ── GPU management ──────────────────────────────────────────────

    def gpu_reset(self):
        print(f"[server_mgr] GPU reset on {self.host}")
        self._run_remote(
            "pkill -f 'vllm serve' 2>/dev/null; pkill -f 'trtllm-serve' 2>/dev/null; "
            "pkill -f 'tritonserver' 2>/dev/null; pkill -f gpu_sampler 2>/dev/null; "
            "sleep 2; nvidia-smi --gpu-reset 2>/dev/null || true",
            timeout=30,
        )
        time.sleep(3)

    def check_gpu(self):
        r = self._run_remote(
            "nvidia-smi --query-gpu=name,memory.total,memory.used,driver_version "
            "--format=csv,noheader,nounits 2>/dev/null",
            timeout=10,
        )
        gpus = []
        if r.returncode == 0:
            for line in r.stdout.strip().splitlines():
                p = [x.strip() for x in line.split(",")]
                if len(p) >= 4:
                    gpus.append({"name": p[0], "mem_total": int(float(p[1])),
                                 "mem_used": int(float(p[2])), "driver": p[3]})
        return gpus

    # ── TensorRT-LLM engine build ──────────────────────────────────

    def trtllm_build_engine(self, model_path, engine_dir, build_args=None, force=False):
        """Compile TRT-LLM engine. Skips if engine_dir already has .engine files."""
        build_args = build_args or {}

        # check cache
        chk = self._run_remote(f"ls {engine_dir}/*.engine 2>/dev/null | head -1", timeout=10)
        if not force and chk.returncode == 0 and chk.stdout.strip():
            print(f"[server_mgr] TRT engine cached at {engine_dir}, skip build")
            return True

        parts = ["trtllm-build", "--checkpoint_dir", model_path, "--output_dir", engine_dir]
        for k, flag in [("qformat", "--qformat"), ("max_batch_size", "--max_batch_size"),
                         ("max_input_len", "--max_input_len"), ("max_seq_len", "--max_seq_len"),
                         ("tp_size", "--tp_size"), ("pp_size", "--pp_size")]:
            if build_args.get(k):
                parts += [flag, str(build_args[k])]
        if build_args.get("extra_args"):
            parts.append(build_args["extra_args"])

        cmd = " ".join(parts)
        print(f"[server_mgr] building TRT engine: {cmd[:200]}...")
        try:
            r = self._run_remote(cmd, timeout=7200)
            if r.returncode == 0:
                print("[server_mgr] TRT engine built OK")
                return True
            print(f"[server_mgr] TRT build FAILED: {r.stderr[:300]}")
            return False
        except subprocess.TimeoutExpired:
            print("[server_mgr] TRT build timed out (2h)")
            return False

    # ── Server lifecycle ────────────────────────────────────────────

    def start_server(self, launch_cmd, port=8000, engine="vllm"):
        print(f"[server_mgr] start {engine} on {self.host}:{port}")
        if self.is_local:
            self._server_proc = subprocess.Popen(launch_cmd, shell=True,
                                                  stdout=subprocess.PIPE, stderr=subprocess.PIPE)
            self._server_pid = self._server_proc.pid
        else:
            self._server_pid = self._run_remote_bg(launch_cmd)
        if self._server_pid:
            print(f"[server_mgr] PID={self._server_pid}")
            return True
        print(f"[server_mgr] FAILED to start {engine}")
        return False

    def wait_ready(self, port=8000, timeout=300, interval=5):
        h = "localhost" if self.is_local else self.host
        urls = [f"http://{h}:{port}/v1/models", f"http://{h}:{port}/health"]
        print(f"[server_mgr] waiting ready {h}:{port} (timeout={timeout}s)")
        deadline = time.time() + timeout
        while time.time() < deadline:
            for url in urls:
                try:
                    chk = f"curl -s -o /dev/null -w '%{{http_code}}' --connect-timeout 3 {url}"
                    r = self._run_remote(chk, timeout=10) if not self.is_local else \
                        subprocess.run(chk, shell=True, capture_output=True, text=True, timeout=10)
                    if r.stdout.strip().strip("'\"") == "200":
                        print(f"[server_mgr] ready (200 on {url})")
                        return True
                except Exception:
                    pass
            time.sleep(interval)
        print(f"[server_mgr] NOT READY after {timeout}s")
        return False

    def stop_server(self, engine="vllm"):
        print(f"[server_mgr] stop {engine} (PID={self._server_pid})")
        if self.is_local and self._server_proc:
            self._server_proc.terminate()
            try:
                self._server_proc.wait(timeout=30)
            except subprocess.TimeoutExpired:
                self._server_proc.kill()
            self._server_proc = None
        elif self._server_pid:
            self._run_remote(f"kill -TERM {self._server_pid} 2>/dev/null; sleep 3; "
                             f"kill -9 {self._server_pid} 2>/dev/null", timeout=15)
        # safety net
        kill_patterns = {
            "vllm": "vllm serve",
            "tensorrt-llm": "trtllm-serve|tritonserver",
        }
        pat = kill_patterns.get(engine, "")
        if pat:
            self._run_remote(f"pkill -f '{pat}' 2>/dev/null", timeout=10)
        self._server_pid = None
        time.sleep(3)

    # ── Sampler lifecycle ───────────────────────────────────────────

    def start_sampler(self, remote_output="/tmp/bench_gpu_samples.jsonl", interval=1.0):
        self._sampler_remote_path = remote_output
        local = str(self.project_root / "src" / SAMPLER_SCRIPT)
        if not Path(local).exists():
            print(f"[server_mgr] ERROR: {local} not found"); return False
        remote_script = f"/tmp/{SAMPLER_SCRIPT}"
        if not self.is_local:
            self._scp_to_remote(local, remote_script)
        else:
            remote_script = local
        self._run_remote(f"rm -f {remote_output}", timeout=5)
        self._sampler_remote_pid = self._run_remote_bg(
            f"python3 {remote_script} -o {remote_output} -i {interval}")
        if self._sampler_remote_pid:
            print(f"[server_mgr] sampler PID={self._sampler_remote_pid}")
            return True
        print("[server_mgr] FAILED to start sampler"); return False

    def stop_sampler(self):
        if self._sampler_remote_pid:
            self._run_remote(f"kill -TERM {self._sampler_remote_pid} 2>/dev/null", timeout=10)
            time.sleep(2)
            self._sampler_remote_pid = None

    def fetch_samples(self, local_path):
        Path(local_path).parent.mkdir(parents=True, exist_ok=True)
        ok = self._scp_from_remote(self._sampler_remote_path, local_path)
        if ok:
            print(f"[server_mgr] samples → {local_path}")
        return ok

    def cleanup(self):
        self.stop_sampler()
        self.stop_server()
        if not self.is_local:
            self._run_remote(f"rm -f /tmp/{SAMPLER_SCRIPT} {self._sampler_remote_path}", timeout=10)
        print("[server_mgr] cleanup done")
