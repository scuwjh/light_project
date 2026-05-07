module.exports = {
  apps: [
    {
      name: "vllm-crash-test",
      script: "crash_test.py",
      cwd: "/test_vllm_server_crash",
      interpreter: "python3",
      instances: 1,
      autorestart: true,
      watch: false,
      kill_timeout: 60,
      listen_timeout: 30,
      shutdown_with_message: true,
      env: {
        PYTHONPATH: "/test_vllm_server_crash",
        PYTHONUNBUFFERED: "1"
      },
      error_file: "logs/pm2_error.log",
      out_file: "logs/pm2_out.log",
      log_file: "logs/pm2_combined.log",
      time: true
    }
  ]
};
