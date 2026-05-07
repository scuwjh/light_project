# vLLM Server Crash Test

This module is used to stress test the vLLM server by:
1. Starting a vLLM server
2. Making frequent concurrent calls to the completions API
3. Monitoring the `/metrics` endpoint every 0.5 seconds
4. Detecting and handling server crashes

## Installation

```bash
# Install dependencies
pip install -r requirements.txt

# Install PM2 if not already installed
npm install -g pm2
```

## Configuration

Edit `config.yaml` to customize:
- **Server settings**: model, host, port, GPU memory utilization
- **Stress test settings**: concurrency, input/output length, duration
- **Metrics settings**: poll interval

## Usage

### Option 1: Client-Only Mode (Recommended)

Use this when you want to run the vLLM server separately (e.g., via PM2, systemd, or manually):

```bash
# First, start vLLM server manually or via PM2
vllm serve <model_name> --host 0.0.0.0 --port 8000

# Then run the client-only test
python crash_test_client_only.py
```

**Advantages:**
- No subprocess management issues
- Server logs go directly to stdout/file without buffering problems
- Easier to debug server issues
- Can restart server independently

### Option 2: All-in-One Mode

The script manages both server and client:

```bash
python crash_test.py
```

**Note:** This mode redirects server output to `logs/vllm_server.log` to avoid subprocess pipe deadlocks.

### Using PM2

PM2 can be used to manage either the all-in-one test or just the vLLM server:

**Option A: Run client-only test with PM2-managed server (Recommended)**

```bash
# Use the dedicated PM2 manager script
./run_client_pm2.sh start

# Check status
./run_client_pm2.sh status

# View logs
./run_client_pm2.sh logs

# Stop all
./run_client_pm2.sh stop
```

Or manually with PM2:

```bash
# Start vLLM server with PM2
pm2 start ecosystem.client_only.config.js --only vllm-server

# Run client test (after server is ready)
pm2 start ecosystem.client_only.config.js --only vllm-crash-test-client

# Stop all
pm2 stop ecosystem.client_only.config.js
```

**Option B: Run all-in-one test with PM2**

```bash
# Start the test
./run_pm2.sh start

# Check status
./run_pm2.sh status

# View logs
./run_pm2.sh logs

# Stop the test
./run_pm2.sh stop

# Restart the test
./run_pm2.sh restart
```

### Manual PM2 Commands

```bash
# Start with ecosystem config
pm2 start ecosystem.config.js

# View logs
pm2 logs vllm-crash-test

# Monitor
pm2 monit

# Stop
pm2 stop vllm-crash-test

# Restart on crash
pm2 restart vllm-crash-test

# Delete from PM2
pm2 delete vllm-crash-test
```

## Output Files

**Client-only mode:**
- `logs/metrics.log` - Raw metrics data from `/metrics` endpoint
- `logs/vllm_crash_test.log` - Main test log

**All-in-one mode (additional):**
- `logs/vllm_server.log` - vLLM server output (redirected from subprocess)

**PM2 mode (additional):**
- `logs/pm2_*.log` - PM2 process logs

## Architecture

**Client-Only Mode:**
```
vLLM Server (external, port 8000)
    |
    +---> crash_test_client_only.py
            |
            +---> Completions API (continuous concurrent requests)
            |
            +---> Metrics API (polled every 0.5s)
            |
            +---> Health Check (every 5s) - stops test on failure
```

**All-in-One Mode:**
```
crash_test.py
    |
    +---> vLLM Server (subprocess, port 8000)
    |       |
    |       +---> stdout/stderr → logs/vllm_server.log
    |
    +---> Completions API (continuous concurrent requests)
    |
    +---> Metrics API (polled every 0.5s)
    |
    +---> Health Check (every 5s) - auto-restart on failure
```

## Files

- `crash_test.py` - All-in-one test (manages server + client)
- `crash_test_client_only.py` - Client-only test (assumes server is running)
- `config.yaml` - Configuration file
- `ecosystem.config.js` - PM2 configuration (all-in-one mode)
- `ecosystem.client_only.config.js` - PM2 configuration (client-only mode, separate server)
- `run_pm2.sh` - PM2 helper script (all-in-one mode)
- `run_client_pm2.sh` - PM2 helper script (client-only mode)
