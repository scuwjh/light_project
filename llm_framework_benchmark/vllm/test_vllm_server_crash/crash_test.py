#!/usr/bin/env python3
"""
vLLM Server Crash Test

This script:
1. Starts a vLLM server
2. Continuously makes concurrent calls to the completions API
3. Monitors the /metrics endpoint every 0.5 seconds
4. Detects and logs server crashes
"""

import asyncio
import json
import logging
import os
import signal
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path
from typing import Optional

import aiohttp

# Add requests import at module level
import requests
import yaml


class CrashTest:
    def __init__(self, config_path: str = "config.yaml"):
        self.config_path = config_path
        self.config = self._load_config()

        self.host = self.config["server"]["host"]
        self.port = self.config["server"]["port"]
        self.model = self.config["server"]["model"]
        self.base_url = f"http://{self.host}:{self.port}"

        self.concurrency = self.config["stress_test"]["concurrency"]
        self.input_len = self.config["stress_test"]["input_len"]
        self.output_len = self.config["stress_test"]["output_len"]
        self.request_timeout = self.config["stress_test"]["request_timeout"]
        self.duration = self.config["stress_test"]["duration"]

        self.metrics_poll_interval = self.config["metrics"]["poll_interval"]

        self.server_process: Optional[subprocess.Popen] = None
        self.server_log_handle = None
        self.running = True
        self.request_count = 0
        self.error_count = 0
        self.start_time = 0

        self._setup_logging()
        self._setup_signal_handlers()

    def _load_config(self) -> dict:
        """Load configuration from YAML file"""
        config_file = Path(self.config_path)
        if not config_file.is_absolute():
            config_file = Path(__file__).parent / self.config_path

        with open(config_file, "r") as f:
            return yaml.safe_load(f)

    def _setup_logging(self):
        """Configure logging"""
        log_file = self.config["logging"]["log_file"]
        if not Path(log_file).is_absolute():
            log_file = Path(__file__).parent / log_file

        log_file.parent.mkdir(parents=True, exist_ok=True)

        logging.basicConfig(
            level=getattr(logging, self.config["logging"]["level"]),
            format="%(asctime)s - %(levelname)s - %(message)s",
            handlers=[
                logging.FileHandler(log_file),
                logging.StreamHandler(sys.stdout),
            ],
        )
        self.logger = logging.getLogger(__name__)

    def _setup_signal_handlers(self):
        """Setup signal handlers for graceful shutdown"""
        signal.signal(signal.SIGINT, self._signal_handler)
        signal.signal(signal.SIGTERM, self._signal_handler)

    def _signal_handler(self, signum, frame):
        """Handle shutdown signals"""
        self.logger.info(f"Received signal {signum}, shutting down...")
        self.running = False
        self.stop_server()

    def start_server(self, timeout: int = 600) -> bool:
        """Start the vLLM server"""
        self.logger.info(f"Starting vLLM server with model: {self.model}")

        # Build command using vllm serve
        cmd = [
            "vllm",
            "serve",
            self.model,
            "--host",
            self.host,
            "--port",
            str(self.port),
        ]

        # Add server arguments
        server_args = self.config.get("server", {})
        for key, value in server_args.items():
            if key in ["host", "port", "model"]:
                continue
            cli_key = key.replace("_", "-")
            if isinstance(value, bool):
                if value:
                    cmd.append(f"--{cli_key}")
            else:
                cmd.extend([f"--{cli_key}", str(value)])

        self.logger.info(f"Server command: {' '.join(cmd)}")

        # Start server process and redirect output to log file
        log_file = Path(__file__).parent / "logs" / "vllm_server.log"
        log_file.parent.mkdir(parents=True, exist_ok=True)

        log_handle = open(log_file, "w")
        self.server_process = subprocess.Popen(
            cmd,
            stdout=log_handle,
            stderr=subprocess.STDOUT,  # Redirect stderr to stdout
            text=True,
        )
        self.server_log_handle = log_handle

        # Wait for server to be ready
        start_time = time.time()
        while time.time() - start_time < timeout:
            if self.server_process.poll() is not None:
                self.logger.error(
                    f"Server process died. Check log file: {log_file}"
                )
                if self.server_log_handle:
                    self.server_log_handle.close()
                    self.server_log_handle = None
                return False

            try:
                response = requests.get(f"{self.base_url}/health", timeout=5)
                if response.status_code == 200:
                    self.logger.info(f"Server ready at {self.base_url}")
                    return True
            except Exception:
                pass

            time.sleep(1)

        self.logger.error(f"Server failed to start within {timeout} seconds")
        return False

    def stop_server(self):
        """Stop the vLLM server"""
        if self.server_process:
            self.logger.info("Stopping vLLM server...")
            self.server_process.send_signal(signal.SIGTERM)
            try:
                self.server_process.wait(timeout=30)
            except subprocess.TimeoutExpired:
                self.logger.warning("Server didn't stop gracefully, forcing...")
                self.server_process.kill()
                self.server_process.wait()
            self.server_process = None
            self.logger.info("Server stopped")

        # Close log file handle
        if self.server_log_handle:
            self.server_log_handle.close()
            self.server_log_handle = None

    def check_server_health(self) -> bool:
        """Check if server is still running"""
        try:
            response = requests.get(f"{self.base_url}/health", timeout=5)
            print(response.status_code, "success")
            return response.status_code == 200
        except Exception:
            return False

    async def generate_completion(
        self, session: aiohttp.ClientSession, prompt_tokens: list
    ) -> float:
        """Generate a single completion and return latency"""
        start_time = time.perf_counter()

        payload = {
            "model": self.model,
            "prompt": prompt_tokens,
            "max_tokens": self.output_len,
            "temperature": 1.0,
            "top_p": 1.0,
            "stream": True,
        }

        try:
            timeout_obj = aiohttp.ClientTimeout(total=self.request_timeout)
            async with session.post(
                f"{self.base_url}/v1/completions",
                json=payload,
                timeout=timeout_obj,
            ) as response:
                response.raise_for_status()

                # Read streaming response
                async for line in response.content:
                    pass

                latency = time.perf_counter() - start_time
                return latency

        except Exception as e:
            self.error_count += 1
            self.logger.warning(f"Request failed: {type(e).__name__}: {str(e)}")
            return -1

    async def run_concurrent_requests(self):
        """Run concurrent completions requests"""
        import numpy

        self.logger.info(
            f"Starting concurrent requests (concurrency={self.concurrency})"
        )

        dummy_prompt_tokens = numpy.random.randint(
            10000, size=(self.concurrency, self.input_len)
        ).tolist()

        async with aiohttp.ClientSession() as session:
            while self.running:
                tasks = []
                for prompt_tokens in dummy_prompt_tokens:
                    task = self.generate_completion(session, prompt_tokens)
                    tasks.append(task)

                results = await asyncio.gather(*tasks)

                for latency in results:
                    if latency > 0:
                        self.request_count += 1
                    else:
                        self.error_count += 1

                # Check if duration exceeded
                if (
                    self.duration > 0
                    and (time.time() - self.start_time) > self.duration
                ):
                    self.running = False

    async def monitor_metrics(self):
        """Monitor /metrics endpoint every 0.5 seconds"""
        self.logger.info(
            f"Starting metrics monitoring (interval={self.metrics_poll_interval}s)"
        )

        metrics_file = Path(__file__).parent / "logs" / "metrics.log"

        while self.running:
            try:
                async with aiohttp.ClientSession() as session:
                    async with session.get(
                        f"{self.base_url}/metrics",
                        timeout=aiohttp.ClientTimeout(total=5),
                    ) as response:
                        if response.status == 200:
                            metrics_data = await response.text()
                            elapsed = time.time() - self.start_time
                            throughput = (
                                self.request_count / elapsed if elapsed > 0 else 0
                            )

                            # Log metrics summary
                            self.logger.info(
                                f"[METRICS] elapsed={elapsed:.1f}s, requests={self.request_count}, "
                                f"errors={self.error_count}, throughput={throughput:.2f} req/s"
                            )

                            # Write raw metrics to file
                            with open(metrics_file, "a") as f:
                                f.write(
                                    f"\n# Timestamp: {datetime.now().isoformat()}\n"
                                )
                                f.write(
                                    f"# elapsed={elapsed:.1f}s, requests={self.request_count}, "
                                    f"errors={self.error_count}\n"
                                )
                                f.write(metrics_data)
            except Exception as e:
                self.logger.warning(
                    f"Failed to fetch metrics: {type(e).__name__}: {str(e)}"
                )

            await asyncio.sleep(self.metrics_poll_interval)

    async def check_server_loop(self):
        """Periodically check server health"""
        while self.running:
            await asyncio.sleep(5)

            if not self.check_server_health():
                self.logger.error("Server health check failed!")
                self.logger.error("Restarting server...")

                self.stop_server()
                time.sleep(5)

                if not self.start_server():
                    self.logger.error("Failed to restart server, stopping test")
                    self.running = False

    async def run(self):
        """Main entry point"""
        self.logger.info("=" * 60)
        self.logger.info("Starting vLLM Server Crash Test")
        self.logger.info("=" * 60)

        self.start_time = time.time()

        # Start server
        if not self.start_server():
            self.logger.error("Failed to start server, exiting")
            return False

        # Create tasks
        tasks = [
            asyncio.create_task(self.run_concurrent_requests()),
            asyncio.create_task(self.monitor_metrics()),
            asyncio.create_task(self.check_server_loop()),
        ]

        try:
            # Wait for any task to complete or signal to stop
            await asyncio.gather(*tasks)
        except Exception as e:
            self.logger.error(f"Task error: {e}")
        finally:
            self.running = False
            self.stop_server()

            # Print summary
            elapsed = time.time() - self.start_time
            throughput = self.request_count / elapsed if elapsed > 0 else 0
            self.logger.info("=" * 60)
            self.logger.info("Test Complete - Summary")
            self.logger.info("=" * 60)
            self.logger.info(f"Total time: {elapsed:.1f}s")
            self.logger.info(f"Total requests: {self.request_count}")
            self.logger.info(f"Errors: {self.error_count}")
            self.logger.info(f"Throughput: {throughput:.2f} req/s")
            self.logger.info("=" * 60)


if __name__ == "__main__":
    config_path = sys.argv[1] if len(sys.argv) > 1 else "config.yaml"
    test = CrashTest(config_path)
    asyncio.run(test.run())
