#!/bin/bash
# FastAPI 服务启动脚本

# 设置环境变量（如果需要）
# export API_BASE="https://api.openai.com/v1"
# export API_KEY="your-api-key"
# export CONF_FILE="./config/api.conf"

# 开发模式：单进程 + 热重载
dev() {
    echo "🚀 Starting in development mode..."
    poetry run uvicorn api.main:app --reload --host 0.0.0.0 --port 8000
}

# 生产模式：多进程
prod() {
    echo "🚀 Starting in production mode..."
    poetry run uvicorn api.main:app --host 0.0.0.0 --port 8000 --workers 4
}

# 测试模式
test() {
    echo "🧪 Running API tests..."
    poetry run python test_api.py
}

# 根据参数选择模式
case "$1" in
    dev)
        dev
        ;;
    prod)
        prod
        ;;
    test)
        test
        ;;
    *)
        echo "Usage: $0 {dev|prod|test}"
        echo "  dev  - Development mode with hot reload"
        echo "  prod - Production mode with 4 workers"
        echo "  test - Run API tests"
        exit 1
        ;;
esac
