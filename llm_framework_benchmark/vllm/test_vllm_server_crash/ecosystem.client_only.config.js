module.exports = {
  apps: [
    {
      name: "vllm-server",
      script: "vllm",
      args: "serve Qwen/Qwen2.5-0.5B-Instruct --host 0.0.0.0 --port 8000",
      interpreter: "none",
      instances: 1,
      autorestart: true,
      watch: false,
      max_restarts: 10,
      min_uptime: "10s",
      kill_timeout: 60000,
      listen_timeout: 300000,
      env: {
        CUDA_VISIBLE_DEVICES: "0"
      },
      error_file: "logs/pm2_vllm_server_error.log",
      out_file: "logs/pm2_vllm_server_out.log",
      log_file: "logs/pm2_vllm_server_combined.log",
      time: true
    },
    {
      name: "vllm-crash-test-client",
      script: "crash_test_client_only.py",
      cwd: "/test_vllm_server_crash",
      interpreter: "python3",
      instances: 1,
      autorestart: false,
      watch: false,
      kill_timeout: 30000,
      wait_ready: true,
      listen_timeout: 60000,
      env: {
        PYTHONPATH: "/test_vllm_server_crash",
        PYTHONUNBUFFERED: "1"
      },
      error_file: "logs/pm2_client_error.log",
      out_file: "logs/pm2_client_out.log",
      log_file: "logs/pm2_client_combined.log",
      time: true
    }
  ]
};
