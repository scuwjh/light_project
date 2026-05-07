#!/usr/bin/env python3
"""
Server Manager — SSH-based lifecycle for vLLM / TensorRT-LLM + GPU sampler.

Design:
  - Remote mode: all commands run via SSH; sampler/server run on the GPU host.
  - Local mode (host="localhost"): commands run as subprocesses on the same machine,
    but server and sampler are launched in ISOLATED virtual environments to prevent
    client-side packages (aiperf, pyyaml, etc.) from leaking into the server process.

Environment isolation (local mode):
  - Server (vLLM/TRT-LLM) is launched directly via its own venv/conda env as specified
    in launch_cmd — the caller is responsible for using the correct interpreter prefix.
  - gpu_sampler.py is launched with a dedicated venv (auto-created under /tmp/bench_sampler_venv)
    that only has psutil installed, matching the server-side requirements-server.txt.
"""

import os
import shutil
import signal
import subprocess
import sys
import time
from pathlib import Path

SAMPLER_SCRIPT = "gpu_sampler.py"
SAMPLER_VENV = "/tmp/bench_sampler_venv"


class ServerManager:
    def __init__(self, host="localhost", user="", ssh_key="", ssh_port=22,
                 project_root=".", server_venv=""):
        self.host = host
        self.user = user
        self.ssh_key = ssh_key
        self.ssh_port = ssh_port
        self.project_root = Path(project_root).resolve()
        self.is_local = host in ("localhost", "127.0.0.1", "")
        # Path to a dedicated venv on the server side (local mode only).
        # Keeps server Python env isolated from the client's aiperf/pyyaml deps.
        self.server_venv = server_venv or os.environ.get("SERVER_VENV", "")
        self._server_pid = None
        self._server_proc = None
        self._sampler_pid = None       # local Popen or remote PID
        self._sampler_proc = None      # local Popen object
        self._sampler_remote_path = ""
        self._tunnel_proc = None       # SSH port-forward tunnel process
        self._tunnel_port = None       # local port forwarded to remote

    # ── SSH helpers ─────────────────────────────────────────────────

    def _ssh_prefix(self):
        cmd = ["ssh", "-o", "StrictHostKeyChecking=no", "-o", "ConnectTimeout=10",
               "-o", "BatchMode=yes"]
        if self.ssh_key:
            cmd += ["-i", self.ssh_key]
        if self.ssh_port != 22:
            cmd += ["-p", str(self.ssh_port)]
        cmd.append(f"{self.user}@{self.host}" if self.user else self.host)
        return cmd

    def _run_remote(self, command, timeout=30):
        """Run a shell command on the remote host (or locally via shell)."""
        if self.is_local:
            return subprocess.run(
                command, shell=True, capture_output=True, text=True, timeout=timeout
            )
        return subprocess.run(
            self._ssh_prefix() + [command],
            capture_output=True, text=True, timeout=timeout,
        )

    def _run_remote_bg(self, command, log_file="/tmp/bench_server.log"):
        """Start a background process on remote host; return its PID or None.

        stderr/stdout go to log_file instead of /dev/null so startup failures
        are diagnosable via: ssh <host> 'tail /tmp/bench_server.log'
        """
        r = self._run_remote(
            f"nohup sh -c {_shell_quote(command)} > {log_file} 2>&1 & echo $!",
            timeout=15,
        )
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
        cmd = ["scp", "-o", "StrictHostKeyChecking=no", "-o", "BatchMode=yes"]
        if self.ssh_key:
            cmd += ["-i", self.ssh_key]
        if self.ssh_port != 22:
            cmd += ["-P", str(self.ssh_port)]
        t = f"{self.user}@{self.host}" if self.user else self.host
        subprocess.run(cmd + [str(local_path), f"{t}:{remote_path}"], check=True, timeout=120)

    def _scp_from_remote(self, remote_path, local_path):
        if self.is_local:
            src = Path(remote_path)
            if src.exists() and str(remote_path) != str(local_path):
                shutil.copy2(remote_path, local_path)
            return src.exists()
        cmd = ["scp", "-o", "StrictHostKeyChecking=no", "-o", "BatchMode=yes"]
        if self.ssh_key:
            cmd += ["-i", self.ssh_key]
        if self.ssh_port != 22:
            cmd += ["-P", str(self.ssh_port)]
        t = f"{self.user}@{self.host}" if self.user else self.host
        r = subprocess.run(
            cmd + [f"{t}:{remote_path}", str(local_path)],
            capture_output=True, timeout=60,
        )
        return r.returncode == 0

    # ── GPU management ──────────────────────────────────────────────

    def gpu_reset(self):
        """Kill any stale inference/sampler processes and optionally reset GPU state."""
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
                    gpus.append({
                        "name": p[0],
                        "mem_total": int(float(p[1])),
                        "mem_used": int(float(p[2])),
                        "driver": p[3],
                    })
        return gpus

    # ── TensorRT-LLM engine build ──────────────────────────────────

    def trtllm_build_engine(self, model_path, engine_dir, build_args=None, force=False):
        """Compile TRT-LLM engine. Skips if engine_dir already has .engine files."""
        build_args = build_args or {}
        chk = self._run_remote(f"ls {engine_dir}/*.engine 2>/dev/null | head -1", timeout=10)
        if not force and chk.returncode == 0 and chk.stdout.strip():
            print(f"[server_mgr] TRT engine cached at {engine_dir}, skip build")
            return True

        parts = ["trtllm-build", "--checkpoint_dir", model_path, "--output_dir", engine_dir]
        for k, flag in [
            ("qformat", "--qformat"), ("max_batch_size", "--max_batch_size"),
            ("max_input_len", "--max_input_len"), ("max_seq_len", "--max_seq_len"),
            ("tp_size", "--tp_size"), ("pp_size", "--pp_size"),
        ]:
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

    def start_server(self, launch_cmd, port=8000, engine="vllm",
                     gpu_ids: list[int] | None = None):
        """Start the inference server.

        gpu_ids: physical GPU indices the server is allowed to use.
          Local mode  — injected as CUDA_VISIBLE_DEVICES so the process only
                        sees those GPUs.
          Remote mode — prepended to launch_cmd as CUDA_VISIBLE_DEVICES=... so
                        the environment is set on the server side via SSH.
          Docker mode — gpu_ids are translated to --gpus "device=0,1" in the
                        launch_cmd; the caller is responsible for that (see YAML).

        Remote: runs via SSH as a background nohup process.
        Local: runs as a subprocess with stdout/stderr redirected to a log file
               (not piped — avoids blocking when the pipe buffer fills).
        """
        gpu_label = ",".join(str(g) for g in gpu_ids) if gpu_ids else "all"
        print(f"[server_mgr] start {engine} on {self.host}:{port}  GPUs={gpu_label}")

        if self.is_local:
            log_path = f"/tmp/bench_{engine}_server.log"
            log_fd = open(log_path, "w")
            env = os.environ.copy()
            if gpu_ids is not None:
                env["CUDA_VISIBLE_DEVICES"] = ",".join(str(g) for g in gpu_ids)
            # Prepend server_venv/bin to PATH so `vllm`, `python`, etc. resolve
            # to the server env, not the client env running the orchestrator.
            if self.server_venv:
                venv_bin = str(Path(self.server_venv) / "bin")
                env["PATH"] = venv_bin + os.pathsep + env.get("PATH", "")
            self._server_proc = subprocess.Popen(
                launch_cmd,
                shell=True,
                stdout=log_fd,
                stderr=log_fd,
                close_fds=True,
                env=env,
                start_new_session=True,  # own process group → killpg can reach all workers
            )
            self._server_pid = self._server_proc.pid
            self._server_log_path = log_path
            print(f"[server_mgr] PID={self._server_pid}  CUDA_VISIBLE_DEVICES={env.get('CUDA_VISIBLE_DEVICES', 'unset')}  log={log_path}")
            return True
        else:
            # Prepend CUDA_VISIBLE_DEVICES for remote shell
            prefix = ""
            if gpu_ids is not None:
                prefix = f"CUDA_VISIBLE_DEVICES={','.join(str(g) for g in gpu_ids)} "
            # Prepend server_venv/bin to PATH so vllm/python resolve to the
            # correct env on the remote host (mirrors local-mode behaviour).
            if self.server_venv:
                prefix = f"PATH={self.server_venv}/bin:$PATH {prefix}"
            log_file = "/tmp/bench_server.log"
            self._server_log_path = log_file
            self._server_pid = self._run_remote_bg(f"{prefix}{launch_cmd}", log_file=log_file)
            if self._server_pid:
                print(f"[server_mgr] PID={self._server_pid}  log={self.host}:{log_file}")
                # Give the process a moment to fail fast (e.g. command not found)
                time.sleep(5)
                alive = self._run_remote(f"kill -0 {self._server_pid} 2>/dev/null && echo alive", timeout=10)
                if "alive" not in alive.stdout:
                    # Process already dead — show last log lines for diagnosis
                    tail = self._run_remote(f"tail -20 {log_file} 2>/dev/null", timeout=10)
                    print(f"[server_mgr] process died immediately. Last log:\n{tail.stdout.strip()}")
                    return False
                return True
            print(f"[server_mgr] FAILED to start {engine}")
            return False

    def _start_log_tail(self) -> "subprocess.Popen | None":
        """Stream the server log to the terminal via tail -F.

        Local: tail -F /tmp/bench_<engine>_server.log
        Remote: ssh <host> 'tail -F /tmp/bench_server.log'

        Returns the Popen handle so the caller can terminate it when done.
        """
        log_path = getattr(self, "_server_log_path", None)
        if not log_path:
            return None
        try:
            if self.is_local:
                return subprocess.Popen(
                    ["tail", "-F", log_path],
                    stdout=None,           # inherit terminal — streams directly to user
                    stderr=subprocess.DEVNULL,
                )
            else:
                return subprocess.Popen(
                    self._ssh_prefix() + [f"tail -F {log_path}"],
                    stdout=None,
                    stderr=subprocess.DEVNULL,
                )
        except Exception as e:
            print(f"[server_mgr] WARNING: could not start log tail: {e}")
            return None

    def wait_ready(self, port=8000, timeout=300, interval=5) -> str | None:
        """Poll until server responds 200 on /v1/models, then return the first model ID.

        Streams the server log via tail -F during the wait so startup progress
        is visible in real-time. The tail is stopped as soon as the server is ready
        (or on timeout/failure).

        Returns the model ID string on success, or None on timeout.
        """
        # For remote servers the health check runs on the remote host via SSH,
        # so always use localhost as the target URL in that case.
        check_host = "localhost"
        models_url = f"http://{check_host}:{port}/v1/models"
        health_url  = f"http://{check_host}:{port}/health"
        log_host = "localhost" if self.is_local else self.host
        print(f"[server_mgr] waiting ready {log_host}:{port} (timeout={timeout}s)")
        tail_proc = self._start_log_tail()

        # Python-based health check snippet — works without curl on the remote host
        _py_models = (
            "python3 -c \""
            "import urllib.request, json, sys; "
            f"r=urllib.request.urlopen('{models_url}', timeout=3); "
            "d=json.loads(r.read()); print(d['data'][0]['id'])\""
        )
        _py_health = (
            "python3 -c \""
            "import urllib.request, sys; "
            f"r=urllib.request.urlopen('{health_url}', timeout=3); "
            "print(r.getcode())\""
        )

        try:
            deadline = time.time() + timeout
            while time.time() < deadline:
                # Try /v1/models first — returns JSON we can parse for the model ID
                try:
                    if self.is_local:
                        curl_cmd = (
                            f"curl -sf --noproxy '*' "
                            f"--connect-timeout 3 --max-time 5 {models_url}"
                        )
                        r = subprocess.run(
                            curl_cmd, shell=True, capture_output=True, text=True, timeout=10
                        )
                        if r.returncode == 0 and r.stdout.strip():
                            import json as _json
                            data = _json.loads(r.stdout)
                            model_id = data["data"][0]["id"]
                            print(f"[server_mgr] ready — model_id={model_id}")
                            return model_id
                    else:
                        r = self._run_remote(_py_models, timeout=10)
                        if r.returncode == 0 and r.stdout.strip():
                            model_id = r.stdout.strip().splitlines()[-1]
                            print(f"[server_mgr] ready — model_id={model_id}")
                            return model_id
                except Exception:
                    pass
                # Fallback: /health (TRT-LLM / custom servers)
                try:
                    if self.is_local:
                        curl_cmd = (
                            f"curl -sf -o /dev/null -w '%{{http_code}}' --noproxy '*' "
                            f"--connect-timeout 3 --max-time 5 {health_url}"
                        )
                        r = subprocess.run(
                            curl_cmd, shell=True, capture_output=True, text=True, timeout=10
                        )
                        if r.stdout.strip().strip("'\"") == "200":
                            print(f"[server_mgr] ready (health 200) — model_id unknown")
                            return ""
                    else:
                        r = self._run_remote(_py_health, timeout=10)
                        if r.returncode == 0 and r.stdout.strip() == "200":
                            print(f"[server_mgr] ready (health 200) — model_id unknown")
                            return ""
                except Exception:
                    pass
                time.sleep(interval)
            print(f"[server_mgr] NOT READY after {timeout}s")
            return None
        finally:
            if tail_proc is not None:
                tail_proc.terminate()
                try:
                    tail_proc.wait(timeout=3)
                except subprocess.TimeoutExpired:
                    tail_proc.kill()

    def stop_server(self, engine="vllm", docker_container_name=""):
        """Stop the inference server.

        For TRT-LLM launched via Docker, pass docker_container_name to run
        `docker stop <name>` in addition to killing the docker-run process.
        """
        print(f"[server_mgr] stop {engine} (PID={self._server_pid})")

        # ── Stop Docker container first (graceful) ───────────────────
        # Must come before killing the docker-run process so the container
        # gets a chance to flush its state.
        if engine == "tensorrt-llm" and docker_container_name:
            print(f"[server_mgr] docker stop {docker_container_name}")
            self._run_remote(
                f"docker stop {docker_container_name} 2>/dev/null || true", timeout=30
            )

        # ── Kill the launcher process (docker run / vllm serve) ──────
        if self.is_local and self._server_proc:
            # Kill the entire process group so vllm worker subprocesses (TP/PP
            # multiprocessing forks, ray workers, etc.) also receive the signal.
            # start_new_session=True in start_server ensures they share a pgid.
            try:
                pgid = os.getpgid(self._server_proc.pid)
                os.killpg(pgid, signal.SIGTERM)
            except (ProcessLookupError, PermissionError, OSError):
                self._server_proc.terminate()
            try:
                self._server_proc.wait(timeout=30)
            except subprocess.TimeoutExpired:
                try:
                    pgid = os.getpgid(self._server_proc.pid)
                    os.killpg(pgid, signal.SIGKILL)
                except (ProcessLookupError, PermissionError, OSError):
                    self._server_proc.kill()
                self._server_proc.wait()
            self._server_proc = None
        elif self._server_pid:
            self._run_remote(
                f"kill -TERM {self._server_pid} 2>/dev/null; sleep 3; "
                f"kill -9 {self._server_pid} 2>/dev/null || true",
                timeout=15,
            )

        # ── Safety net: kill by cmdline pattern ──────────────────────
        kill_patterns = {
            # Match both the main entrypoint and worker/executor subprocesses spawned by vllm
            "vllm": "vllm.entrypoints|vllm.worker|vllm.executor",
            "tensorrt-llm": "trtllm-serve|tritonserver",
        }
        pat = kill_patterns.get(engine, "")
        if pat:
            self._run_remote(f"pkill -f '{pat}' 2>/dev/null || true", timeout=10)

        # ── Safety net: kill vllm EngineCore by proctitle ────────────
        # vllm v1 spawns EngineCore via torch.multiprocessing; its cmdline is a
        # generic Python spawn helper so pkill -f won't match it.  vllm sets
        # the process name to "VLLM::EngineCore" via setproctitle, so match
        # against the comm/proctitle instead (pkill without -f).
        if engine == "vllm":
            self._run_remote("pkill -KILL 'VLLM' 2>/dev/null || true", timeout=10)
            time.sleep(2)  # wait for CUDA context teardown

        # ── Safety net: remove stale Docker container if it lingered ──
        if engine == "tensorrt-llm" and docker_container_name:
            self._run_remote(
                f"docker rm -f {docker_container_name} 2>/dev/null || true", timeout=10
            )

        self._server_pid = None

        # ── Tear down SSH port-forward tunnel if one was open ─────────
        if self._tunnel_proc is not None:
            try:
                self._tunnel_proc.terminate()
                self._tunnel_proc.wait(timeout=5)
            except Exception:
                try:
                    self._tunnel_proc.kill()
                except Exception:
                    pass
            self._tunnel_proc = None
            self._tunnel_port = None

        time.sleep(3)

    def setup_tunnel(self, remote_port: int) -> bool:
        """Open an SSH local-port-forward tunnel: localhost:{remote_port} → remote:localhost:{remote_port}.

        After calling this, the remote vLLM server is reachable at
        http://localhost:{remote_port} from the orchestrator's machine even if
        the remote port is firewalled.  The tunnel is torn down by stop_server().

        Returns True on success, False if this is a local server (no tunnel needed)
        or if the tunnel fails to start.
        """
        if self.is_local:
            return False
        if self._tunnel_proc is not None:
            return True  # already tunnelled

        # _ssh_prefix() already appends user@host as its last element;
        # insert -N and -L before that final element.
        base = self._ssh_prefix()
        ssh_args = base[:-1] + ["-N", "-L", f"{remote_port}:localhost:{remote_port}", base[-1]]
        try:
            self._tunnel_proc = subprocess.Popen(
                ssh_args,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
            time.sleep(2)  # give SSH a moment to establish the tunnel
            if self._tunnel_proc.poll() is not None:
                print(f"[server_mgr] WARNING: SSH tunnel exited immediately")
                self._tunnel_proc = None
                return False
            self._tunnel_port = remote_port
            print(f"[server_mgr] SSH tunnel: localhost:{remote_port} → {self.host}:{remote_port}")
            return True
        except Exception as e:
            print(f"[server_mgr] WARNING: could not create SSH tunnel: {e}")
            return False

    # ── Sampler lifecycle ───────────────────────────────────────────

    def _ensure_sampler_venv(self) -> str:
        """Return the python binary to use for gpu_sampler (local mode only).

        Priority:
          1. self.server_venv if set — user-managed env (must already have psutil)
          2. Auto-created minimal venv at SAMPLER_VENV with only psutil installed
        """
        if self.server_venv:
            python = Path(self.server_venv) / "bin" / "python3"
            if python.exists():
                return str(python)
            print(f"[server_mgr] WARNING: server_venv python not found at {python}, falling back to auto venv")

        venv = Path(SAMPLER_VENV)
        python = venv / "bin" / "python3"
        if not python.exists():
            print(f"[server_mgr] creating isolated sampler venv at {SAMPLER_VENV}")
            subprocess.run([sys.executable, "-m", "venv", str(venv)], check=True, timeout=60)
            subprocess.run(
                [str(venv / "bin" / "pip"), "install", "--quiet", "psutil>=5.9.0"],
                check=True, timeout=120,
            )
        return str(python)

    def start_sampler(self, remote_output="/tmp/bench_gpu_samples.jsonl",
                      interval=1.0, gpu_ids: list[int] | None = None,
                      vllm_metrics_url: str = ""):
        """Deploy and start gpu_sampler.py on the server side.

        gpu_ids: physical GPU indices to monitor (matches nvidia-smi index).
                 None = monitor all GPUs.
        vllm_metrics_url: if set, sampler will also scrape vLLM /metrics each
                          interval and save prefix cache / KV cache usage fields.
        """
        self._sampler_remote_path = remote_output
        local_script = str(self.project_root / "src" / SAMPLER_SCRIPT)
        if not Path(local_script).exists():
            print(f"[server_mgr] ERROR: {local_script} not found")
            return False

        gpu_arg = f" -g {','.join(str(g) for g in gpu_ids)}" if gpu_ids else ""
        vllm_arg = f" --vllm-metrics-url {vllm_metrics_url}" if vllm_metrics_url else ""

        if self.is_local:
            python_bin = self._ensure_sampler_venv()
            Path(remote_output).unlink(missing_ok=True)
            log_fd = open("/tmp/bench_gpu_sampler.log", "w")
            cmd = [python_bin, local_script, "-o", remote_output, "-i", str(interval)]
            if gpu_ids:
                cmd += ["-g", ",".join(str(g) for g in gpu_ids)]
            if vllm_metrics_url:
                cmd += ["--vllm-metrics-url", vllm_metrics_url]
            self._sampler_proc = subprocess.Popen(
                cmd,
                stdout=log_fd,
                stderr=log_fd,
                close_fds=True,
            )
            self._sampler_pid = self._sampler_proc.pid
            gpu_label = f"GPU[{','.join(str(g) for g in gpu_ids)}]" if gpu_ids else "all GPUs"
            print(f"[server_mgr] sampler PID={self._sampler_pid}  monitoring={gpu_label}")
            return True
        else:
            remote_script = f"/tmp/{SAMPLER_SCRIPT}"
            self._scp_to_remote(local_script, remote_script)
            self._run_remote(f"rm -f {remote_output}", timeout=5)
            pid = self._run_remote_bg(
                f"python3 {remote_script} -o {remote_output} -i {interval}{gpu_arg}{vllm_arg}"
            )
            if pid:
                self._sampler_pid = pid
                print(f"[server_mgr] sampler PID={pid}{gpu_arg}{vllm_arg}")
                return True
            print("[server_mgr] FAILED to start sampler")
            return False

    def stop_sampler(self):
        if self.is_local and self._sampler_proc:
            self._sampler_proc.terminate()
            try:
                self._sampler_proc.wait(timeout=10)
            except subprocess.TimeoutExpired:
                self._sampler_proc.kill()
                self._sampler_proc.wait()
            self._sampler_proc = None
        elif self._sampler_pid:
            self._run_remote(f"kill -TERM {self._sampler_pid} 2>/dev/null || true", timeout=10)
            time.sleep(2)
        self._sampler_pid = None

    def fetch_samples(self, local_path):
        Path(local_path).parent.mkdir(parents=True, exist_ok=True)
        ok = self._scp_from_remote(self._sampler_remote_path, local_path)
        if ok:
            print(f"[server_mgr] samples → {local_path}")
        else:
            print(f"[server_mgr] WARNING: could not fetch samples from {self._sampler_remote_path}")
        return ok

    def cleanup(self, engine="vllm", docker_container_name=""):
        self.stop_sampler()
        self.stop_server(engine=engine, docker_container_name=docker_container_name)
        if not self.is_local:
            self._run_remote(
                f"rm -f /tmp/{SAMPLER_SCRIPT} {self._sampler_remote_path}", timeout=10
            )
        print("[server_mgr] cleanup done")


def _shell_quote(s: str) -> str:
    """Minimal single-quote escaping for passing a command string to sh -c."""
    return "'" + s.replace("'", "'\\''") + "'"
