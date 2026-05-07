#!/bin/bash
# PM2 Client-Only Crash Test Manager
# Manages vLLM server and client test separately via PM2

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

CONFIG_FILE="ecosystem.client_only.config.js"
LOG_DIR="logs"

# Ensure log directory exists
mkdir -p "$LOG_DIR"

start() {
    echo "Starting vLLM server and crash test client..."

    # Start vLLM server first
    echo "Starting vLLM server..."
    pm2 start "$CONFIG_FILE" --only vllm-server

    # Wait for server to be ready
    echo "Waiting for vLLM server to be ready..."
    for i in {1..60}; do
        if curl -s http://0.0.0.0:8000/health > /dev/null 2>&1; then
            echo "vLLM server is ready!"
            break
        fi
        if [ $i -eq 60 ]; then
            echo "Warning: Server may not be ready yet, starting client anyway..."
        fi
        sleep 2
    done

    # Start client test
    echo "Starting crash test client..."
    pm2 start "$CONFIG_FILE" --only vllm-crash-test-client

    echo ""
    echo "All processes started. Use './run_client_pm2.sh status' to check status."
}

stop() {
    echo "Stopping all processes..."
    pm2 stop "$CONFIG_FILE"
    pm2 delete "$CONFIG_FILE"
    echo "All processes stopped."
}

restart() {
    stop
    sleep 2
    start
}

status() {
    echo "=== PM2 Status ==="
    pm2 status

    echo ""
    echo "=== Server Health Check ==="
    if curl -s http://0.0.0.0:8000/health > /dev/null 2>&1; then
        echo "vLLM Server: HEALTHY"
    else
        echo "vLLM Server: NOT RESPONDING"
    fi
}

logs() {
    pm2 logs "$CONFIG_FILE" --raw --nostream
}

monit() {
    pm2 monit
}

case "$1" in
    start)
        start
        ;;
    stop)
        stop
        ;;
    restart)
        restart
        ;;
    status)
        status
        ;;
    logs)
        logs
        ;;
    monit)
        monit
        ;;
    *)
        echo "Usage: $0 {start|stop|restart|status|logs|monit}"
        exit 1
        ;;
esac
