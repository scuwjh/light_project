#!/bin/bash

# 评估管理系统启动脚本

echo "========================================="
echo "     评估管理系统 - 启动脚本"
echo "========================================="
echo ""

# Colors
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
NC='\033[0m' # No Color

# Function to check if a command exists
command_exists() {
    command -v "$1" >/dev/null 2>&1
}

# Check Node.js
if ! command_exists node; then
    echo -e "${RED}错误: 未找到 Node.js，请先安装 Node.js${NC}"
    exit 1
fi

# Check Python
if ! command_exists python; then
    echo -e "${RED}错误: 未找到 Python，请先安装 Python${NC}"
    exit 1
fi

# Install frontend dependencies
echo -e "${YELLOW}[1/3] 安装前端依赖...${NC}"
cd frontend
if [ ! -d "node_modules" ]; then
    npm install
else
    echo "前端依赖已安装"
fi
cd ..

# Check FastAPI dependencies
echo ""
echo -e "${YELLOW}[2/3] 检查后端依赖...${NC}"
if ! python -c "import fastapi" 2>/dev/null; then
    echo "安装 FastAPI 和 uvicorn..."
    pip install fastapi uvicorn
else
    echo "后端依赖已安装"
fi

# Start services
echo ""
echo -e "${GREEN}[3/3] 启动服务...${NC}"
echo ""

# Start backend in background
echo -e "${YELLOW}启动后端服务 (端口 8000)...${NC}"
cd backend
python main.py &
BACKEND_PID=$!
cd ..

# Wait for backend to start
sleep 2

# Start frontend
echo -e "${YELLOW}启动前端服务 (端口 3000)...${NC}"
cd frontend
npm run dev &
FRONTEND_PID=$!
cd ..

echo ""
echo "========================================="
echo -e "${GREEN}服务已启动！${NC}"
echo "========================================="
echo ""
echo "前端页面: http://localhost:3000"
echo "API 文档: http://localhost:8000/docs"
echo ""
echo "后端 PID: $BACKEND_PID"
echo "前端 PID: $FRONTEND_PID"
echo ""
echo "按 Ctrl+C 停止所有服务"

# Trap Ctrl+C
trap "kill $BACKEND_PID $FRONTEND_PID 2>/dev/null; exit" INT

# Wait
wait
