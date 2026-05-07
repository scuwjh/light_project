#!/bin/bash
# PM2 Runner for vLLM Crash Test

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

case "$1" in
    start)
        echo "Starting vLLM Crash Test with PM2..."
        pm2 start ecosystem.config.js
        pm2 monit
        ;;
    stop)
        echo "Stopping vLLM Crash Test..."
        pm2 stop vllm-crash-test
        ;;
    restart)
        echo "Restarting vLLM Crash Test..."
        pm2 restart vllm-crash-test
        ;;
    reload)
        echo "Reloading vLLM Crash Test..."
        pm2 reload vllm-crash-test
        ;;
    delete)
        echo "Deleting vLLM Crash Test from PM2..."
        pm2 delete vllm-crash-test
        ;;
    logs)
        echo "Showing logs..."
        pm2 logs vllm-crash-test --lines 100 --nostream
        ;;
    logs-live)
        echo "Showing live logs..."
        pm2 logs vllm-crash-test
        ;;
    status)
        echo "PM2 Status:"
        pm2 status
        ;;
    *)
        echo "Usage: $0 {start|stop|restart|reload|delete|logs|logs-live|status}"
        exit 1
        ;;
esac
